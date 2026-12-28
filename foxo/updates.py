"""Version checks and verified transfers for the two independent release channels."""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
import tempfile
from zipfile import ZipFile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urljoin

from packaging.version import InvalidVersion, Version

from foxo import __version__
from foxo.glossary_resources import ResourceError, mirror_latest, open_download, response_chunks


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
        deadline = time.monotonic() + 30
        with open_download(location) as response:
            payload = b''.join(response_chunks(response, deadline, 65536))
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
    if kind == 'client' and settings.get('client_update_source') == 'github':
        mirror = {}
    elif kind == 'client' and settings.get('client_update_source') == 'mirror' and not mirror.get('rid'):
        mirror = {'rid': 'Foxo', 'os': 'win', 'arch': 'x64', 'channel': 'stable'}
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
        if kind == 'client' and not cdk:
            return Release(kind, target, info.get('release_note', ''), None, '')
        if info.get('url'):
            mode = info.get('update_type', 'full')
            if mode not in ('incremental', 'full') or (mode == 'incremental' and not base):
                raise ResourceError('返回的更新类型不适用于当前安装。')
            release = Release(kind, target, info.get('release_note', ''), info['url'],
                              info.get('sha256', ''), mode, current)
        elif fallback and kind != 'client':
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
        deadline = time.monotonic() + 600
        with open_download(release.source) as response:
            copy(response_chunks(response, deadline, limit))
    if not size or digest.hexdigest() != release.digest.lower():
        raise ResourceError('更新包校验失败，请重新检查版本。')


def stage_client(payload, destination):
    """Copy only the executable from a verified portable package or direct download."""
    with payload.open('rb') as stream:
        magic = stream.read(2)
    if magic == b'MZ':
        digest = file_hash(payload)
        os.replace(payload, destination)
        return digest
    with ZipFile(payload) as archive:
        clients = [item for item in archive.infolist() if re.fullmatch(
            r'(?:Foxo-[A-Za-z0-9._-]+/)?Foxo\.exe', item.filename, re.IGNORECASE)]
        if len(clients) != 1 or not 2 < clients[0].file_size <= 384 * 1024**2:
            raise ResourceError('便携包缺少唯一有效的 Foxo.exe。')
        with archive.open(clients[0]) as stream, tempfile.NamedTemporaryFile(
                dir=destination.parent, delete=False) as out:
            temp = Path(out.name)
            try:
                if stream.read(2) != b'MZ':
                    raise ResourceError('便携包中的 Foxo.exe 无效。')
                out.write(b'MZ')
                shutil.copyfileobj(stream, out)
                out.close()
                digest = file_hash(temp)
                os.replace(temp, destination)
            finally:
                out.close()
                temp.unlink(missing_ok=True)
    return digest


def file_hash(path):
    with path.open('rb') as stream:
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
        return digest.hexdigest()


def prepare_client_helper(app, helper):
    if not getattr(sys, 'frozen', False) or Path(sys.executable).resolve() != (app / 'Foxo.exe').resolve():
        raise ResourceError('请在便携版 Foxo.exe 中安装客户端更新。')
    # Windows denies writes to a running image. Reserve the helper before publishing next.exe.
    shutil.copyfile(sys.executable, helper)


def _require_signed(path, *, expected=None, newer=False):
    from foxo.integrity import IntegrityError, verify_client
    try:
        verify_client(path, expected=expected, newer=newer)
    except IntegrityError as exc:
        raise ResourceError('客户端签名或版本校验失败，已停止更新。') from exc


