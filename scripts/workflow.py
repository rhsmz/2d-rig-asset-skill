"""明示承認されたレビュー、差し替え、連携準備、生成要求の作成。"""
import copy
import shutil
from pathlib import Path

from core import clone_bundle, fresh, load_bundle, local, read_json, sha, validate_manifest, write_json


def review(bundle, part_id, status, expected_sha, output):
    m = load_bundle(bundle)
    p = next(p for p in m['parts'] if p['id']==part_id)
    if p['sha256'] != expected_sha:
        raise ValueError('review hash mismatch')
    output = clone_bundle(bundle,output,m)
    p['review'] = status
    write_json(output/'manifest.json',m)


def replace(bundle, revision, part_id, output):
    a,b = load_bundle(bundle),load_bundle(revision)
    if a['master_sha256'] != b['master_sha256']:
        raise ValueError('master changed')
    old = next(p for p in a['parts'] if p['id']==part_id)
    new = copy.deepcopy(next(p for p in b['parts'] if p['id']==part_id))
    if old['review']=='accepted':
        raise ValueError('accepted part is locked; explicitly mark pending in a new revision first')
    if any(old[k]!=new[k] for k in ('parent','pivot','draw_order','side','semantic','visible')):
        raise ValueError('replacement changes rig metadata')
    new['review']='pending'
    new.setdefault('derivations',[]).append({'method':'replace','previous_sha256':old['sha256']})
    index = a['parts'].index(old)
    output = clone_bundle(bundle,output,a)
    if old.get('inferred_mask'):
        (output/old['inferred_mask']).unlink()
    for key in ('file','inferred_mask'):
        if new.get(key):
            dst=output/new[key]
            dst.parent.mkdir(exist_ok=True,parents=True)
            shutil.copyfile(local(revision,new[key]),dst)
    a['parts'][index]=new
    validate_manifest(a)
    write_json(output/'manifest.json',a)


def handoff(bundle, target, output):
    m=load_bundle(bundle)
    output=fresh(output)
    (output/'images').mkdir()
    for p in m['parts']:
        shutil.copyfile(local(bundle,p['file']),output/'images'/f"{p['id']}.png")
    write_json(output/'handoff.json',{'target':target,'status':'editor_compatibility_unverified','source_manifest_sha256':sha(Path(bundle)/'manifest.json'),
        'canvas':m['canvas'],'parts':[dict(p,image=f"images/{p['id']}.png") for p in m['parts']],
        'instructions':'Import / place images manually. This is neutral metadata, not a native editor format. PSD and rig export are not implemented.'})


def request(bundle, part_id, provider, model, version, output):
    m=load_bundle(bundle)
    p=next(p for p in m['parts'] if p['id']==part_id)
    if p['review']=='accepted':
        raise ValueError('accepted part is locked')
    output=fresh(output)
    write_json(output/'request.json',{'provider':provider,'model':model,'version':version,'part':p,'master_sha256':m['master_sha256'],
        'canvas':m['canvas'],'state':'request_only_no_execution','network_allowed':False,'billing_allowed':False,
        'instructions':'Preserve design, palette, linework, scale, original visible pixels. Return full-canvas RGBA and L inferred mask; disclose estimates. Local processing first. No remote upload or billing without explicit user authorization.'})
