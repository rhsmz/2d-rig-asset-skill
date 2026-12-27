"""分割候補の一括生成、透過境界補正、生成レイヤー取り込み。"""
from pathlib import Path
import shutil

import numpy as np
from PIL import Image

from build import build
from core import check_id, fresh, local, mask, read_json, rgba, sha, write_json


def batch_segment(image, plan, output, backend='grabcut', checkpoint=None, config=None, device='cpu', part=None):
    """指定されたパーツだけを独立処理し、既存素材を変更しない。"""
    from segment import segment
    im = rgba(image)
    base = Path(plan).resolve().parent
    entries = read_json(plan)['parts']
    ids = [check_id(p['id']) for p in entries]
    if not ids or len(ids) != len(set(ids)) or len(ids) > 128:
        raise ValueError('1..128 unique part IDs required')
    selected = set(part or ids)
    if not selected <= set(ids):
        raise ValueError('unknown selected part')
    out = fresh(output)
    count = np.zeros((im.height, im.width), np.uint8)
    reports = []
    for p in entries:
        pid = p['id']
        if pid not in selected:
            continue
        try:
            prompt = local(base, p['prompt'])
            reference = mask(local(base, p['reference_mask']), im.size) > 0 if p.get('reference_mask') else None
            r = segment(image, prompt, out / pid, backend, checkpoint, config, device)
            candidate = mask(out / pid / 'mask.png', im.size) > 0
            count += candidate
            row = dict(id=pid, **r)
            if reference is not None:
                union = int((candidate | reference).sum())
                row['comparison'] = {'iou': int((candidate & reference).sum()) / union if union else None,
                    'missing_pixels': int((reference & ~candidate).sum()), 'extra_pixels': int((candidate & ~reference).sum()),
                    'reference_sha256': sha(local(base, p['reference_mask'])), 'reference_is_ground_truth': False}
            reports.append(row)
        # バックエンド固有の例外もパーツ単位で記録する。中断シグナルは捕捉しない。
        except Exception as exc:
            reports.append({'id': pid, 'status': 'failed', 'error_type': type(exc).__name__, 'message': str(exc)})
    Image.fromarray(np.uint8(count > 1) * 255).save(out / 'overlap.png')
    report = {'status': 'manual_review_required', 'source_sha256': sha(image), 'plan_sha256': sha(plan),
              'selected_parts': sorted(selected), 'parts': reports, 'overlap_pixels': int((count > 1).sum()),
              'uncovered_visible_pixels': int(((count == 0) & (np.asarray(im)[:, :, 3] > 0)).sum()),
              'coverage_scope': 'selected_parts_only', 'automatic_adoption': False}
    write_json(out / 'report.json', report)
    return report