def start_client_update(app, staged, digest, expected_version):
    with staged.open('rb') as f:
        if f.read(2) != b'MZ':
            raise ResourceError('客户端更新必须是独立的 Windows Foxo.exe。')
    helper = staged.parent / 'FoxoUpdater.exe'
    _require_signed(helper)
    if file_hash(helper) != file_hash(Path(sys.executable)):
        raise ResourceError('更新助手与当前程序不一致。')
    _require_signed(staged, expected=expected_version, newer=True)
    try:
        subprocess.Popen([str(helper), '--apply-client-update', str(os.getpid()), digest],
                         env={**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'}, cwd=app)
    except OSError:
        staged.unlink(missing_ok=True)
        raise


def run_helper(parent_pid, digest):
    import ctypes
    from ctypes import wintypes
    helper = Path(sys.executable).resolve()
    if not getattr(sys, 'frozen', False) or helper.name != 'FoxoUpdater.exe' or helper.parent.name != '.foxo-client-update':
        raise ResourceError('更新助手位置无效。')
    k = ctypes.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.restype = wintypes.HANDLE
    handle = k.OpenProcess(0x00100000, False, int(parent_pid))
    if not handle and ctypes.get_last_error() != 87:  # An exited PID is no longer present.
        raise ResourceError('无法确认原进程已经退出，请关闭 Foxo 后重试。')
    if handle:
        try:
            if k.WaitForSingleObject(wintypes.HANDLE(handle), 90000) != 0:
                raise ResourceError('请先关闭 Foxo 再重试。')
        finally:
            k.CloseHandle(wintypes.HANDLE(handle))
    app = helper.parent.parent
    from foxo.glossary_update import update_lock
    with update_lock(helper.parent):
        with tempfile.TemporaryDirectory(prefix='startup-', dir=helper.parent, ignore_cleanup_errors=True) as temp:
            _require_signed(app / 'Foxo.exe')
            _require_signed(helper.parent / 'next.exe', newer=True)
            target = replace_client(app, helper.parent / 'next.exe', digest)
            restart_replacement(target, helper.parent / 'previous.exe', digest, Path(temp))


def mark_update_startup(app, stage):
    token = os.environ.get('FOXO_UPDATE_STARTUP', '')
    if re.fullmatch(r'startup-[a-z0-9_]{8,32}', token):
        receipt = app / '.foxo-client-update' / token
        try:
            (receipt / stage).touch()
        except FileNotFoundError:
            pass  # The helper already finished or was closed.


def legacy_window_ready(target):
    """Older builds can report readiness only through their visible Windows GUI."""
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL('user32')
    kernel = ctypes.WinDLL('kernel32')
    kernel.OpenProcess.restype = wintypes.HANDLE
    found = False

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def visit(hwnd, _):
        nonlocal found
        hwnd = wintypes.HWND(hwnd)
        if not user.IsWindowVisible(hwnd):
            return True
        title = ctypes.create_unicode_buffer(128)
        user.GetWindowTextW(hwnd, title, len(title))
        if title.value not in ('Foxo', 'Foxo · 安装日中词库'):
            return True
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        handle = kernel.OpenProcess(0x1000, False, pid.value)
        if handle:
            handle = wintypes.HANDLE(handle)
            try:
                path = ctypes.create_unicode_buffer(32768)
                size = wintypes.DWORD(len(path))
                if (kernel.QueryFullProcessImageNameW(handle, 0, path, ctypes.byref(size))
                        and Path(path.value) == target):
                    found = bool(user.SendMessageTimeoutW(hwnd, 0, 0, 0, 2, 250, None))
            finally:
                kernel.CloseHandle(handle)
        return not found

    user.EnumWindows(visit, 0)
    return found


def restart_replacement(target, backup, digest, receipt, timeout=90):
    """Restore the previous binary if Windows rejects the image or startup crashes."""
    _require_signed(target, newer=True)
    args = [str(target)]
    env = {**os.environ, 'PYINSTALLER_RESET_ENVIRONMENT': '1'}
    try:
        child = subprocess.Popen(args, cwd=target.parent, env={**env, 'FOXO_UPDATE_STARTUP': receipt.name})
    except OSError:
        child = None
    if child is not None:
        deadline = time.monotonic() + timeout
        next_window_check = time.monotonic() + 2
        while time.monotonic() < deadline:
            if (receipt / 'ready').is_file():
                return
            if child.poll() is not None:
                break
            if time.monotonic() >= next_window_check and not (receipt / 'starting').is_file():
                if legacy_window_ready(target):
                    return
                next_window_check = time.monotonic() + 2
            time.sleep(0.2)
        if child.poll() is None:
            if (receipt / 'ready').is_file() or (
                    not (receipt / 'starting').is_file() and legacy_window_ready(target)):
                return
            killer = Path(os.environ['SystemRoot']) / 'System32' / 'taskkill.exe'
            try:
                subprocess.run([str(killer), '/PID', str(child.pid), '/T', '/F'], timeout=10,
                               creationflags=subprocess.CREATE_NO_WINDOW, capture_output=True)
                child.wait(timeout=10)
            except (OSError, subprocess.TimeoutExpired):
                raise ResourceError('新版启动超时，无法确认它已退出。请关闭 Foxo 后从 previous.exe 恢复。') from None
        elif child.returncode == 0 and not (receipt / 'starting').is_file():
            return
    if file_hash(target) != digest:
        raise ResourceError('程序文件已变化，旧版备份保存在 previous.exe。')
    _require_signed(backup)
    for attempt in range(20):
        try:
            os.replace(backup, target)
            break
        except PermissionError:
            if attempt == 19:
                raise ResourceError('无法恢复正在使用的 Foxo.exe。关闭程序后可从 previous.exe 恢复。') from None
            time.sleep(0.25)
    try:
        _require_signed(target)
        subprocess.Popen(args, cwd=target.parent, env=env)
    except OSError:
        raise ResourceError('已恢复原版 Foxo.exe，请手动启动。') from None
    raise ResourceError('新版启动失败，已恢复并重新启动原版 Foxo。')


def replace_client(app, staged, digest, attempts=120):
    """Replace exactly one client after its Windows image lock is released."""
    import ctypes
    target = app / 'Foxo.exe'
    if not (target.is_file() and staged.parent.resolve() == (app / '.foxo-client-update').resolve()
            and staged.name == 'next.exe' and file_hash(staged) == digest):
        raise ResourceError('待安装客户端校验失败。')
    backup = staged.parent / 'previous.exe'
    original = file_hash(target)
    # ReplaceFileW makes replacement and backup one filesystem operation.
    replace = ctypes.WinDLL('kernel32', use_last_error=True).ReplaceFileW
    replace.argtypes = [ctypes.c_wchar_p] * 3 + [ctypes.c_ulong, ctypes.c_void_p, ctypes.c_void_p]
    for _ in range(attempts):
        if replace(str(target), str(staged), str(backup), 0, None, None):
            return target
        error = ctypes.get_last_error()
        # ReplaceFileW can move the original to the backup before its final rename fails.
        if not target.exists() and backup.is_file() and file_hash(backup) == original:
            os.replace(backup, target)
            raise ResourceError('替换失败，已恢复原版 Foxo.exe。')
        if error not in (5, 32, 33, 1175, 1176):
            raise ctypes.WinError(error)
        if _ + 1 < attempts:
            time.sleep(0.5)
    raise ResourceError('Foxo.exe 仍被占用，原版本已保留。')
