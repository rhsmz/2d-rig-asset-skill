"""ローカル生成ツールとのファイル交換。推論・通信・自動採用は行わない。"""
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

from core import VERSION, clone_bundle, fresh, load_bundle, local, mask, read_json, rgba, sha, write_json
from preview import inspect


def full_part(bundle, manifest, part):
    """クロップ済み素材を元のキャンバス座標に戻す。"""
    image = Image.new('RGBA', tuple(manifest['canvas']['size']))
    image.paste(rgba(local(bundle, part['file'])), tuple(part['bbox'][:2]))
    return image


def repair_export(bundle, part_id, fill_mask, provider, model, model_version, output):
    """未承認パーツの透明領域だけを補完するオフライン作業票を作る。"""
    manifest = load_bundle(bundle)
    part = next(p for p in manifest['parts'] if p['id'] == part_id)
    if part['review'] == 'accepted':
        raise ValueError('accepted part is locked')
    if not all(isinstance(v, str) and v.strip() for v in (provider, model, model_version)):
        raise ValueError('provider/model/version required')
    image = full_part(bundle, manifest, part)
    wanted = mask(fill_mask, image.size)
    # 意図しない半透明輪郭の上書きを避けるため、許可範囲は二値かつ完全透明な画素に限定する。
    if not np.isin(wanted, [0, 255]).all() or not wanted.any() or np.any((wanted > 0) & (np.asarray(image)[:, :, 3] > 0)):
        raise ValueError('fill mask must be nonempty binary L, transparent pixels only')
    output = fresh(output)
    image.save(output / 'part.png')
    Image.fromarray(wanted).save(output / 'fill-mask.png')
    shutil.copyfile(local(bundle, 'master.png'), output / 'master.png')
    job = {'schema_version': 1, 'tool_version': VERSION, 'state': 'offline_exchange_no_inference',
           'part_id': part_id, 'canvas': manifest['canvas'], 'manifest_sha256': sha(Path(bundle) / 'manifest.json'),
           'part_sha256': part['sha256'], 'master_sha256': manifest['master_sha256'],
           'provider': provider, 'model': model, 'model_version': model_version,
           'inputs': {name: sha(output / name) for name in ('part.png', 'fill-mask.png', 'master.png')},
           'fill_pixels': int(np.count_nonzero(wanted)), 'network_allowed': False, 'billing_allowed': False,
           'result_format': 'full-canvas untagged sRGB RGBA PNG; nonzero alpha only for proposed additions'}
    write_json(output / 'job.json', job)
    return job


