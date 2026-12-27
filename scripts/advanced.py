"""三面図参照の管理と、独立したウェイト付きメッシュの候補生成。"""
import math
from pathlib import Path

import numpy as np
from PIL import Image

from core import VERSION, check_id, fresh, load_bundle, local, read_json, rgba, sha, write_json


def reference_index(bundle, plan, output):
    """原画のビューと手動注釈を保存する。ビュー間の幾何登録は行わない。"""
    m = load_bundle(bundle)
    plan = Path(plan)
    spec = read_json(plan)
    if spec['master_sha256'] != m['master_sha256']:
        raise ValueError('reference master mismatch')
    ids = {p['id'] for p in m['parts']}
    views = spec['views']
    names = [v['view'] for v in views]
    if not names or len(set(names)) != len(names) or not set(names) <= {'front', 'side', 'back', 'three_quarter'}:
        raise ValueError('unique supported view names required')
    prepared = []
    for v in views:
        path = local(plan.resolve().parent, v['image'])
        if sha(path) != v['sha256']:
            raise ValueError('reference image hash mismatch')
        im = rgba(path)
        l, t, r, b = v['crop']
        if any(type(n) is not int for n in v['crop']) or not (0 <= l < r <= im.width and 0 <= t < b <= im.height):
            raise ValueError('invalid exclusive crop bounds')
        facing = v.get('facing', 'unknown')
        if facing not in ('left', 'right', 'front', 'back', 'unknown'):
            raise ValueError('invalid facing')
        annotations = v.get('parts', {})
        if not isinstance(annotations, dict) or not set(annotations) <= ids:
            raise ValueError('unknown annotated part')
        rows = {}
        for pid, a in annotations.items():
            state = a['visibility']
            if state not in ('visible', 'partial', 'occluded', 'unknown'):
                raise ValueError('invalid visibility')
            row = {'visibility': state}
            if 'point' in a:
                x, y = a['point']
                if state not in ('visible', 'partial') or any(type(n) is not int for n in (x, y)) or not (l <= x < r and t <= y < b):
                    raise ValueError('point must be in crop and visible/partial')
                row.update(sheet_point=[x, y], crop_point=[x-l, y-t], normalized_point=[(x-l)/(r-l), (y-t)/(b-t)])
            rows[pid] = row
        prepared.append((v, im, facing, rows))
    out = fresh(output)
    records = []
    for v, im, facing, rows in prepared:
        name = v['view'] + '.png'
        im.crop(v['crop']).save(out / name)
        records.append({'view': v['view'], 'facing': facing, 'sheet_sha256': v['sha256'],
                        'sheet_size': list(im.size), 'crop': v['crop'], 'file': name,
                        'sha256': sha(out/name), 'parts': rows})
    report = {'schema_version': 1, 'tool_version': VERSION, 'master_sha256': m['master_sha256'],
              'manifest_sha256': sha(Path(bundle)/'manifest.json'), 'plan_sha256': sha(plan), 'views': records,
              'missing_views': sorted({'front', 'side', 'back'} - set(names)),
              'part_coverage': {pid: {v['view']: v['parts'].get(pid, {}).get('visibility', 'unannotated') for v in records} for pid in sorted(ids)},
              'status': 'manual_review_required', 'registration': 'not_performed', 'automatic_adoption': False}
    write_json(out/'index.json', report)
    return report


def _cross(a, b):
    return a[..., 0]*b[..., 1]-a[..., 1]*b[..., 0]


def _raster(source, vertices, moved, faces, size, origin):
    """画素中心の逆写像とプリマルチプライドRGBA補間。折返し・画素重複を拒否。"""
    import cv2
    w, h = size
    mx = np.full((h, w), -1, np.float32)
    my = mx.copy()
    occupied = np.zeros((h, w), bool)
    interior = occupied.copy()
    for face in faces:
        a, b, c = moved[face]
        old = vertices[face]
        ab, ac = b-a, c-a
        det = _cross(ab, ac)
        rest = _cross(old[1]-old[0], old[2]-old[0])
        if det/rest < .1:
            raise ValueError('folded or compressed triangle')
        l, t = np.floor(np.min([a, b, c], axis=0)).astype(int)
        r, bot = np.ceil(np.max([a, b, c], axis=0)).astype(int)
        yy, xx = np.mgrid[t:bot, l:r]
        d = np.stack((xx+.5-a[0], yy+.5-a[1]), axis=-1)
        u, v = _cross(d, ac)/det, _cross(ab, d)/det
        inside = (u >= -1e-7) & (v >= -1e-7) & (u+v <= 1+1e-7)
        strict = (u > 1e-7) & (v > 1e-7) & (u+v < 1-1e-7)
        used, inner = occupied[t:bot, l:r], interior[t:bot, l:r]
        if np.any(strict & inner):
            raise ValueError('overlapping mesh interiors at pixel centers')
        take = inside & ~used
        xy = old[0]+u[..., None]*(old[1]-old[0])+v[..., None]*(old[2]-old[0])
        mx[t:bot, l:r][take] = (xy[..., 0]-origin[0]-.5)[take]
        my[t:bot, l:r][take] = (xy[..., 1]-origin[1]-.5)[take]
        used |= inside
        inner |= strict
    a = np.asarray(source).astype(np.float32)/255
    a[..., :3] *= a[..., 3:4]
    warped = cv2.remap(a, mx, my, cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT)
    alpha = warped[..., 3:4]
    warped[..., :3] = np.divide(warped[..., :3], alpha, out=np.zeros_like(warped[..., :3]), where=alpha > 0)
    return Image.fromarray(np.uint8(np.clip(np.rint(warped*255), 0, 255)))


