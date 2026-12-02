"""Version checks and verified transfers for the two independent release channels."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

from packaging.version import InvalidVersion, Version

from foxo import __version__
from foxo.glossary_resources import ResourceError, mirror_latest, open_download


@dataclass(frozen=True)
class Release:
    kind: str
    version: str
    note: str
    source: object
    digest: str
    mode: str = 'full'
    base: str = ''


def version(value):
    try:
        return Version(value)
    except (TypeError, InvalidVersion):
        raise ResourceError('发行版本号无效。') from None


def local_version(app, kind):
    if kind == 'client':
        return __version__
    from foxo.glossary_resources import missing_files
    if missing_files(app / 'data'):
        return '0'
    marker = app / 'data' / '.foxo-updates' / 'version'
    if marker.is_file():
        return marker.read_text(encoding='utf-8').strip()
    return 'v1'


def from_catalog(location, kind):
    if isinstance(location, Path):
        with location.open('rb') as stream:
            payload = stream.read(65537)
    else:
        with open_download(location) as response:
            payload = response.raw.read(65537, decode_content=True)
    if len(payload) > 65536:
        raise ResourceError('发行清单过大。')
    item = json.loads(payload)[kind]
    filename = item['file']
    if not isinstance(filename, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,159}', filename):
        raise ResourceError('清单中的文件名无效。')
    source = location.parent / filename if isinstance(location, Path) else urljoin(location, filename)
    return Release(kind, item['version'], item.get('note', ''), source, item['sha256'])


def check(app, kind, settings, cdk='', catalog=None, full=False):
    current = local_version(app, kind)
    mirror = settings.get(kind + '_mirror') or {}
    fallback = catalog or settings.get('update_catalog_url')
    if catalog or not mirror.get('rid'):
        if not fallback:
            raise ResourceError('尚未配置更新源。可选择发行者提供的本地更新清单。')
        release = from_catalog(fallback, kind)
    else:
        base = current if kind == 'glossary' and current != '0' and not full else ''
        info = mirror_latest(mirror, cdk, base)
        target = info['version_name']
        if version(target) <= version(current):
            return None
        if info.get('url'):
            mode = info.get('update_type', 'full')
            if mode not in ('incremental', 'full') or (mode == 'incremental' and not base):
                raise ResourceError('返回的更新类型不适用于当前安装。')
            release = Release(kind, target, info.get('release_note', ''), info['url'],
                              info.get('sha256', ''), mode, current)
        elif fallback:
            release = from_catalog(fallback, kind)
            if version(release.version) != version(target):
                raise ResourceError('直连源尚未提供镜像列出的版本。')
        else:
            return Release(kind, target, info.get('release_note', ''), None, '')
    if version(release.version) <= version(current):
        return None
    if not isinstance(release.digest, str) or not re.fullmatch('[0-9a-fA-F]{64}', release.digest):
        raise ResourceError('更新源缺少有效的 SHA-256。')
    return release


def download(release, destination, progress):
    limit = (384 if release.kind == 'client' else 32) * 1024**2
    digest = hashlib.sha256()
    size = 0

    def copy(chunks):
        nonlocal size
        with destination.open('xb') as out:
            for block in chunks:
                size += len(block)
                if size > limit:
                    raise ResourceError('更新包超过大小上限。')
                out.write(block)
                digest.update(block)
                progress(size)
    if isinstance(release.source, Path):
        with release.source.open('rb') as stream:
            copy(iter(lambda: stream.read(256 * 1024), b''))
    else:
        with open_download(release.source) as response:
            copy(response.iter_content(256 * 1024))
    if not size or digest.hexdigest() != release.digest.lower():
        raise ResourceError('更新包校验失败，请重新检查版本。')


def file_hash(path):
    with path.open('rb') as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
        return digest.hexdigest()


def start_client_update(app, staged, digest):
    if not getattr(sys, 'frozen', False) or Path(sys.executable).resolve() != (app / 'Foxo.exe').resolve():
        raise ResourceError('请在便携版 Foxo.exe 中安装客户端更新。')
    with staged.open('rb') as f:
        if f.read(2) != b'MZ':
            raise ResourceError('客户端更新必须是独立的 Windows Foxo.exe。')
    helper = staged.parent / 'FoxoUpdater.exe'
    shutil.copyfile(sys.executable, helper)
    subprocess.Popen([str(helper), '--apply-client-update', str(os.getpid()), digest],
                     env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'}, cwd=app)


def run_helper(parent_pid, digest):
    import ctypes
    from ctypes import wintypes
    helper = Path(sys.executable).resolve()
    if not getattr(sys, 'frozen', False) or helper.name != 'FoxoUpdater.exe' or helper.parent.name != '.foxo-client-update':
        raise ResourceError('更新助手位置无效。')
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    handle = k.OpenProcess(0x00100000, False, int(parent_pid))
    if handle:
        try:
            if k.WaitForSingleObject(wintypes.HANDLE(handle), 90000) != 0:
                raise ResourceError('请先关闭 Foxo 再重试。')
        finally:
            k.CloseHandle(wintypes.HANDLE(handle))
    app = helper.parent.parent
    from foxo.glossary_update import update_lock
    with update_lock(helper.parent):
        target = replace_client(app, helper.parent / 'next.exe', digest)
    subprocess.Popen([str(target)], cwd=app, env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'})


def replace_client(app, staged, digest, attempts=120):
    """Replace exactly one client after its Windows image lock is released."""
    import ctypes
    target = app / 'Foxo.exe'
    if not (target.is_file() and staged.parent.resolve() == (app / '.foxo-client-update').resolve()
            and staged.name == 'next.exe' and file_hash(staged) == digest):
        raise ResourceError('待安装客户端校验失败。')
    backup = staged.parent / 'previous.exe'
    # ReplaceFileW makes replacement and backup one filesystem operation.
    replace = ctypes.WinDLL('kernel32', use_last_error=True).ReplaceFileW
    replace.argtypes = [ctypes.c_wchar_p] * 3 + [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
    for _ in range(attempts):
        if replace(str(target), str(staged), str(backup), 0, None, None):
            return target
        error = ctypes.get_last_error()
        if error not in (5, 32, 33, 1175, 1176):
            raise ctypes.WinError(error)
        time.sleep(0.5)
    raise ResourceError('Foxo.exe 仍被占用，原版本已保留。')
