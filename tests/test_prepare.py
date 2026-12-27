"""人工画像で分割・マッティング・レイヤー取り込みを検証する。"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from core import load_bundle, sha, write_json
from prepare import batch_segment, import_layers, matte_candidate


class PrepareTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        a = np.full((64, 64, 4), 255, np.uint8)
        a[10:30, 10:30, :3] = [30, 70, 180]
        a[34:54, 34:54, :3] = [180, 40, 30]
        Image.fromarray(a).save(self.d / 'image.png')
        for pid, box in [('a', [7, 7, 33, 33]), ('b', [31, 31, 57, 57])]:
            write_json(self.d / f'{pid}.json', {'box': box})
        ref = np.zeros((64, 64), np.uint8); ref[10:30, 10:30] = 255
        Image.fromarray(ref).save(self.d / 'ref.png')
        write_json(self.d / 'batch.json', {'parts': [{'id': 'a', 'prompt': 'a.json', 'reference_mask': 'ref.png'},
                   {'id': 'b', 'prompt': 'b.json'}, {'id': 'bad', 'prompt': 'missing.json'}]})

    def test_batch_partial_failure_and_comparison(self):
        r = batch_segment(self.d / 'image.png', self.d / 'batch.json', self.d / 'batch')
        self.assertEqual(r['parts'][0]['comparison']['iou'], 1)
        self.assertEqual(r['parts'][2]['status'], 'failed')
        self.assertEqual(r['overlap_pixels'], 0)
        self.assertEqual(r['coverage_scope'], 'selected_parts_only')
        self.assertFalse(r['automatic_adoption'])
        r = batch_segment(self.d / 'image.png', self.d / 'batch.json', self.d / 'retry', part=['b'])
        self.assertEqual([p['id'] for p in r['parts']], ['b'])
        self.assertFalse((self.d / 'retry/a').exists())
        with self.assertRaises(FileExistsError):
            batch_segment(self.d / 'image.png', self.d / 'batch.json', self.d / 'batch')

    def test_matte_known_background(self):
        a = np.full((64, 64, 4), 255, np.uint8)
        a[16:48, 16:48, :3] = [40, 80, 160]
        a[16:48, 15, :3] = [148, 168, 208]
        Image.fromarray(a).save(self.d / 'soft.png')
        m = np.zeros((64, 64), np.uint8); m[16:48, 16:48] = 255
        Image.fromarray(m).save(self.d / 'mask.png')
        r = matte_candidate(self.d / 'soft.png', self.d / 'mask.png', '255,255,255', self.d / 'matte')
        b = np.asarray(Image.open(self.d / 'matte/candidate.png'))
        self.assertLess(r['band_recomposition_mae_after'], r['band_recomposition_mae_before'])
        self.assertTrue(125 <= b[30, 15, 3] <= 130)
        np.testing.assert_array_equal(b[20:40, 20:40], a[20:40, 20:40])
        self.assertEqual(b[0, 0, 3], 0)
        self.assertEqual(r['source_sha256'], sha(self.d / 'soft.png'))
        a[30, 30, 3] = 128; Image.fromarray(a).save(self.d / 'partial.png')
        with self.assertRaises(ValueError):
            matte_candidate(self.d / 'partial.png', self.d / 'mask.png', '255,255,255', self.d / 'reject')

    def test_layer_import_inference_and_hash(self):
        a = np.zeros((64, 64, 4), np.uint8); a[16:32, 16:32] = [30, 70, 180, 255]
        Image.fromarray(a).save(self.d / 'master.png')
        Image.fromarray(a).save(self.d / 'layer.png')
        spec = {'master_sha256': sha(self.d / 'master.png'), 'parts': [{'id': 'body', 'file': 'layer.png',
                'draw_order': 0, 'pivot': [24, 24], 'provenance': {'provider': 'see-through', 'model': 'fixture', 'version': '1', 'method': 'generated'}}]}
        write_json(self.d / 'map.json', spec)
        r = import_layers(self.d / 'master.png', self.d / 'map.json', self.d / 'imported')
        self.assertEqual(r['reconstruction']['reconstruction'], 'pass')
        p = load_bundle(self.d / 'imported/bundle')['parts'][0]
        self.assertEqual(p['inferred_pixels'], 256)
        self.assertEqual(p['review'], 'pending')
        self.assertFalse(r['model_execution_verified'])
        spec['master_sha256'] = 'bad'; write_json(self.d / 'map.json', spec)
        with self.assertRaises(ValueError):
            import_layers(self.d / 'master.png', self.d / 'map.json', self.d / 'reject')