def skin_preview(bundle, part_id, spec_path, output):
    """明示指定の仮想骨チェーンと線形ウェイトによる単一素材の変形候補。"""
    m = load_bundle(bundle)
    p = next((p for p in m['parts'] if p['id'] == part_id), None)
    if p is None:
        raise ValueError('unknown part')
    spec = read_json(spec_path)
    axis = spec['axis']
    bones = spec['bones']
    if axis not in ('x', 'y') or not 2 <= len(bones) <= 8:
        raise ValueError('axis and 2..8 virtual bones required')
    names = [check_id(b['id']) for b in bones]
    if len(set(names)) != len(names):
        raise ValueError('duplicate bone ID')
    x, y, w, h = p['bbox']
    size = tuple(m['canvas']['size'])
    if size[0]*size[1] > 8_000_000:
        raise ValueError('skin preview limited to 8MP')
    pivots, angles = [], []
    for b in bones:
        px, py = b['pivot']
        angle = b.get('angle', 0)
        if any(type(v) not in (int, float) or not math.isfinite(v) for v in (px, py, angle)) or not (x <= px <= x+w and y <= py <= y+h and abs(angle) <= 90):
            raise ValueError('invalid bone pivot or angle')
        pivots.append([px, py]); angles.append(angle)
    ax = 0 if axis == 'x' else 1
    pos = np.array(pivots)[:, ax]
    if np.any(np.diff(pos) <= 0):
        raise ValueError('bone pivots must increase along axis')
    # 関節位置と等間隔の行を合わせて分割し、隣接する2骨へ線形配分する。
    lo, hi = (x, x+w) if ax == 0 else (y, y+h)
    rows = sorted(set(np.linspace(lo, hi, 17).tolist()+pos.tolist()))
    vertices, faces = [], []
    for i, q in enumerate(rows):
        vertices.extend([[q, y], [q, y+h]] if ax == 0 else [[x, q], [x+w, q]])
        if i:
            k = 2*(i-1)
            faces.extend([[k, k+2, k+1], [k+1, k+2, k+3]] if ax == 0 else [[k, k+1, k+2], [k+1, k+3, k+2]])
    vertices = np.array(vertices, float)
    weights = np.zeros((len(vertices), len(bones)))
    for i, q in enumerate(vertices[:, ax]):
        j = int(np.searchsorted(pos, q, side='right'))
        if j == 0 or j == len(pos):
            weights[i, 0 if j == 0 else -1] = 1
        else:
            f = (q-pos[j-1])/(pos[j]-pos[j-1])
            weights[i, j-1:j+1] = [1-f, f]
    matrices = []
    for (px, py), angle in zip(pivots, angles):
        t = math.radians(angle); c, s = math.cos(t), math.sin(t)
        own = np.array([[c, -s, px-c*px+s*py], [s, c, py-s*px-c*py], [0, 0, 1]])
        matrices.append(matrices[-1] @ own if matrices else own)
    homogeneous = np.column_stack((vertices, np.ones(len(vertices))))
    moved = sum(weights[:, i:i+1]*(homogeneous @ mat.T)[:, :2] for i, mat in enumerate(matrices))
    # 許容範囲外の変形を切り捨てず、明示的に拒否する。
    if np.any(moved < -1e-7) or np.any(moved > np.array(size)+1e-7):
        raise ValueError('mesh deformation outside canvas')
    moved = np.clip(moved, [0, 0], size)
    source = rgba(local(bundle, p['file']))
    before = Image.new('RGBA', size); before.paste(source, (x, y))
    after = before.copy() if not any(angles) else _raster(source, vertices, moved, faces, size, (x, y))
    out = fresh(output)
    before.save(out/'before.png'); after.save(out/'candidate.png')
    mesh = {'schema_version': 1, 'tool_version': VERSION, 'part_id': part_id, 'axis': axis,
            'vertices': vertices.tolist(), 'deformed_vertices': moved.tolist(), 'triangles': faces,
            'uv': ((vertices-[x, y])/[w, h]).tolist(), 'weights': weights.tolist(),
            'bones': [{'id': name, 'parent': names[i-1] if i else None, 'pivot': pivots[i], 'angle': angles[i]} for i, name in enumerate(names)],
            'coordinates': 'master_canvas_px_y_down', 'source_part_sha256': p['sha256'],
            'manifest_sha256': sha(Path(bundle)/'manifest.json'), 'spec_sha256': sha(spec_path),
            'candidate_sha256': sha(out/'candidate.png'), 'status': 'preview_only', 'automatic_adoption': False,
            'limitations': 'virtual chain only; no full-character skinning, subpixel overlap guarantee or editor compatibility'}
    write_json(out/'mesh.json', mesh)
    return mesh
