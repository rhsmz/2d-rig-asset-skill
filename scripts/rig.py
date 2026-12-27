"""製品リグから独立した関節検査・補完マスク候補・ストリップメッシュ。"""
import math
from pathlib import Path

import numpy as np
from PIL import Image

from core import VERSION, check_id, fresh, load_bundle, local, read_json, rgba, sha, write_json


def matrices(parts, angles):
    """原画座標上の親子回転を累積する。Y軸下向き、正角度は時計回り。"""
    by_id = {p['id']: p for p in parts}
    if not isinstance(angles, dict) or not set(angles) <= set(by_id):
        raise ValueError('unknown pose angle part')
    if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 360 for v in angles.values()):
        raise ValueError('angles must be finite numbers in -360..360')
    result = {}
    for pid in by_id:
        # 再帰を使わず、検証済みの親子チェーンを根から順に処理する。
        chain = []
        current = pid
        while current is not None and current not in result:
            chain.append(current)
            current = by_id[current]['parent']
        for current in reversed(chain):
            p = by_id[current]
            x, y = p['pivot']
            t = math.radians(angles.get(current, 0))
            c, s = math.cos(t), math.sin(t)
            own = np.array([[c, -s, x-c*x+s*y], [s, c, y-s*x-c*y], [0, 0, 1]])
            result[current] = result[p['parent']] @ own if p['parent'] else own
    return result


def patch_alpha(root, p, matrix, roi):
    """関節周辺だけを逆変換し、全キャンバスの反復描画を避ける。"""
    x, y = p['bbox'][:2]
    l, t, r, b = roi
    move = np.array([[1, 0, x], [0, 1, y], [0, 0, 1]])
    patch = np.array([[1, 0, l], [0, 1, t], [0, 0, 1]])
    inverse = np.linalg.inv(matrix @ move) @ patch
    alpha = rgba(local(root, p['file'])).getchannel('A')
    return np.asarray(alpha.transform((r-l, b-t), Image.Transform.AFFINE,
                      tuple(inverse[:2].ravel()), Image.Resampling.NEAREST))


def joint_patch(root, parent, child, transforms, size, radius):
    """親子の共有ピボットを中心とした円内のアルファを抽出する。"""
    cx, cy = (transforms[child['id']] @ np.array([*child['pivot'], 1]))[:2]
    l, t, r, b = math.floor(cx-radius), math.floor(cy-radius), math.ceil(cx+radius), math.ceil(cy+radius)
    if l < 0 or t < 0 or r > size[0] or b > size[1]:
        return None
    yy, xx = np.ogrid[t:b, l:r]
    disk = (xx+.5-cx)**2 + (yy+.5-cy)**2 <= radius**2
    roi = (l, t, r, b)
    return roi, disk, patch_alpha(root, parent, transforms[parent['id']], roi), patch_alpha(root, child, transforms[child['id']], roi)


def joint_check(bundle, joint_plan, output, pose_path=None):
    """重なり率の閾値判定と、非破壊の静止姿勢補完候補を保存する。"""
    m = load_bundle(bundle)
    size = tuple(m['canvas']['size'])
    parts = {p['id']: p for p in m['parts']}
    joints = read_json(joint_plan)['joints']
    ids = [check_id(j['child']) for j in joints]
    if not 1 <= len(ids) <= 32 or len(ids) != len(set(ids)):
        raise ValueError('1..32 unique child IDs required')
    for j in joints:
        if j['child'] not in parts or parts[j['child']]['parent'] is None:
            raise ValueError('joint child must have a parent')
        if type(j['radius']) is not int or not 2 <= j['radius'] <= 128:
            raise ValueError('radius must be 2..128 px')
        v = j['min_overlap_ratio']
        if type(v) not in (int, float) or not math.isfinite(v) or not 0 < v <= 1:
            raise ValueError('min_overlap_ratio must be in (0,1]')
    poses = {'rest': {}}
    if pose_path:
        extra = read_json(pose_path)
        if not isinstance(extra, dict) or 'rest' in extra or len(extra) > 32:
            raise ValueError('up to 32 additional poses; rest is reserved')
        poses.update(extra)
    validated = []
    for name, pose in poses.items():
        check_id(name)
        hidden, show = pose.get('hidden', []), pose.get('show', [])
        if not isinstance(hidden, list) or not isinstance(show, list) or not (set(hidden) | set(show)) <= set(parts):
            raise ValueError('invalid pose visibility')
        visible = {p['id'] for p in parts.values() if (p['visible'] or p['id'] in show) and p['id'] not in hidden}
        validated.append((name, matrices(m['parts'], pose.get('angles', {})), visible))
    out = fresh(output)
    rows, suggestions = [], []
    for name, transforms, visible in validated:
        for j in joints:
            child = parts[j['child']]
            parent = parts[child['parent']]
            row = {'pose': name, 'child': child['id'], 'parent': parent['id'], 'radius': j['radius'],
                   'min_overlap_ratio': j['min_overlap_ratio']}
            patch = joint_patch(bundle, parent, child, transforms, size, j['radius'])
            if not {parent['id'], child['id']} <= visible or patch is None:
                row.update(status='not_evaluable', reason='hidden_part_or_disk_outside_canvas')
            else:
                roi, disk, a, b = patch
                overlap = disk & (a >= 128) & (b >= 128)
                ratio = float(overlap.sum() / disk.sum())
                row.update(status='pass' if ratio >= j['min_overlap_ratio'] else 'suspect',
                           disk_pixels=int(disk.sum()), overlap_pixels=int(overlap.sum()), overlap_ratio=ratio,
                           uncovered_pixels=int((disk & (a < 128) & (b < 128)).sum()))
                # 赤は両方のアルファが閾値未満、緑は重複、灰はその他。円外は透明。
                debug = np.zeros((*disk.shape, 4), np.uint8)
                debug[disk] = [140, 140, 140, 255]
                debug[disk & (a < 128) & (b < 128)] = [220, 45, 45, 255]
                debug[overlap] = [30, 180, 90, 255]
                evidence = f'{name}-{child["id"]}.png'
                Image.fromarray(debug).save(out / evidence)
                row.update(map=evidence, roi=list(roi))
                # 静止姿勢で親の不透明域内だけを候補化する。真の隠れ形状とは限らない。
                if name == 'rest' and row['status'] == 'suspect' and child['review'] != 'accepted':
                    wanted = disk & (a == 255) & (b == 0)
                    if wanted.any():
                        full = Image.new('L', size)
                        full.paste(Image.fromarray(np.uint8(wanted)*255), roi[:2])
                        path = f'fill-{child["id"]}.png'
                        full.save(out / path)
                        suggestions.append({'part_id': child['id'], 'file': path, 'sha256': sha(out / path),
                                            'pixels': int(wanted.sum()), 'status': 'estimated_mask_only'})
            rows.append(row)
    report = {'tool_version': VERSION, 'manifest_sha256': sha(Path(bundle)/'manifest.json'),
              'joint_plan_sha256': sha(joint_plan), 'pose_sha256': sha(pose_path) if pose_path else None,
              'alpha_threshold': 128, 'rows': rows, 'suggestions': suggestions,
              'overall': 'manual_review_required', 'automatic_adoption': False,
              'limitations': 'local overlap heuristic; uncovered disk pixels may be intentional; no anatomy, occlusion or native rig guarantee'}
    write_json(out/'report.json', report)
    return report


