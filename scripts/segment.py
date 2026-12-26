"""座標プロンプト付きローカル分割。自動意味認識や遮蔽補完ではない。"""
from importlib.metadata import version
from pathlib import Path

import numpy as np
from PIL import Image

from core import fresh, read_json, rgba, sha, write_json


def prompts(path, size):
    p = read_json(path)
    w, h = size
    box = p['box']
    points = p.get('points', [])
    if (len(box) != 4 or any(type(v) is not int for v in box)
            or not (0 <= box[0] < box[2] <= w and 0 <= box[1] < box[3] <= h)):
        raise ValueError('invalid box (exclusive right/bottom)')
    for v in points:
        if len(v) != 3 or any(type(n) is not int for n in v) or not (0 <= v[0] < w and 0 <= v[1] < h and v[2] in (0, 1)):
            raise ValueError('invalid point [x,y,label]')
        if v[2] == 1 and not (box[0] <= v[0] < box[2] and box[1] <= v[1] < box[3]):
            raise ValueError('positive point outside box')
    if len({tuple(v[:2]) for v in points}) != len(points):
        raise ValueError('duplicate point')
    return box, points


def grabcut(rgb, box, points):
    import cv2
    # 矩形外を背景とし、指定点を確定ラベルとして扱う。
    x, y, r, b = box
    labels = np.full(rgb.shape[:2], cv2.GC_BGD, np.uint8)
    labels[y:b, x:r] = cv2.GC_PR_FGD
    for px, py, label in points:
        labels[py, px] = cv2.GC_FGD if label else cv2.GC_BGD
    if not np.any(labels == cv2.GC_BGD):
        raise ValueError('GrabCut requires background seeds')
    cv2.grabCut(rgb, labels, None, np.zeros((1, 65), np.float64), np.zeros((1, 65), np.float64), 5, cv2.GC_INIT_WITH_MASK)
    return np.isin(labels, [cv2.GC_FGD, cv2.GC_PR_FGD]), {'backend_version': cv2.__version__, 'score': None}


def sam2(rgb, box, points, checkpoint, config, device):
    if not checkpoint or not config or not Path(checkpoint).is_file():
        raise ValueError('local checkpoint and config required')
    import torch
    from sam2.build_sam import build_sam2
    from sam2.sam2_image_predictor import SAM2ImagePredictor
    if device == 'cuda' and not torch.cuda.is_available():
        raise ValueError('CUDA unavailable; explicitly choose cpu if supported')
    # 重みは信頼済みのローカルファイルだけ。自動取得は行わない。
    predictor = SAM2ImagePredictor(build_sam2(config, str(Path(checkpoint).resolve()), device=device))
    with torch.inference_mode():
        predictor.set_image(rgb)
        masks, scores, _ = predictor.predict(point_coords=np.array([v[:2] for v in points], np.float32) if points else None,
            point_labels=np.array([v[2] for v in points], np.int32) if points else None,
            box=np.array([box[0], box[1], box[2]-1, box[3]-1], np.float32), multimask_output=True)
    if not np.isfinite(scores).all() or not len(scores):
        raise ValueError('invalid SAM2 scores')
    i = int(np.argmax(scores))
    return masks[i], {'backend_version': version('SAM-2'), 'torch_version': torch.__version__, 'score': float(scores[i]),
                      'checkpoint_sha256': sha(checkpoint), 'config': config, 'device': device}


def segment(image, prompt, output, backend='grabcut', checkpoint=None, config=None, device='cpu'):
    if backend not in ('grabcut', 'sam2') or device not in ('cpu', 'cuda'):
        raise ValueError('unsupported backend or device')
    if backend == 'grabcut' and (checkpoint or config or device != 'cpu'):
        raise ValueError('GrabCut is CPU only; no model arguments')
    im = rgba(image)
    box, points = prompts(prompt, im.size)
    rgb = np.array(Image.alpha_composite(Image.new('RGBA', im.size, 'white'), im).convert('RGB'))
    result, meta = grabcut(rgb, box, points) if backend == 'grabcut' else sam2(rgb, box, points, checkpoint, config, device)
    result = np.asarray(result)
    if result.shape != (im.height, im.width) or not np.isin(result, [0, 1]).all():
        raise ValueError('invalid prediction shape or values')
    # 分割で元の透明画素を復活させない。半透明のアルファ値も保持する。
    a = np.array(im)
    selected = result.astype(bool) & (a[:, :, 3] > 0)
    if not selected.any():
        raise ValueError('empty segmentation')
    misses = sum(bool(selected[y, x]) != bool(label) for x, y, label in points)
    a[~selected] = 0
    out = fresh(output)
    Image.fromarray(selected.astype(np.uint8)*255).save(out/'mask.png')
    Image.fromarray(a).save(out/'foreground.png')
    report = dict(backend=backend, **meta, source_sha256=sha(image), prompt_sha256=sha(prompt),
                  mask_sha256=sha(out/'mask.png'), foreground_sha256=sha(out/'foreground.png'),
                  selected_pixels=int(selected.sum()), point_mismatches=misses, status='manual_review_required',
                  limitation='binary boundary; no matting, semantic labels or hidden pixels')
    write_json(out/'report.json', report)
    return report
