"""CPUノイズ検査と非破壊の限定補正。数値は実験的なヒューリスティック。"""
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

from core import VERSION, clone_bundle, fresh, load_bundle, local, mask, read_json, rgba, sha, write_json

THRESHOLDS = {'min_side': 32, 'min_pixels': 256, 'stripe_row_chroma': 3.0, 'stripe_fraction': .12,
              'block_ratio': 2.5, 'block_min_difference': 2.0, 'luma_edge': 12, 'chroma_edge': 20}


def analyze(im):
    a = np.asarray(im)
    h, w = a.shape[:2]
    ycc = np.asarray(im.convert('RGB').convert('YCbCr')).astype(np.float32)
    # 半透明境界と主線を除外し、色差の局所変化だけを調べる。
    opaque = Image.fromarray(np.uint8(a[:, :, 3] == 255)*255)
    interior = np.asarray(opaque.filter(ImageFilter.MinFilter(3))) == 255
    interior[[0, -1], :] = False
    interior[:, [0, -1]] = False
    dy = np.max(np.abs(ycc - np.roll(ycc, 1, axis=0)), axis=2)
    dx = np.max(np.abs(ycc - np.roll(ycc, 1, axis=1)), axis=2)
    safe = interior & (dy < THRESHOLDS['chroma_edge']) & (dx < THRESHOLDS['chroma_edge'])
    lum = ycc[:, :, 0]
    safe &= (np.abs(lum-np.roll(lum, 1, axis=0)) < THRESHOLDS['luma_edge']) & (np.abs(lum-np.roll(lum, 1, axis=1)) < THRESHOLDS['luma_edge'])
    safe = np.asarray(Image.fromarray(np.uint8(safe)*255).filter(ImageFilter.MinFilter(3))) == 255
    residual = ycc[:, :, 1:] - (np.roll(ycc[:, :, 1:], 1, axis=0) + np.roll(ycc[:, :, 1:], -1, axis=0))/2
    hit = np.zeros((h,w), dtype=bool)
    report = {'eligible_pixels': int(safe.sum()), 'thresholds': THRESHOLDS,
              'color_mottle': {'status': 'unsupported'}, 'generation_burn': {'status': 'unsupported_as_distinct_cause'},
              'alpha_fringe': {'status': 'unsupported'}}
    if min(h,w) < THRESHOLDS['min_side'] or safe.sum() < THRESHOLDS['min_pixels']:
        report.update(chroma_banding={'status': 'not_evaluable'}, compression_blocks={'status': 'not_evaluable'})
        return report, hit, ycc, residual
    scores = []
    flagged = 0
    for y in range(2,h-2):
        eligible = safe[y]
        if eligible.sum() < 16:
            continue
        # 行の大半で同じ符号を持つ色差残差のみを縞候補とする。
        med = np.median(residual[y,eligible], axis=0)
        ch = int(np.argmax(np.abs(med)))
        score = float(abs(med[ch]))
        scores.append(score)
        if score >= THRESHOLDS['stripe_row_chroma']:
            same = eligible & (residual[y,:,ch]*np.sign(med[ch]) >= THRESHOLDS['stripe_row_chroma']/2)
            if same.sum()/eligible.sum() >= .65:
                hit[y] = same
                flagged += 1
    fraction = flagged/len(scores) if scores else None
    status = 'not_evaluable' if len(scores)<8 else ('suspect' if fraction >= THRESHOLDS['stripe_fraction'] else 'pass')
    report['chroma_banding'] = {'status': status, 'flagged_row_fraction': fraction, 'eligible_rows': len(scores)}
    # 8px周期の境界差を全位相で検査する。JPEG由来の確定ではない。
    phase_results = []
    for axis in (0,1):
        diff = np.mean(np.abs(np.diff(ycc, axis=axis)), axis=2)
        eligible = (interior[1:,:] & interior[:-1,:]) if axis == 0 else (interior[:,1:] & interior[:,:-1])
        phases = []
        for phase in range(8):
            sel = np.arange(diff.shape[axis]) % 8 == phase
            vals = diff[sel,:][eligible[sel,:]] if axis == 0 else diff[:,sel][eligible[:,sel]]
            phases.append(float(vals.mean()) if vals.size >= 32 else None)
        if all(v is not None for v in phases):
            peak = max(phases)
            ratio = peak/max(float(np.median(phases)), .1)
            phase_results.append({'axis': axis, 'peak_phase': phases.index(peak), 'ratio': ratio, 'peak': peak})
    report['compression_blocks'] = {'status': 'not_evaluable' if not phase_results else ('suspect' if any(p['ratio']>=THRESHOLDS['block_ratio'] and p['peak']>=THRESHOLDS['block_min_difference'] for p in phase_results) else 'pass'), 'phases': phase_results}
    if status != 'suspect':
        hit[:] = False
    return report, hit, ycc, residual


