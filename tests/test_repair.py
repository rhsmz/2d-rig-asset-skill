"""ローカル生成結果交換の人工fixture。実モデルの推論検証ではない。"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import build
from core import load_bundle, sha, write_json
from repair import full_part, repair_adopt, repair_export, repair_import
from workflow import review


class RepairTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        source = np.zeros((32, 32, 4), dtype=np.uint8)
        source[8:16, 8:16] = [40, 80, 180, 255]
        source[8, 8] = [40, 80, 180, 128]
        Image.fromarray(source).save(self.root / 'master.png')
        Image.new('L', (32, 32), 255).save(self.root / 'mask.png')
        write_json(self.root / 'plan.json', {'master': 'master.png', 'parts': [
            {'id': 'body', 'mask': 'mask.png', 'draw_order': 0, 'pivot': [12, 12]}]})
        self.bundle = self.root / 'bundle'
        build(self.root / 'plan.json', self.bundle)
        self.manifest = load_bundle(self.bundle)
        self.part = self.manifest['parts'][0]
        wanted = np.zeros((32, 32), dtype=np.uint8)
        wanted[8:16, 16:20] = 255
        Image.fromarray(wanted).save(self.root / 'fill.png')
        self.job = self.root / 'job'
        repair_export(self.bundle, 'body', self.root / 'fill.png', 'local-fixture', 'synthetic', '1', self.job)
        # モデルが元画素を改変したり、許可領域外を描画したケースを模擬する。
        generated = np.full((32, 32, 4), [220, 20, 30, 255], dtype=np.uint8)
        generated[8, 16] = 0
        Image.fromarray(generated).save(self.root / 'result.png')

    def test_preserves_visible_and_limits_fill(self):
        out = self.root / 'candidate'
        report = repair_import(self.bundle, self.job, self.root / 'result.png', out)
        self.assertEqual(report['added_pixels'], 31)
        self.assertEqual(report['unfilled_pixels'], 1)
        self.assertEqual(report['discarded_visible_changes'], 64)
        self.assertGreater(report['discarded_outside_additions'], 0)
        self.assertEqual(report['approval'], 'required')
        rev = out / 'revision'
        m = load_bundle(rev)
        p = m['parts'][0]
        self.assertEqual(p['inferred_pixels'], 31)
        self.assertEqual(p['review'], 'pending')
        self.assertEqual(p['pivot'], self.part['pivot'])
        self.assertEqual(p['draw_order'], self.part['draw_order'])
        old = np.asarray(full_part(self.bundle, self.manifest, self.part))
        new = np.asarray(full_part(rev, m, p))
        np.testing.assert_array_equal(old[old[:, :, 3] > 0], new[old[:, :, 3] > 0])
        self.assertEqual(int((new[:, :, 3] > 0).sum()), 95)
        self.assertEqual(sha(self.bundle / 'parts/body.png'), self.part['sha256'])
        self.assertEqual(sha(rev / 'master.png'), self.manifest['master_sha256'])
        self.assertTrue((out / 'qa/difference.png').is_file())

    def test_locked_or_stale(self):
        accepted = self.root / 'accepted'
        review(self.bundle, 'body', 'accepted', self.part['sha256'], accepted)
        with self.assertRaises(ValueError):
            repair_export(accepted, 'body', self.root / 'fill.png', 'local', 'm', '1', self.root / 'bad')
        with self.assertRaises(ValueError):
            repair_import(accepted, self.job, self.root / 'result.png', self.root / 'bad2')

    def test_invalid_masks_and_result(self):
        Image.new('L', (32, 32), 255).save(self.root / 'bad-mask.png')
        with self.assertRaises(ValueError):
            repair_export(self.bundle, 'body', self.root / 'bad-mask.png', 'local', 'm', '1', self.root / 'bad')
        Image.new('RGB', (32, 32)).save(self.root / 'rgb.png')
        with self.assertRaises(ValueError):
            repair_import(self.bundle, self.job, self.root / 'rgb.png', self.root / 'bad2')
        Image.new('RGBA', (32, 32)).save(self.root / 'empty.png')
        with self.assertRaises(ValueError):
            repair_import(self.bundle, self.job, self.root / 'empty.png', self.root / 'bad3')

    def test_tampered_job_input(self):
        Image.new('L', (32, 32)).save(self.job / 'fill-mask.png')
        with self.assertRaises(ValueError):
            repair_import(self.bundle, self.job, self.root / 'result.png', self.root / 'bad')

    def test_adoption_requires_exact_candidate_sha(self):
        candidate = self.root / 'candidate'
        r = repair_import(self.bundle, self.job, self.root / 'result.png', candidate)
        with self.assertRaises(ValueError):
            repair_adopt(self.bundle, candidate, 'wrong', self.root / 'bad')
        adopted = self.root / 'adopted'
        repair_adopt(self.bundle, candidate, r['candidate_manifest_sha256'], adopted)
        m = load_bundle(adopted)
        self.assertEqual(m['parts'][0]['review'], 'pending')
        self.assertEqual(m['parts'][0]['sha256'], load_bundle(candidate / 'revision')['parts'][0]['sha256'])
        self.assertEqual(m['parts'][0]['derivations'][-1]['method'], 'repair-adopt')
        self.assertEqual(sha(self.bundle / 'parts/body.png'), self.part['sha256'])
