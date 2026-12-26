"""人工素材による回帰テスト。外部サービス・第三者画像は使用しない。"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
from build import build
from complete import complete
from core import load_bundle, read_json, sha, write_json
from noise import analyze, adopt, propose
from preview import inspect, render
from workflow import handoff, replace, request, review


def fixture(kind='clean',size=(96,96)):
    w,h=size
    a=np.zeros((h,w,4),dtype=np.uint8)
    a[:]=[125,130,140,255]
    if kind=='stripe':
        a[::2,:,0]+=10; a[1::2,:,0]-=10
    if kind=='block':
        yy,xx=np.indices((h,w))
        a[:,:,:3]=np.where(((yy//8+xx//8)%2)[:,:,None],150,120)
    if kind=='dark': a[:]=[8,12,18,255]
    return Image.fromarray(a)


class PipelineTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.d=Path(self.temp.name)
    def tearDown(self): self.temp.cleanup()
    def bundle(self,name='bundle'):
        build(ROOT/'samples/robot/plan.json',self.d/name)
        return self.d/name
    def test_reconstruct_and_poses(self):
        b=self.bundle()
        r=inspect(b,self.d/'report',ROOT/'samples/robot/poses.json')
        self.assertEqual(r['metrics']['reconstruction'],'pass')
        self.assertEqual(r['metrics']['premultiplied_rgb_mae'],0)
        self.assertEqual(len(r['poses']),4)
        self.assertEqual(r['overall'],'manual_review_required')
        self.assertNotEqual((self.d/'report/pose-run.png').read_bytes(),(self.d/'report/reconstructed.png').read_bytes())
    def test_integrity_and_overwrite(self):
        b=self.bundle()
        with self.assertRaises(FileExistsError): self.bundle()
        (b/'parts/head.png').write_bytes(b'invalid')
        with self.assertRaises(ValueError): load_bundle(b)
    def test_mask_and_inferred_layer(self):
        size=(64,64)
        im=Image.new('RGBA',size)
        ImageDraw.Draw(im).rectangle((10,10,30,30),fill='red')
        im.save(self.d/'master.png')
        Image.new('L',size,255).save(self.d/'mask.png')
        layer=im.copy(); ImageDraw.Draw(layer).rectangle((31,10,35,30),fill='red'); layer.save(self.d/'layer.png')
        inf=Image.new('L',size); ImageDraw.Draw(inf).rectangle((31,10,35,30),fill=255); inf.save(self.d/'inf.png')
        p={'id':'body','pivot':[20,20],'draw_order':0,'mask':'mask.png'}
        write_json(self.d/'plan.json',{'master':'master.png','parts':[p]})
        b=self.d/'maskbundle'; build(self.d/'plan.json',b)
        self.assertEqual(load_bundle(b)['parts'][0]['bbox'],[10,10,21,21])
        p.pop('mask'); p.update(layer='layer.png',inferred_mask='inf.png',provenance={'provider':'manual','model':'none','version':'1','method':'estimated'})
        write_json(self.d/'plan.json',{'master':'master.png','parts':[p]})
        b=self.d/'layerbundle'; build(self.d/'plan.json',b)
        self.assertEqual(load_bundle(b)['parts'][0]['inferred_pixels'],105)
    def test_lock_and_replacement(self):
        b=self.bundle(); p=load_bundle(b)['parts'][0]
        review(b,p['id'],'accepted',p['sha256'],self.d/'review')
        with self.assertRaises(ValueError): replace(self.d/'review',b,p['id'],self.d/'repl')
        with self.assertRaises(ValueError): request(self.d/'review',p['id'],'local','test','1',self.d/'req')
        replace(b,b,p['id'],self.d/'repl')
        self.assertEqual(load_bundle(self.d/'repl')['parts'][1]['sha256'],load_bundle(b)['parts'][1]['sha256'])
    def test_handoff_and_request(self):
        b=self.bundle(); handoff(b,'spine',self.d/'handoff')
        self.assertEqual(read_json(self.d/'handoff/handoff.json')['status'],'editor_compatibility_unverified')
        request(b,'head','nano-banana','user-selected','unknown',self.d/'req')
        self.assertFalse(read_json(self.d/'req/request.json')['network_allowed'])
    def test_clean_dark_and_small(self):
        for kind in ('clean','dark'):
            r,_,_,_=analyze(fixture(kind))
            self.assertEqual(r['chroma_banding']['status'],'pass')
            self.assertEqual(r['compression_blocks']['status'],'pass')
        self.assertEqual(analyze(fixture(size=(12,12)))[0]['chroma_banding']['status'],'not_evaluable')
    def test_stripe_and_block(self):
        self.assertEqual(analyze(fixture('stripe'))[0]['chroma_banding']['status'],'suspect')
        self.assertEqual(analyze(fixture('block'))[0]['compression_blocks']['status'],'suspect')
    def test_protection_and_alpha(self):
        im=fixture('stripe'); a=np.array(im); a[:5,:,3]=80; a[-5:,:,3]=0; a[40:43,:,0:3]=10
        Image.fromarray(a).save(self.d/'src.png')
        protect=Image.new('L',im.size); ImageDraw.Draw(protect).ellipse((30,30,60,60),fill=255); protect.save(self.d/'protect.png')
        r=propose(self.d/'src.png',self.d/'protect.png',self.d/'candidate')
        b=np.array(Image.open(self.d/'candidate/candidate.png'))
        self.assertGreater(r['changed_pixels'],0)
        self.assertTrue(np.array_equal(a[:,:,3],b[:,:,3]))
        self.assertTrue(np.array_equal(a[np.array(protect)>0],b[np.array(protect)>0]))
        self.assertTrue(np.array_equal(a[a[:,:,3]<255],b[a[:,:,3]<255]))
        self.assertTrue(np.array_equal(a[40:43],b[40:43]))
        self.assertEqual(sha(self.d/'src.png'),r['source_sha256'])
    def test_clean_candidate_noop(self):
        fixture().save(self.d/'src.png'); Image.new('L',(96,96)).save(self.d/'protect.png')
        r=propose(self.d/'src.png',self.d/'protect.png',self.d/'candidate')
        self.assertEqual(r['status'],'no_change')
    def test_adopt_approval(self):
        # 透明枠を持つ独自の縞画像を素材化し、採用前後の検証を行う。
        im=Image.new('RGBA',(100,100)); im.paste(fixture('stripe'),(2,2)); im.save(self.d/'master.png')
        Image.new('L',im.size,255).save(self.d/'mask.png')
        write_json(self.d/'plan.json',{'master':'master.png','parts':[{'id':'body','mask':'mask.png','pivot':[50,50],'draw_order':0}]})
        b=self.d/'bundle'; build(self.d/'plan.json',b)
        Image.new('L',(96,96)).save(self.d/'protect.png')
        r=propose(b/'parts/body.png',self.d/'protect.png',self.d/'cand')
        with self.assertRaises(ValueError): adopt(b,'body',self.d/'cand','wrong',self.d/'bad')
        review(b,'body','accepted',sha(b/'parts/body.png'),self.d/'accepted')
        with self.assertRaises(ValueError): adopt(self.d/'accepted','body',self.d/'cand',r['candidate_sha256'],self.d/'bad-locked')
        adopt(b,'body',self.d/'cand',r['candidate_sha256'],self.d/'adopted')
        self.assertEqual(load_bundle(self.d/'adopted')['parts'][0]['review'],'pending')
        self.assertNotEqual(sha(b/'parts/body.png'),sha(self.d/'adopted/parts/body.png'))
        self.assertEqual(sha(b/'master.png'),sha(self.d/'adopted/master.png'))
    def test_completion_preserves_original(self):
        im=Image.new('RGBA',(32,32)); ImageDraw.Draw(im).rectangle((5,5,15,15),fill='red'); im.save(self.d/'layer.png')
        fill=Image.new('L',im.size); ImageDraw.Draw(fill).rectangle((16,5,20,15),fill=255); fill.save(self.d/'fill.png')
        r=complete(self.d/'layer.png',self.d/'fill.png',self.d/'filled',max_steps=3)
        self.assertEqual(r['filled_pixels'],33); self.assertEqual(r['unfilled_pixels'],22)
        a=np.array(im); b=np.array(Image.open(self.d/'filled/layer.png'))
        self.assertTrue(np.array_equal(a[a[:,:,3]>0],b[a[:,:,3]>0]))
    def test_cycle_and_path(self):
        b=self.bundle(); m=read_json(b/'manifest.json'); m['parts'][0]['parent']=m['parts'][0]['id']; write_json(b/'manifest.json',m)
        with self.assertRaises(ValueError): load_bundle(b)

if __name__=='__main__': unittest.main()
