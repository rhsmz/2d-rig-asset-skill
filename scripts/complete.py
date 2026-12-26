"""小さな単色関節向けの限定的なCPU補完候補。意味的な生成ではない。"""
import numpy as np
from PIL import Image
from core import VERSION, fresh, mask, rgba, sha, write_json


def complete(layer, fill_mask, output, max_steps=8):
    im=rgba(layer)
    wanted=mask(fill_mask,im.size)>0
    a=np.array(im)
    if np.any(wanted & (a[:,:,3]>0)) or not wanted.any():
        raise ValueError('fill mask must specify nonempty transparent pixels only')
    if not 1<=max_steps<=32:
        raise ValueError('max_steps must be 1..32')
    # 元の可視画素は変更せず、指定領域に隣接する完全不透明色を伝播する。
    filled=np.zeros(wanted.shape,dtype=bool)
    for _ in range(max_steps):
        old=a.copy()
        next_filled=np.zeros(wanted.shape,dtype=bool)
        for axis,shift in ((0,1),(0,-1),(1,1),(1,-1)):
            near=np.roll(old,shift,axis=axis)
            eligible=(near[:,:,3]==255)&wanted&~filled&~next_filled
            if axis==0: eligible[0 if shift==1 else -1,:]=False
            else: eligible[:,0 if shift==1 else -1]=False
            a[eligible]=near[eligible]
            next_filled |= eligible
        filled |= next_filled
        if not next_filled.any(): break
    output=fresh(output)
    Image.fromarray(a).save(output/'layer.png')
    Image.fromarray(np.uint8(filled)*255).save(output/'inferred-mask.png')
    Image.fromarray(np.uint8(wanted & ~filled)*255).save(output/'unfilled-mask.png')
    report={'method':'neighbor-color-propagation','provider':'local','model':'none','version':VERSION,
            'input_sha256':sha(layer),'fill_mask_sha256':sha(fill_mask),'max_steps':max_steps,
            'filled_pixels':int(filled.sum()),'unfilled_pixels':int((wanted & ~filled).sum()),
            'output_sha256':sha(output/'layer.png'),'status':'estimated_manual_review_required'}
    write_json(output/'report.json',report)
    return report
