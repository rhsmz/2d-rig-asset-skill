"""人工レイヤーで関節検査と帯状変形の境界条件を検証する。"""
import sys
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from build import build
from core import load_bundle, sha, write_json
from rig import joint_check, mesh_preview
from workflow import review


class RigTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        master = Image.new('RGBA', (80, 80))
        parts = []
        for pid, box, color, parent, pivot in [
            ('body', (20, 15, 42, 43), (40, 80, 180, 255), None, [30, 30]),
            ('tail', (39, 27, 48, 65), (180, 80, 40, 255), 'body', [40, 35]),
        ]:
            layer = Image.new('RGBA', master.size)
            layer.paste(color, box)
            layer.save(self.d / f'{pid}.png')
            master.alpha_composite(layer)
            parts.append({'id': pid, 'layer': f'{pid}.png', 'parent': parent, 'pivot': pivot,
                          'draw_order': len(parts), 'provenance': {'provider': 'local', 'model': 'fixture', 'version': '1', 'method': 'existing-layer'}})
        master.save(self.d / 'master.png')
        write_json(self.d / 'plan.json', {'master': 'master.png', 'parts': parts})
        self.bundle = self.d / 'bundle'
        build(self.d / 'plan.json', self.bundle)
        write_json(self.d / 'joint.json', {'joints': [{'child': 'tail', 'radius': 8, 'min_overlap_ratio': .3}]})
        write_json(self.d / 'poses.json', {'turn': {'angles': {'tail': 90}}, 'hidden': {'hidden': ['tail']}})

    def test_joint_metrics_and_suggestion(self):
        out = self.d / 'joint'
        r = joint_check(self.bundle, self.d / 'joint.json', out, self.d / 'poses.json')
        rest, turn, hidden = r['rows']
        self.assertEqual(rest['status'], 'suspect')
        self.assertNotEqual(rest['overlap_pixels'], turn['overlap_pixels'])
        self.assertEqual(hidden['status'], 'not_evaluable')
        self.assertEqual(r['overall'], 'manual_review_required')
        self.assertEqual(len(r['suggestions']), 1)
        wanted = np.asarray(Image.open(out / 'fill-tail.png')) > 0
        self.assertTrue(wanted.any())
        a = np.asarray(Image.open(self.d / 'body.png'))[:, :, 3]
        b = np.asarray(Image.open(self.d / 'tail.png'))[:, :, 3]
        self.assertTrue(np.all(a[wanted] == 255))
        self.assertTrue(np.all(b[wanted] == 0))
        self.assertEqual(r['suggestions'][0]['sha256'], sha(out / 'fill-tail.png'))
        self.assertEqual(load_bundle(self.bundle)['parts'][1]['review'], 'pending')

    def test_joint_locked_and_invalid(self):
        p = load_bundle(self.bundle)['parts'][1]
        locked = self.d / 'locked'
        review(self.bundle, 'tail', 'accepted', p['sha256'], locked)
        r = joint_check(locked, self.d / 'joint.json', self.d / 'joint-locked')
        self.assertEqual(r['suggestions'], [])
        write_json(self.d / 'invalid.json', {'bad': {'angles': {'missing': 20}}})
        with self.assertRaises(ValueError):
            joint_check(self.bundle, self.d / 'joint.json', self.d / 'bad', self.d / 'invalid.json')
        self.assertFalse((self.d / 'bad').exists())

    def test_mesh_identity_and_bend(self):
        spec = self.d / 'mesh.json'
        write_json(spec, {'axis': 'y', 'offsets': [0, 0, 0]})
        mesh_preview(self.bundle, 'tail', spec, self.d / 'identity')
        np.testing.assert_array_equal(np.asarray(Image.open(self.d / 'identity/before.png')), np.asarray(Image.open(self.d / 'identity/candidate.png')))
        write_json(spec, {'axis': 'y', 'offsets': [0, 6, 12]})
        r = mesh_preview(self.bundle, 'tail', spec, self.d / 'bend')
        self.assertEqual(len(r['triangles']), 4)
        self.assertEqual(r['vertices'][:2], r['deformed_vertices'][:2])
        self.assertNotEqual(sha(self.d / 'bend/before.png'), sha(self.d / 'bend/candidate.png'))
        self.assertEqual(r['source_part_sha256'], load_bundle(self.bundle)['parts'][1]['sha256'])
        a = np.asarray(Image.open(self.d / 'bend/candidate.png'))
        self.assertGreater(np.where(a[63, :, 3] > 0)[0].min(), 45)
        self.assertEqual(a.shape, (80, 80, 4))

    def test_mesh_horizontal_and_bounds(self):
        spec = self.d / 'mesh.json'
        write_json(spec, {'axis': 'x', 'offsets': [0, -8]})
        r = mesh_preview(self.bundle, 'body', spec, self.d / 'horizontal')
        self.assertEqual(r['uv'][1], [0, 1])
        for face in r['triangles']:
            xy = np.array([r['deformed_vertices'][i] for i in face])
            ab, ac = xy[1]-xy[0], xy[2]-xy[0]
            self.assertGreater(ab[0]*ac[1]-ab[1]*ac[0], 0)
        write_json(spec, {'axis': 'y', 'offsets': [0, 100]})
        with self.assertRaises(ValueError):
            mesh_preview(self.bundle, 'tail', spec, self.d / 'bad')
        self.assertFalse((self.d / 'bad').exists())