def repair_import(bundle, job_dir, result, output, pose_path=None):
    """生成結果を許可範囲だけに合成し、未承認の候補バンドルとQAを出力する。"""
    manifest = load_bundle(bundle)
    job_dir = Path(job_dir)
    job = read_json(job_dir / 'job.json')
    if (job['schema_version'] != 1 or job['state'] != 'offline_exchange_no_inference'
            or job['manifest_sha256'] != sha(Path(bundle) / 'manifest.json')
            or job['master_sha256'] != manifest['master_sha256'] or job['canvas'] != manifest['canvas']):
        raise ValueError('stale or incompatible repair job')
    part = next(p for p in manifest['parts'] if p['id'] == job['part_id'])
    if part['review'] == 'accepted' or part['sha256'] != job['part_sha256']:
        raise ValueError('locked or changed part')
    for name in ('part.png', 'fill-mask.png', 'master.png'):
        if sha(local(job_dir, name)) != job['inputs'][name]:
            raise ValueError('job input integrity mismatch')
    old_image = full_part(bundle, manifest, part)
    old = np.asarray(old_image)
    if not np.array_equal(old, np.asarray(rgba(job_dir / 'part.png'))) or sha(job_dir / 'master.png') != manifest['master_sha256']:
        raise ValueError('job source mismatch')
    wanted = mask(job_dir / 'fill-mask.png', old_image.size)
    if (not np.isin(wanted, [0, 255]).all() or not wanted.any()
            or np.any((wanted > 0) & (old[:, :, 3] > 0)) or np.count_nonzero(wanted) != job['fill_pixels']):
        raise ValueError('invalid repair mask')
    # 透過PNG以外は拒否する。RGB出力を不透明な補完と誤解しない。
    with Image.open(result) as raw:
        if raw.format != 'PNG' or raw.mode != 'RGBA' or raw.size != old_image.size:
            raise ValueError('result must be full-canvas RGBA PNG')
    generated = np.asarray(rgba(result))
    visible = old[:, :, 3] > 0
    allowed = wanted > 0
    added = allowed & (generated[:, :, 3] > 0)
    if not added.any():
        raise ValueError('result contains no usable additions')
    merged = old.copy()
    merged[added] = generated[added]
    # 元の推定領域も保持し、今回新たに生成された全画素を推定扱いにする。
    inferred = np.zeros(allowed.shape, dtype=np.uint8)
    if part.get('inferred_mask'):
        x, y, w, h = part['bbox']
        inferred[y:y+h, x:x+w] = mask(local(bundle, part['inferred_mask']), (w, h))
    inferred[added] = 255
    result_image = Image.fromarray(merged)
    x, y, r, b = result_image.getchannel('A').getbbox()
    output = fresh(output)
    revision = clone_bundle(bundle, output / 'revision', manifest)
    result_image.crop((x, y, r, b)).save(revision / part['file'])
    inferred_path = f"inferred/{part['id']}.png"
    (revision / 'inferred').mkdir(exist_ok=True)
    Image.fromarray(inferred).crop((x, y, r, b)).save(revision / inferred_path)
    previous_sha = part['sha256']
    part.update(bbox=[x, y, r-x, b-y], sha256=sha(revision / part['file']),
                inferred_mask=inferred_path, inferred_mask_sha256=sha(revision / inferred_path),
                inferred_pixels=int(np.count_nonzero(inferred)), completion='estimated', review='pending')
    part.setdefault('derivations', []).append({'method': 'offline-repair-import', 'previous_sha256': previous_sha,
         'job_sha256': sha(job_dir / 'job.json'), 'result_sha256': sha(result), 'provider': job['provider'],
         'model': job['model'], 'model_version': job['model_version'], 'model_execution_verified': False})
    manifest['tool_version'] = VERSION
    write_json(revision / 'manifest.json', manifest)
    load_bundle(revision)
    old_image.save(output / 'before.png')
    result_image.save(output / 'after.png')
    Image.fromarray(np.uint8(added) * 255).save(output / 'added-mask.png')
    Image.fromarray(np.uint8(allowed & ~added) * 255).save(output / 'unfilled-mask.png')
    qa = inspect(revision, output / 'qa', pose_path)
    report = {'status': 'candidate_only_manual_review_required', 'part_id': part['id'],
              'source_manifest_sha256': job['manifest_sha256'], 'candidate_manifest_sha256': sha(revision / 'manifest.json'),
              'job_sha256': sha(job_dir / 'job.json'), 'result_sha256': sha(result),
              'added_pixels': int(added.sum()), 'unfilled_pixels': int((allowed & ~added).sum()),
              'discarded_visible_changes': int((visible & np.any(generated != old, axis=2)).sum()),
              'discarded_outside_additions': int((~visible & ~allowed & (generated[:, :, 3] > 0)).sum()),
              'preserved_visible_pixels': int(visible.sum()), 'reconstruction': qa['metrics'],
              'pose_count': len(qa['poses']), 'model_execution_verified': False, 'approval': 'required'}
    write_json(output / 'report.json', report)
    return report


def repair_adopt(bundle, candidate_dir, approved_sha, output):
    """利用者が承認した候補マニフェストだけを現行バンドルから派生させる。"""
    from workflow import replace
    candidate_dir = Path(candidate_dir)
    report = read_json(candidate_dir / 'report.json')
    revision = local(candidate_dir, 'revision')
    if (report['status'] != 'candidate_only_manual_review_required'
            or report['source_manifest_sha256'] != sha(Path(bundle) / 'manifest.json')
            or report['candidate_manifest_sha256'] != approved_sha
            or sha(revision / 'manifest.json') != approved_sha):
        raise ValueError('repair approval or source mismatch')
    # replaceが現行のロック・全ファイルハッシュ・リグ情報を再検証し、対象以外を保持する。
    replace(bundle, revision, report['part_id'], output)
    manifest = load_bundle(output)
    part = next(p for p in manifest['parts'] if p['id'] == report['part_id'])
    part.setdefault('derivations', []).append({'method': 'repair-adopt', 'approved_candidate_manifest_sha256': approved_sha,
                                               'report_sha256': sha(candidate_dir / 'report.json')})
    manifest['tool_version'] = VERSION
    write_json(Path(output) / 'manifest.json', manifest)
    return manifest
