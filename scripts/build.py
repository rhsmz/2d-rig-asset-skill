"""指定マスクによる切り出しと、外部で制作済みの補完レイヤーの取り込み。"""
from pathlib import Path

import numpy as np
from PIL import Image

from core import VERSION, check_id, fresh, local, mask, read_json, rgba, sha, validate_manifest, write_json


def build(plan_path, output):
    plan_path = Path(plan_path)
    base = plan_path.resolve().parent
    plan = read_json(plan_path)
    source = local(base, plan['master'])
    master = rgba(source)
    if master.getchannel('A').getextrema()[0] == 255:
        raise ValueError('master needs transparent background; normalize separately')
    output = fresh(output)
    (output / 'parts').mkdir()
    (output / 'inferred').mkdir()
    master.save(output / 'master.png')
    m = {'schema_version': 1, 'tool_version': VERSION, 'source_sha256': sha(source),
         'plan_sha256': sha(plan_path), 'master_sha256': sha(output / 'master.png'),
         'canvas': {'size': list(master.size), 'origin': 'top-left', 'units': 'px', 'alpha': 'straight', 'color': 'assumed-sRGB'},
         'view': plan.get('view', 'unknown'), 'granularity': plan.get('granularity', 'custom'),
         'motions': plan.get('motions', []), 'parts': []}
    for s in plan['parts']:
        pid = check_id(s['id'])
        if any(p['id'] == pid for p in m['parts']):
            raise ValueError('duplicate id')
        inferred = None
        # 入力済みレイヤーはキャンバス原点を一致させて受領する。
        if 'layer' in s:
            source_part = local(base, s['layer'])
            im = rgba(source_part)
            if im.size != master.size:
                raise ValueError('layer must match master canvas')
            provenance = s['provenance']
            if not all(provenance.get(k) for k in ('provider', 'model', 'version', 'method')):
                raise ValueError('layer provenance is required')
            if s.get('inferred_mask'):
                inferred_source = local(base, s['inferred_mask'])
                inferred = mask(inferred_source, master.size)
                if np.any((inferred > 0) & (np.asarray(im)[:, :, 3] == 0)):
                    raise ValueError('inferred mask outside part')
            elif provenance['method'] != 'existing-layer':
                raise ValueError('generated layer requires inferred mask (or full coverage mask)')
        else:
            source_part = local(base, s['mask'])
            a = np.asarray(master).copy()
            coverage = mask(source_part, master.size).astype(np.uint16)
            a[:, :, 3] = ((a[:, :, 3].astype(np.uint16) * coverage + 127) // 255).astype(np.uint8)
            a[a[:, :, 3] == 0, :3] = 0
            im = Image.fromarray(a)
            provenance = {'provider': 'local', 'model': 'none', 'version': VERSION, 'method': 'mask-only'}
        box = im.getchannel('A').getbbox()
        if box is None:
            raise ValueError('empty part: ' + pid)
        x, y, r, b = box
        path = f'parts/{pid}.png'
        im.crop(box).save(output / path)
        p = {'id': pid, 'semantic': s.get('semantic', pid), 'side': s.get('side', 'unknown'),
             'draw_order': s['draw_order'], 'bbox': [x, y, r-x, b-y], 'pivot': s['pivot'],
             'parent': s.get('parent'), 'file': path, 'sha256': sha(output / path),
             'visible': s.get('visible', True), 'review': 'pending',
             'provenance': dict(provenance, input_sha256=sha(source_part), master_source_sha256=m['source_sha256']),
             'completion': 'estimated' if inferred is not None and np.any(inferred) else ('not_performed' if 'mask' in s and 'layer' not in s else 'unknown_or_existing')}
        if inferred is not None:
            ip = f'inferred/{pid}.png'
            Image.fromarray(inferred).crop(box).save(output / ip)
            p.update(inferred_mask=ip, inferred_mask_sha256=sha(output / ip), inferred_pixels=int(np.count_nonzero(inferred)))
        m['parts'].append(p)
    validate_manifest(m)
    write_json(output / 'manifest.json', m)
    return m