def mesh_preview(bundle, part_id, spec_path, output):
    """縦方向または横方向の帯状メッシュを、独立RGBA画像に変形する。"""
    m = load_bundle(bundle)
    p = next((p for p in m['parts'] if p['id'] == part_id), None)
    if p is None:
        raise ValueError('unknown part')
    spec = read_json(spec_path)
    axis, offsets = spec['axis'], spec['offsets']
    if axis not in ('x', 'y') or not isinstance(offsets, list) or not 2 <= len(offsets) <= 17:
        raise ValueError('axis x/y and 2..17 offsets required')
    if any(type(v) not in (int, float) or not math.isfinite(v) or abs(v) > 4096 for v in offsets) or offsets[0] != 0:
        raise ValueError('finite offsets in -4096..4096; first strip edge anchored')
    size = tuple(m['canvas']['size'])
    x, y, w, h = p['bbox']
    im = rgba(local(bundle, p['file']))
    if axis == 'x':
        # 転置して同一の縦帯アルゴリズムを利用する。
        x, y, w, h = y, x, h, w
        size = size[::-1]
        im = im.transpose(Image.Transpose.TRANSPOSE)
    if h < len(offsets)-1 or x+min(offsets) < 0 or x+w+max(offsets) > size[0]:
        raise ValueError('mesh strips too small or deformation outside canvas')
    rows = [round(i*h/(len(offsets)-1)) for i in range(len(offsets))]
    vertices, deformed, uv, triangles = [], [], [], []
    for i, (row, dx) in enumerate(zip(rows, offsets)):
        for col in (0, w):
            a, b = [x+col, y+row], [x+col+dx, y+row]
            vertices.append(a if axis == 'y' else a[::-1])
            deformed.append(b if axis == 'y' else b[::-1])
            tex = [col/w, row/h]
            uv.append(tex if axis == 'y' else tex[::-1])
        if i:
            k = 2*(i-1)
            faces = [[k, k+1, k+2], [k+1, k+3, k+2]]
            triangles.extend(faces if axis == 'y' else [f[::-1] for f in faces])
    before = Image.new('RGBA', size)
    before.paste(im, (x, y))
    after = Image.new('RGBA', size)
    # 各帯内は線形せん断。行方向の順序と面積を保存し、折り返しを作らない。
    for i, (start, end) in enumerate(zip(rows, rows[1:])):
        slope = (offsets[i+1]-offsets[i])/(end-start)
        strip = im.transform((size[0], end-start), Image.Transform.AFFINE,
                             (1, -slope, -x-offsets[i], 0, 1, start), Image.Resampling.BILINEAR)
        after.paste(strip, (0, y+start))
    if axis == 'x':
        before = before.transpose(Image.Transpose.TRANSPOSE)
        after = after.transpose(Image.Transpose.TRANSPOSE)
    out = fresh(output)
    before.save(out/'before.png')
    after.save(out/'candidate.png')
    mesh = {'schema_version': 1, 'part_id': part_id, 'axis': axis, 'vertices': vertices, 'deformed_vertices': deformed,
            'uv': uv, 'triangles': triangles, 'offsets': offsets, 'coordinates': 'master_canvas_px_y_down',
            'source_part_sha256': p['sha256'], 'manifest_sha256': sha(Path(bundle)/'manifest.json'),
            'spec_sha256': sha(spec_path), 'candidate_sha256': sha(out/'candidate.png'), 'status': 'preview_only',
            'automatic_adoption': False, 'limitations': 'strip shear only; no bone weights, skinning, pivot anchoring or editor compatibility'}
    write_json(out/'mesh.json', mesh)
    return mesh
