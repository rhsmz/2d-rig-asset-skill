"""独立した剛体プレビュー。製品ランタイムやメッシュ変形には依存しない。"""
import math
from pathlib import Path

import numpy as np
from PIL import Image

from core import fresh, load_bundle, local, rgba, write_json


def render(root, m, angles=None, hidden=(), show=None):
    angles = angles or {}
    size = tuple(m['canvas']['size'])
    by_id = {p['id']: p for p in m['parts']}
    if (set(angles) | set(hidden) | set(show or [])) - by_id.keys():
        raise ValueError('unknown part in pose')
    matrices = {}

    def matrix(pid):
        if pid not in matrices:
            p = by_id[pid]
            x, y = p['pivot']
            t = math.radians(float(angles.get(pid, 0)))
            c, s = math.cos(t), math.sin(t)
            own = np.array([[c, -s, x-c*x+s*y], [s, c, y-s*x-c*y], [0, 0, 1]])
            matrices[pid] = matrix(p['parent']) @ own if p['parent'] else own
        return matrices[pid]

    out = Image.new('RGBA', size)
    for p in sorted(m['parts'], key=lambda v: v['draw_order']):
        pid = p['id']
        if pid in hidden or (not p['visible'] and pid not in (show or [])):
            continue
        im = rgba(local(root, p['file']))
        x, y = p['bbox'][:2]
        if angles:
            # 逆変換でピボット周りの回転と親骨候補の変換を伝播する。
            move = np.array([[1, 0, x], [0, 1, y], [0, 0, 1]])
            inverse = np.linalg.inv(matrix(pid) @ move)
            im = im.transform(size, Image.Transform.AFFINE, tuple(inverse[:2].ravel()), Image.Resampling.BICUBIC)
            out.alpha_composite(im)
        else:
            out.alpha_composite(im, (x, y))
    return out


def compare(master, reconstructed):
    a, b = [np.asarray(im).astype(np.float32) / 255 for im in (master, reconstructed)]
    union = (a[:, :, 3] > 0) | (b[:, :, 3] > 0)
    pa, pb = [v[:, :, :3] * v[:, :, 3:] for v in (a, b)]
    d = np.max(np.abs(pa-pb), axis=2)
    alpha = np.abs(a[:, :, 3]-b[:, :, 3])
    missing = (a[:, :, 3] >= .5) & (b[:, :, 3] < .5)
    extra = (b[:, :, 3] >= .5) & (a[:, :, 3] < .5)
    n = int(np.count_nonzero(union))
    metrics = {'visible_union_pixels': n, 'premultiplied_rgb_mae': float(d[union].mean()) if n else None,
               'alpha_mae': float(alpha[union].mean()) if n else None,
               'missing_pixels': int(missing.sum()), 'extra_pixels': int(extra.sum())}
    metrics['reconstruction'] = 'not_evaluable' if not n else ('pass' if metrics['premultiplied_rgb_mae'] <= .02 and metrics['alpha_mae'] <= .01 and (missing.sum()+extra.sum())/n <= .005 else 'fail')
    delta = Image.fromarray(np.uint8(np.clip(np.maximum(d, alpha)*255, 0, 255)))
    return metrics, delta


def inspect(root, output, pose_path=None):
    from core import read_json, sha
    m = load_bundle(root)
    output = fresh(output)
    master = rgba(Path(root) / 'master.png')
    rec = render(root, m)
    metrics, delta = compare(master, rec)
    rec.save(output / 'reconstructed.png')
    delta.save(output / 'difference.png')
    master.save(output / 'reference.png')
    parts = []
    for p in m['parts']:
        im = rgba(local(root, p['file']))
        a = np.asarray(im)[:, :, 3]
        parts.append({'id': p['id'], 'visible_pixels': int((a > 0).sum()), 'partial_alpha_pixels': int(((a > 0)&(a < 255)).sum()),
                      'bbox_touches_canvas': p['bbox'][0] == 0 or p['bbox'][1] == 0 or p['bbox'][0]+p['bbox'][2] == master.width or p['bbox'][1]+p['bbox'][3] == master.height,
                      'completion': p['completion'], 'review': p['review']})
        # 前景を非表示にした単独パーツの確認画像を作る。
        render(root, m, hidden=[q['id'] for q in m['parts'] if q['id'] != p['id']], show=[p['id']]).save(output / f"isolated-{p['id']}.png")
    poses = []
    if pose_path:
        from core import check_id
        for name, pose in read_json(pose_path).items():
            check_id(name)
            render(root, m, pose.get('angles'), pose.get('hidden', []), pose.get('show')).save(output / f'pose-{name}.png')
            poses.append({'name': name, 'joint_integrity': 'manual_review_required', 'draw_order': 'fixed', 'parameters': pose})
    report = {'manifest_sha256': sha(Path(root)/'manifest.json'), 'metrics': metrics,
              'thresholds': {'premultiplied_rgb_mae': .02, 'alpha_mae': .01, 'missing_extra_ratio': .005},
              'parts': parts, 'poses': poses, 'pose_file_sha256': sha(pose_path) if pose_path else None,
              'overall': 'manual_review_required', 'limitations': ['no semantic contour / joint exposure classifier', 'no mesh deformation', 'no editor verification']}
    write_json(output / 'report.json', report)
    return report