def evidence(im, hit, output):
    Image.fromarray(np.uint8(hit)*255).save(output / 'detection-map.png')
    a = np.asarray(im)
    visible = a[:,:,3] > 0
    # 可視域のRGB各チャンネルを個別に拡大する。検査専用で素材には適用しない。
    for i, ch in enumerate('rgb'):
        v = a[:,:,i].astype(float)
        if visible.any():
            lo, hi = np.percentile(v[visible], [2,98])
            v = np.clip((v-lo)*255/max(hi-lo,1),0,255)
        v[~visible] = 0
        Image.fromarray(v.astype(np.uint8)).save(output / f'levels-{ch}.png')


def detect(image, output):
    im = rgba(image)
    output = fresh(output)
    report, hit, _, _ = analyze(im)
    evidence(im, hit, output)
    report.update(source_sha256=sha(image), tool_version=VERSION, overall='manual_review_required')
    write_json(output / 'report.json', report)
    return report


def propose(image, protect, output):
    im = rgba(image)
    protect_array = mask(protect, im.size)
    output = fresh(output)
    before, hit, ycc, residual = analyze(im)
    evidence(im, hit, output)
    # 保護マスクは必須。境界を含む周囲1pxも処理対象から除外する。
    protection = np.asarray(Image.fromarray(protect_array).filter(ImageFilter.MaxFilter(3))) > 0
    target = hit & ~protection
    corrected = ycc.copy()
    corrected[:,:,1:] -= np.clip(residual, -12, 12)*.65
    converted = np.asarray(Image.fromarray(np.uint8(np.clip(np.rint(corrected),0,255)), 'YCbCr').convert('RGB'))
    a = np.asarray(im).copy()
    a[target,:3] = converted[target]
    candidate = Image.fromarray(a)
    candidate.save(output / 'candidate.png')
    im.save(output / 'before.png')
    Image.fromarray(np.uint8(target)*255).save(output / 'applied-mask.png')
    diff = np.max(np.abs(a.astype(np.int16)-np.asarray(im).astype(np.int16)),axis=2)
    Image.fromarray(np.uint8(np.clip(diff*8,0,255))).save(output / 'difference-x8.png')
    after, _, _, _ = analyze(candidate)
    report = {'tool_version': VERSION, 'source_sha256': sha(image), 'protection_sha256': sha(protect),
              'candidate_sha256': sha(output/'candidate.png'), 'before': before, 'after': after,
              'changed_pixels': int((diff>0).sum()), 'target_pixels': int(target.sum()),
              'parameters': {'strength': .65, 'max_chroma_delta': 12, 'protection_dilation': 1},
              'status': 'candidate_only' if (diff>0).any() else 'no_change', 'approval': 'required'}
    write_json(output/'report.json',report)
    return report


def adopt(bundle, part_id, candidate_dir, approved_sha, output):
    m = load_bundle(bundle)
    p = next(p for p in m['parts'] if p['id'] == part_id)
    if p['review'] == 'accepted':
        raise ValueError('accepted part is locked; explicitly reopen review first')
    d = Path(candidate_dir)
    r = read_json(d/'report.json')
    image = d/'candidate.png'
    if r['status'] != 'candidate_only' or r['source_sha256'] != p['sha256'] or sha(image) != r['candidate_sha256'] or sha(image) != approved_sha:
        raise ValueError('candidate approval / source mismatch or no change')
    old, new = [np.asarray(rgba(v)) for v in (local(bundle,p['file']),image)]
    if old.shape != new.shape or not np.array_equal(old[:,:,3],new[:,:,3]):
        raise ValueError('candidate geometry/alpha changed')
    import shutil
    output = clone_bundle(bundle, output, m)
    shutil.copyfile(image, output/p['file'])
    p['sha256'] = approved_sha
    p['review'] = 'pending'
    p.setdefault('derivations',[]).append({'method':'noise-candidate-adopt','report_sha256':sha(d/'report.json'),'source_sha256':r['source_sha256'],'candidate_sha256':approved_sha})
    write_json(output/'manifest.json',m)
    return m
