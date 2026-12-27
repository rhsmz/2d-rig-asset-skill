"""三面図の出典管理と仮想骨変形を人工素材で検証する。"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from advanced import reference_index, skin_preview
from build import build
from core import load_bundle, sha, write_json


class AdvancedTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        a = Image.new('RGBA', (120, 120))
        a.paste((40, 90, 180, 255), (50, 20, 64, 95))
        a.paste((200, 20, 40, 128), (50, 20, 51, 95))
        a.save(self.d/'master.png')
        Image.new('L', a.size, 255).save(self.d/'mask.png')
        write_json(self.d/'plan.json', {'master': 'master.png', 'parts': [{'id': 'tail', 'mask': 'mask.png', 'pivot': [57, 20], 'draw_order': 0}]})
        self.bundle = self.d/'bundle'
        build(self.d/'plan.json', self.bundle)
        self.m = load_bundle(self.bundle)
        self.spec = {'axis': 'y', 'bones': [{'id': 'base', 'pivot': [57, 20]}, {'id': 'mid', 'pivot': [57, 50]}, {'id': 'tip', 'pivot': [57, 80]}]}

    def test_reference_index(self):
        sheet = Image.new('RGBA', (240, 120), 'white'); sheet.save(self.d/'sheet.png')
        v = {'view': 'front', 'image': 'sheet.png', 'sha256': sha(self.d/'sheet.png'), 'crop': [0, 0, 120, 120], 'parts': {'tail': {'visibility': 'visible', 'point': [57, 20]}}}
        back = dict(v, view='back', crop=[120, 0, 240, 120], parts={'tail': {'visibility': 'occluded'}})
        plan = {'master_sha256': self.m['master_sha256'], 'views': [v, back]}
        write_json(self.d/'views.json', plan)
        r = reference_index(self.bundle, self.d/'views.json', self.d/'refs')
        self.assertEqual(r['missing_views'], ['side'])
        self.assertEqual(r['part_coverage']['tail']['back'], 'occluded')
        self.assertEqual(r['views'][0]['parts']['tail']['crop_point'], [57, 20])
        self.assertEqual(r['registration'], 'not_performed')
        v['sha256'] = 'bad'; write_json(self.d/'views.json', plan)
        with self.assertRaises(ValueError): reference_index(self.bundle, self.d/'views.json', self.d/'bad')
        self.assertFalse((self.d/'bad').exists())

    def test_skin_identity_and_weights(self):
        write_json(self.d/'skin.json', self.spec)
        r = skin_preview(self.bundle, 'tail', self.d/'skin.json', self.d/'identity')
        self.assertEqual(sha(self.d/'identity/before.png'), sha(self.d/'identity/candidate.png'))
        weights = np.array(r['weights'])
        np.testing.assert_allclose(weights.sum(axis=1), 1)
        self.assertTrue(np.all(weights >= 0))
        self.assertTrue(np.all((weights > 0).sum(axis=1) <= 2))
        self.assertEqual(r['bones'][2]['parent'], 'mid')

    def test_skin_deforms_without_source_changes(self):
        self.spec['bones'][1]['angle'] = 12
        self.spec['bones'][2]['angle'] = 8
        write_json(self.d/'skin.json', self.spec)
        r = skin_preview(self.bundle, 'tail', self.d/'skin.json', self.d/'bend')
        a, b = [np.array(Image.open(self.d/'bend'/name)) for name in ('before.png', 'candidate.png')]
        self.assertFalse(np.array_equal(a, b))
        np.testing.assert_array_equal(a[:20], b[:20])
        self.assertGreater(np.count_nonzero(b[..., 3]), 500)
        self.assertEqual(r['source_part_sha256'], sha(self.bundle/'parts/tail.png'))
        self.assertEqual(r['status'], 'preview_only')

    def test_invalid_bones_and_clipping(self):
        self.spec['bones'][1]['pivot'] = [57, 20]
        write_json(self.d/'skin.json', self.spec)
        with self.assertRaises(ValueError): skin_preview(self.bundle, 'tail', self.d/'skin.json', self.d/'bad')
        self.spec['bones'][1]['pivot'] = [57, 50]
        self.spec['bones'][0]['angle'] = 90
        write_json(self.d/'skin.json', self.spec)
        with self.assertRaises(ValueError): skin_preview(self.bundle, 'tail', self.d/'skin.json', self.d/'bad2')
        self.assertFalse((self.d/'bad2').exists())
