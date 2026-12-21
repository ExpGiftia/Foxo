"""Install verified OCR text dictionaries beside the application."""

import hashlib
import io
import json
import os
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit
from zipfile import ZipFile

import requests


PACK_NAME = 'Foxo-ja-zh-CN-v2.zip'
PACK_BYTES = 24463
PACK_SHA256 = 'b85b529fac7eb2d886be1cc8a0dc76d40e2e129f1faea4e7cf10cf2be744480a'
DICTIONARIES = {
    'game_dict.json': (1488, '970aa27f2d4318d360b0494960186bb3e9405284e1d366185e6959ace689c184'),
    'packs/azur_promilia.json': (73350, 'dfd9cda97c57e307893dde69a58e9f6489556ee3ff0e31cb7b01a56622d06dac'),
    'local_glossaries/azur_promilia.json': (2, '44136fa355b3678a1146ad16f7e8649e94fb4fc21fe77e8310c060f61caaff8a'),
}


class ResourceError(ValueError):
    """Message safe to display without exposing credentials or signed URLs."""


def response_chunks(response, deadline, limit):
    size = 0
    while time.monotonic() < deadline:
        # A short socket read lets slow trickles reach the overall deadline check.
        block = response.raw.read1(min(256 * 1024, limit - size + 1), decode_content=True)
        if time.monotonic() >= deadline:
            break
        if not block:
            return
        size += len(block)
        if size > limit:
            raise ResourceError('更新数据超过大小上限。')
        yield block
    raise ResourceError('下载超时，请稍后重试。')


def mirror_latest(settings, cdk, current_version=''):
    rid = settings.get('rid')
    if not isinstance(rid, str) or not rid.strip() or rid in ('.', '..') or '/' in rid:
        raise ResourceError('请先配置 Mirror 酱官方提供的词库 RID。')
    params = {key: settings[key] for key in ('os', 'arch', 'channel') if settings.get(key)}
    if cdk:
        params['cdk'] = cdk
    if current_version:
        params['current_version'] = current_version
    api = 'https://mirrorchyan.com/api/resources/' + quote(rid, safe='') + '/latest'
    deadline = time.monotonic() + 30
    with requests.get(api, params=params, timeout=(5, 12), stream=True, allow_redirects=False) as response:
        body = json.loads(b''.join(response_chunks(response, deadline, 256 * 1024)))
        code = body.get('code') if isinstance(body, dict) else None
        if response.status_code != 200 or code != 0:
            errors = {
                7001: 'CDK 已过期。', 7002: 'CDK 无效。', 7003: '今日下载次数已用完。',
                7004: 'CDK 类型与词库不匹配。', 7005: 'CDK 已停用。',
                8001: '当前平台或通道暂无词库。', 8009: '测试 CDK 无法下载文件。',
            }
            raise ResourceError(errors.get(code, '镜像请求失败，请核对资源配置或稍后重试。'))
    data = body.get('data')
    if not isinstance(data, dict) or not data.get('version_name'):
        raise ResourceError('镜像未返回有效的资源版本。')
    return data


def missing_files(data_dir):
    return [name for name in DICTIONARIES if not (data_dir / name).is_file()]


def nearby_pack(app_dir):
    for directory in (app_dir, app_dir.parent):
        candidate = directory / PACK_NAME
        if candidate.is_file():
            return candidate
    return None


@contextmanager
def open_download(url, timeout=(5, 15)):
    """Follow bounded redirects without forwarding the metadata query or credentials."""
    for _ in range(6):
        u = urlsplit(url)
        local = u.scheme == 'http' and u.hostname in ('localhost', '127.0.0.1', '::1')
        if not u.hostname or u.username is not None or not (u.scheme == 'https' or local):
            raise ResourceError('更新源需要 HTTPS。')
        with requests.get(url, stream=True, timeout=timeout, allow_redirects=False) as response:
            if response.is_redirect:
                url = urljoin(url, response.headers['Location'])
                continue
            response.raise_for_status()
            yield response
            return
    raise ResourceError('重定向次数过多。')


def _download(url, progress, limit):
    data = bytearray()
    deadline = time.monotonic() + 300
    with open_download(url) as response:
        for chunk in response_chunks(response, deadline, limit):
            data.extend(chunk)
            if len(data) > limit:
                raise ResourceError('下载包超过大小上限。')
            progress(len(data))
    return data


def install(data_dir, source, progress=lambda size: None, *, mirror_digest=None):
    """Accept a local Path or a download URL. Keep existing user dictionaries."""
    missing = missing_files(data_dir)
    if not missing:
        return
    if isinstance(source, Path):
        with source.open('rb') as stream:
            payload = stream.read(PACK_BYTES + 1)
    else:
        payload = _download(source, progress, 16 * 1024 * 1024 if mirror_digest else PACK_BYTES)
    if hashlib.sha256(payload).hexdigest() != (mirror_digest or PACK_SHA256):
        raise ResourceError('资源包校验失败，请重新获取文件。')
    data_dir.mkdir(parents=True, exist_ok=True)
    root = data_dir.resolve()
    if any(not (data_dir / name).resolve().is_relative_to(root) for name in missing):
        raise ResourceError('词库目标路径超出了 data 目录。')
    with tempfile.TemporaryDirectory(prefix='.glossary-', dir=data_dir) as staging:
        with ZipFile(io.BytesIO(payload)) as archive:
            for name, (size, digest) in DICTIONARIES.items():
                if archive.namelist().count(name) != 1 or archive.getinfo(name).file_size != size:
                    raise ResourceError('资源版本与此客户端不匹配。')
                content = archive.read(name)
                if hashlib.sha256(content).hexdigest() != digest:
                    raise ResourceError('词库内容与此客户端不匹配。')
                if name not in missing:
                    continue
                path = Path(staging, name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(content)
        progress(len(payload))
        for name in missing:
            dest = data_dir / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            # Publish a complete file without replacing concurrent installs or edits.
            try:
                if os.name == 'nt':
                    os.rename(Path(staging, name), dest)
                else:
                    os.link(Path(staging, name), dest)
            except FileExistsError:
                if not dest.is_file():
                    raise
