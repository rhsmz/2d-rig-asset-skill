"""承認済みAPIワークフローをローカルComfyUIで実行する。"""
import hashlib
import io
import json
import time
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

from PIL import Image
from core import fresh, write_json, sha


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(req.full_url, code, 'redirect refused', headers, fp)


def comfy_run(workflow, output_node, approved_sha, output, port=8188, timeout=600, isolated=False):
    # localhost であってもサーバー側ノードの通信は制御できない。隔離確認を必須とする。
    if not isolated or not 1 <= port <= 65535 or not 1 <= timeout <= 3600:
        raise ValueError('confirm network-isolated, reviewed local server and valid port/timeout')
    from pathlib import Path
    raw = Path(workflow).read_bytes()
    if hashlib.sha256(raw).hexdigest() != approved_sha:
        raise ValueError('workflow approval hash mismatch')
    graph = json.loads(raw)
    if not isinstance(graph, dict) or output_node not in graph or any(not isinstance(n, dict) or not isinstance(n.get('class_type'), str) or not isinstance(n.get('inputs'), dict) for n in graph.values()):
        raise ValueError('ComfyUI API-format graph and output node required')
    out = fresh(output)
    opener = build_opener(ProxyHandler({}), NoRedirect())
    base = f'http://127.0.0.1:{port}'
    end = time.monotonic() + timeout

    def call(path, data=None, limit=8_000_000):
        remaining = end-time.monotonic()
        if remaining <= 0:
            raise TimeoutError('local inference deadline exceeded; inspect server queue manually')
        req = Request(base+path, data=data, headers={'Content-Type': 'application/json'})
        with opener.open(req, timeout=min(remaining, 30)) as response:
            body = response.read(limit+1)
        if len(body) > limit:
            raise ValueError('server response exceeds limit')
        return body

    def api(path, data=None):
        return json.loads(call(path, json.dumps(data).encode() if data is not None else None))

    queued = api('/prompt', {'prompt': graph})
    pid = queued['prompt_id']
    if not isinstance(pid, str) or not pid or not all(c.isalnum() or c in '-_' for c in pid):
        raise ValueError('invalid prompt ID')
    write_json(out/'job.json', {'prompt_id': pid, 'workflow_sha256': approved_sha, 'port': port, 'output_node': output_node})
    while True:
        history = api('/history/'+pid).get(pid)
        if history:
            status = history.get('status', {})
            if status.get('status_str') == 'error':
                raise RuntimeError('ComfyUI execution failed; inspect local server')
            if status.get('completed') is True:
                break
        time.sleep(min(0.5, max(0, end-time.monotonic())))
    images = history['outputs'][output_node]['images']
    if len(images) != 1 or images[0].get('type') != 'output':
        raise ValueError('expected exactly one saved output image')
    item = images[0]
    data = call('/view?'+urlencode({k: item[k] for k in ('filename','subfolder','type')}), limit=128_000_000)
    with Image.open(io.BytesIO(data)) as im:
        if im.format != 'PNG' or im.mode != 'RGBA' or im.width*im.height > 32_000_000 or im.info.get('icc_profile') or im.getexif().get(274,1) != 1:
            raise ValueError('expected untagged RGBA PNG <=32MP')
        im.load()
    (out/'result.png').write_bytes(data)
    report = {'prompt_id': pid, 'workflow_sha256': approved_sha, 'result_sha256': sha(out/'result.png'),
              'status': 'candidate_only', 'server_isolation': 'user_attested_not_verified', 'model_execution_verified': False}
    write_json(out/'report.json', report)
    return report
