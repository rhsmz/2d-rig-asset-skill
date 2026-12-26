"""共通の座標・ファイル・マニフェスト処理。外部通信なし。"""
import hashlib
import json
import re
import shutil
from pathlib import Path

import numpy as np
from PIL import Image

VERSION = '0.2.1-dev'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_json(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + '\n', encoding='utf-8')


def fresh(path):
    # 既存素材・レポートへの上書きを防止する。
    path = Path(path)
    path.mkdir(parents=True, exist_ok=False)
    return path


def local(root, value):
    # 入力は明示した作業ディレクトリ内の相対パスに限定する。
    root = Path(root).resolve()
    value = Path(value)
    if value.is_absolute():
        raise ValueError('absolute path is not allowed')
    path = (root / value).resolve()
    if not path.is_relative_to(root):
        raise ValueError('path escapes project')
    return path


def rgba(path):
    with Image.open(path) as im:
        if im.width * im.height > 32_000_000:
            raise ValueError('image exceeds 32 MP limit')
        # 色空間・回転の暗黙変換を避ける。事前に sRGB へ正規化すること。
        if im.getexif().get(274, 1) != 1 or im.info.get('icc_profile'):
            raise ValueError('normalize EXIF orientation / ICC to untagged sRGB first')
        return im.convert('RGBA')


def mask(path, size):
    with Image.open(path) as im:
        if im.mode != 'L' or im.size != size:
            raise ValueError('mask must be full-canvas L image')
        return np.asarray(im).copy()


def check_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,63}', value):
        raise ValueError(f'invalid id: {value}')
    return value


def validate_manifest(data):
    if data['schema_version'] != 1:
        raise ValueError('unsupported schema')
    w, h = data['canvas']['size']
    if any(type(v) is not int or v <= 0 for v in (w, h)) or w*h > 32_000_000:
        raise ValueError('invalid canvas')
    parts = data['parts']
    ids = {check_id(p['id']) for p in parts}
    if not parts or len(ids) != len(parts) or len({p['draw_order'] for p in parts}) != len(parts):
        raise ValueError('empty parts or duplicate IDs / drawing order')
    by_id = {p['id']: p for p in parts}
    for p in parts:
        x, y, pw, ph = p['bbox']
        if any(type(v) is not int for v in p['bbox']) or min(x, y) < 0 or min(pw, ph) <= 0 or x+pw > w or y+ph > h:
            raise ValueError('invalid bbox')
        px, py = p['pivot']
        if not np.isfinite([px, py]).all() or not (0 <= px <= w and 0 <= py <= h):
            raise ValueError('invalid pivot')
        if p['side'] not in ('left', 'right', 'center', 'unknown') or type(p['draw_order']) is not int:
            raise ValueError('invalid side / order')
        if p['review'] not in ('pending', 'accepted', 'rejected'):
            raise ValueError('invalid review')
        if p['file'] != f"parts/{p['id']}.png":
            raise ValueError('invalid part path')
        seen = {p['id']}
        parent = p['parent']
        while parent is not None:
            if parent not in ids or parent in seen:
                raise ValueError('missing parent or cycle')
            seen.add(parent)
            parent = by_id[parent]['parent']
    return data


def load_bundle(root):
    root = Path(root)
    m = validate_manifest(read_json(root / 'manifest.json'))
    master = local(root, 'master.png')
    if sha(master) != m['master_sha256'] or list(rgba(master).size) != m['canvas']['size']:
        raise ValueError('master integrity mismatch')
    for p in m['parts']:
        path = local(root, p['file'])
        if sha(path) != p['sha256'] or rgba(path).size != tuple(p['bbox'][2:]):
            raise ValueError('part integrity mismatch: ' + p['id'])
        if p.get('inferred_mask'):
            if p['inferred_mask'] != f"inferred/{p['id']}.png":
                raise ValueError('invalid inferred mask path')
            ip = local(root, p['inferred_mask'])
            if sha(ip) != p['inferred_mask_sha256']:
                raise ValueError('inferred mask integrity mismatch')
            mask(ip, tuple(p['bbox'][2:]))
    return m


def clone_bundle(root, output, m):
    output = fresh(output)
    (output / 'parts').mkdir()
    shutil.copyfile(local(root, 'master.png'), output / 'master.png')
    for p in m['parts']:
        for name in ('file', 'inferred_mask'):
            if p.get(name):
                dest = output / p[name]
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(local(root, p[name]), dest)
    return output
