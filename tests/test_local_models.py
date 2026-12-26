"""外部モデル・通信サービスを必要としない接続回帰テスト。"""
import io
import json
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from core import sha, write_json
from segment import segment
from comfy import comfy_run


class LocalModelTest(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.d = Path(t.name)
        a = np.full((64, 64, 4), 255, np.uint8)
        a[16:48, 16:48] = [40, 70, 160, 255]
        a[20,20,3] = 128
        a[21,21] = 0
        Image.fromarray(a).save(self.d/'image.png')
        write_json(self.d/'prompt.json', {'box':[10,10,54,54], 'points':[[32,32,1],[5,5,0]]})

    def test_segment_preserves_pixels_and_alpha(self):
        r = segment(self.d/'image.png', self.d/'prompt.json', self.d/'seg')
        a = np.array(Image.open(self.d/'image.png'))
        b = np.array(Image.open(self.d/'seg/foreground.png'))
        selected = b[:,:,3] > 0
        np.testing.assert_array_equal(a[selected], b[selected])
        self.assertGreater(r['selected_pixels'], 900)
        self.assertLess(r['selected_pixels'], 1100)
        self.assertEqual(r['point_mismatches'], 0)
        self.assertEqual(b[21,21,3], 0)

    def test_invalid_prompt(self):
        write_json(self.d/'prompt.json', {'box':[10,10,54,54], 'points':[[5,5,1]]})
        with self.assertRaises(ValueError): segment(self.d/'image.png', self.d/'prompt.json', self.d/'bad')

    def test_sam_adapter_mock(self):
        m = np.zeros((64,64), bool); m[16:48,16:48] = True
        with patch('segment.sam2', return_value=(m, {'score':.9})) as backend:
            r = segment(self.d/'image.png', self.d/'prompt.json', self.d/'sam', backend='sam2')
        backend.assert_called_once()
        self.assertEqual(r['selected_pixels'], 1023)
        self.assertEqual(r['status'], 'manual_review_required')

    def test_comfy_protocol_and_approval(self):
        buf = io.BytesIO(); Image.new('RGBA',(4,4),'red').save(buf,format='PNG')
        requests = []
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args): pass
            def do_POST(self):
                requests.append(self.path)
                self.rfile.read(int(self.headers['Content-Length']))
                self.reply(json.dumps({'prompt_id':'abc'}).encode())
            def do_GET(self):
                requests.append(self.path)
                if self.path.startswith('/history/'):
                    self.reply(json.dumps({'abc':{'status':{'completed':True},'outputs':{'9':{'images':[{'filename':'x.png','subfolder':'','type':'output'}]}}}}).encode())
                else: self.reply(buf.getvalue())
            def reply(self,data):
                self.send_response(200); self.end_headers(); self.wfile.write(data)
        server = HTTPServer(('127.0.0.1',0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True); thread.start()
        self.addCleanup(server.server_close); self.addCleanup(server.shutdown)
        p = self.d/'workflow.json'; write_json(p, {'9':{'class_type':'SaveImage','inputs':{}}})
        port = server.server_port
        with self.assertRaises(ValueError): comfy_run(p,'9',sha(p),self.d/'bad',port=port)
        with self.assertRaises(ValueError): comfy_run(p,'9','bad',self.d/'bad',port=port,isolated=True)
        self.assertEqual(requests,[])
        r = comfy_run(p,'9',sha(p),self.d/'comfy',port=port,isolated=True)
        self.assertEqual(r['result_sha256'],sha(self.d/'comfy/result.png'))
        self.assertEqual(len(requests),3)