def matte_candidate(image, binary_mask, background, output, radius=3):
    """既知の単色背景を仮定した狭い境界のアルファ推定候補。"""
    import cv2
    im = rgba(image)
    if im.width * im.height > 8_000_000:
        raise ValueError('matte candidate limited to 8MP')
    src = np.asarray(im)
    raw = mask(binary_mask, im.size)
    if np.any(src[:, :, 3] != 255) or not np.isin(raw, [0, 255]).all():
        raise ValueError('opaque source and binary mask required; preserve existing alpha separately')
    if not 1 <= radius <= 12 or min(im.size) <= 2 * radius + 2:
        raise ValueError('invalid radius or image too small')
    bg = np.array([int(v) for v in background.split(',')], np.float32)
    if bg.shape != (3,) or np.any((bg < 0) | (bg > 255)):
        raise ValueError('background must be R,G,B in 0..255')
    k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * radius + 1, 2 * radius + 1))
    fg = cv2.erode(raw, k, borderType=cv2.BORDER_CONSTANT, borderValue=0) > 0
    outer = cv2.dilate(raw, k) > 0
    if not fg.any() or outer.all():
        raise ValueError('requires interior foreground and background seeds')
    band = outer & ~fg
    # 最近傍の確定前景色を使う。背景と色が近い領域は推定不能として保持する。
    _, labels = cv2.distanceTransformWithLabels(np.uint8(~fg), cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    lut = np.zeros((int(labels.max()) + 1, 3), np.float32)
    lut[labels[fg]] = src[fg, :3]
    colors = lut[labels[band]]
    obs = src[band, :3].astype(np.float32)
    delta = colors - bg
    denom = (delta * delta).sum(axis=1)
    valid = denom >= 30 ** 2
    alpha = np.clip(((obs - bg) * delta).sum(axis=1) / np.maximum(denom, 1), 0, 1)
    estimated = bg + alpha[:, None] * delta
    valid &= np.max(np.abs(estimated - obs), axis=1) <= 18
    out_arr = src.copy()
    out_arr[:, :, 3] = raw
    out_arr[raw == 0, :3] = 0
    yy, xx = np.where(band)
    y, x = yy[valid], xx[valid]
    out_arr[y, x, :3] = np.rint(colors[valid]).astype(np.uint8)
    out_arr[y, x, 3] = np.rint(alpha[valid] * 255).astype(np.uint8)
    out_arr[out_arr[:, :, 3] == 0, :3] = 0
    inferred = np.zeros(raw.shape, np.uint8)
    inferred[y, x] = 255
    out = fresh(output)
    candidate = Image.fromarray(out_arr)
    candidate.save(out / 'candidate.png')
    Image.fromarray(inferred).save(out / 'estimated-mask.png')
    baseline = src.copy(); baseline[:, :, 3] = raw
    Image.fromarray(baseline).save(out / 'before.png')
    Image.fromarray(np.abs(out_arr[:, :, 3].astype(np.int16) - raw).astype(np.uint8)).save(out / 'alpha-difference.png')
    def error(a):
        t = a[:, :, 3:4].astype(np.float32) / 255
        composite = a[:, :, :3] * t + bg * (1 - t)
        return float(np.abs(composite[band] - src[band, :3]).mean()) if band.any() else None
    report = {'status': 'candidate_only_manual_review_required', 'source_sha256': sha(image), 'mask_sha256': sha(binary_mask),
              'candidate_sha256': sha(out / 'candidate.png'), 'background_rgb': bg.astype(int).tolist(), 'radius': radius,
              'estimated_pixels': int(valid.sum()), 'ambiguous_pixels': int((~valid).sum()),
              'band_recomposition_mae_before': error(baseline), 'band_recomposition_mae_after': error(out_arr),
              'limitations': 'known uniform background, approximate sRGB mixture; not general alpha matting', 'automatic_adoption': False}
    write_json(out / 'report.json', report)
    return report


def import_layers(master, mapping, output):
    """明示的な対応表からPNGレイヤーを取り込み、推定領域と出典を保存する。"""
    im = rgba(master)
    spec = read_json(mapping)
    base = Path(mapping).resolve().parent
    entries = spec['parts']
    ids = [check_id(p['id']) for p in entries]
    if not ids or len(ids) != len(set(ids)) or len(ids) > 128:
        raise ValueError('1..128 unique layer IDs required')
    if spec['master_sha256'] != sha(master):
        raise ValueError('mapping/master hash mismatch')
    out = fresh(output)
    shutil.copyfile(master, out / 'master.png')
    (out / 'layers').mkdir()
    parts = []
    for entry in entries:
        pid = entry['id']
        source = local(base, entry['file'])
        with Image.open(source) as raw:
            if raw.format != 'PNG' or raw.mode != 'RGBA':
                raise ValueError('layer must be RGBA PNG')
        layer = rgba(source)
        if layer.size != im.size:
            raise ValueError('layer must already match master canvas; no silent resizing')
        provenance = entry['provenance']
        if not all(provenance.get(k) for k in ('provider', 'model', 'version', 'method')):
            raise ValueError('explicit layer provenance required')
        layer.save(out / 'layers' / f'{pid}.png')
        p = {k: entry[k] for k in ('id', 'pivot', 'draw_order', 'parent', 'side', 'semantic', 'visible') if k in entry}
        p.update(layer=f'layers/{pid}.png', provenance=dict(provenance, original_layer_sha256=sha(source), mapping_sha256=sha(mapping)))
        # AI生成レイヤーは可視領域全体を推定として扱う。真の遮蔽領域の特定を保証しない。
        if provenance['method'] != 'existing-layer':
            inferred = np.uint8(np.asarray(layer)[:, :, 3] > 0) * 255
            Image.fromarray(inferred).save(out / 'layers' / f'{pid}-inferred.png')
            p['inferred_mask'] = f'layers/{pid}-inferred.png'
        parts.append(p)
    write_json(out / 'plan.json', {'master': 'master.png', 'parts': parts, 'view': spec.get('view', 'unknown')})
    build(out / 'plan.json', out / 'bundle')
    from preview import inspect
    qa = inspect(out / 'bundle', out / 'qa')
    report = {'status': 'candidate_only_manual_review_required', 'master_sha256': sha(master), 'mapping_sha256': sha(mapping),
              'parts': len(parts), 'reconstruction': qa['metrics'], 'model_execution_verified': False}
    write_json(out / 'report.json', report)
    return report


def psd_export(psd_path, output):
    """通常合成のフラットな8bit RGB PSDを、手動対応付け用PNGへ展開する。"""
    from importlib.metadata import version
    from psd_tools import PSDImage
    from psd_tools.constants import BlendMode, ColorMode, Resource
    psd = PSDImage.open(psd_path)
    w, h = psd.size
    if psd.depth != 8 or psd.color_mode != ColorMode.RGB or w * h > 32_000_000:
        raise ValueError('only 8bit RGB PSD <=32MP supported')
    if Resource.ICC_PROFILE in psd.image_resources:
        raise ValueError('normalize PSD color profile to untagged sRGB first')
    layers = list(psd)
    if not 1 <= len(layers) <= 128:
        raise ValueError('1..128 flat layers required')
    # グループ・特殊合成・効果は忠実に再現できないため拒否する。
    for layer in layers:
        if (layer.kind != 'pixel' or layer.blend_mode != BlendMode.NORMAL or layer.clipping
                or layer.opacity != 255 or layer.fill_opacity != 255 or layer.has_mask()
                or layer.has_vector_mask() or layer.has_effects()):
            raise ValueError('unsupported PSD layer: ' + layer.name)
        x, y, r, b = layer.bbox
        if not (0 <= x < r <= w and 0 <= y < b <= h):
            raise ValueError('empty or off-canvas PSD layer: ' + layer.name)
    out = fresh(output)
    rows = []
    for i, layer in enumerate(layers):
        pixel = layer.topil(apply_icc=False)
        x, y, r, b = layer.bbox
        if pixel is None or pixel.size != (r-x, b-y) or pixel.mode not in ('RGB', 'RGBA'):
            raise ValueError('unsupported pixel data')
        full = Image.new('RGBA', (w, h))
        full.paste(pixel.convert('RGBA'), (x, y))
        name = f'layer_{i:03d}.png'
        full.save(out / name)
        rows.append({'index': i, 'name': layer.name, 'file': name, 'draw_order': i,
                     'visible': bool(layer.visible), 'bbox': list(layer.bbox), 'sha256': sha(out / name)})
    report = {'status': 'manual_mapping_required', 'psd_sha256': sha(psd_path), 'canvas': [w, h],
              'psd_tools_version': version('psd-tools'), 'layers': rows,
              'limitations': 'untagged sRGB assumed; PSD editor fidelity unverified; map to original master explicitly'}
    write_json(out / 'index.json', report)
    return report
