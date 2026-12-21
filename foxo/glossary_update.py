"""Update only known glossary documents, with crash recovery and one previous backup."""

import json
import os
import re
import tempfile
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

from PySide6.QtCore import QLockFile

from foxo.glossary_resources import DICTIONARIES, ResourceError
from foxo.updates import local_version, version


NOTICES = {'SOURCES.txt', 'licenses/Foxo-LICENSE.txt'}
FILES = set(DICTIONARIES) | NOTICES
DIRS = {'packs', 'local_glossaries', 'licenses'}


def atomic(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        name = Path(temp.name)
        try:
            temp.write(contents)
            temp.flush()
            os.fsync(temp.fileno())
        except BaseException:
            temp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def safe_path(root, name):
    candidate = root / name
    if candidate.resolve() != root.resolve() / name:
        raise ResourceError('词库文件或目录指向其他位置。')
    return candidate


@contextmanager
def update_lock(folder):
    folder.mkdir(parents=True, exist_ok=True)
    lock = QLockFile(str(folder / 'install.lock'))
    lock.setStaleLockTime(0)
    if not lock.tryLock(0):
        raise ResourceError('其他 Foxo 进程正在安装更新。')
    try:
        yield
    finally:
        lock.unlock()


def validate(name, content):
    if name not in DICTIONARIES:
        return
    obj = json.loads(content)
    def pairs(d):
        return isinstance(d, dict) and all(isinstance(v, str) for v in d.values())
    if name.startswith('packs/'):
        ok = (isinstance(obj, dict) and set(obj) == {'terms', 'entries'} and pairs(obj['terms'])
              and isinstance(obj['entries'], list)
              and all(pairs(e) and set(e) == {'src', 'dst'} for e in obj['entries']))
    else:
        ok = pairs(obj)
    if not ok:
        raise ResourceError('词库格式无效。')


def changes(archive, incremental):
    docs = {}
    total = 0
    for item in archive.infolist():
        name = item.filename
        mode = (item.external_attr >> 16) & 0o170000
        if item.is_dir() and mode in (0, 0o040000) and name in {d + '/' for d in DIRS}:
            continue
        if name not in FILES | {'changes.json'} or name in docs or mode not in (0, 0o100000):
            raise ResourceError('更新包包含不支持的路径或链接。')
        total += item.file_size
        if total > 48 * 1024**2:
            raise ResourceError('解压后的词库超过大小上限。')
        docs[name] = archive.read(item)
    if incremental:
        delta = json.loads(docs.pop('changes.json'))
        if not isinstance(delta, dict):
            raise ResourceError('增量清单无效。')
        lists = {}
        for key in ('added', 'modified', 'deleted', 'added_dir', 'deleted_dir'):
            values = delta.get(key, [])
            allowed = DIRS if key.endswith('_dir') else FILES
            if not isinstance(values, list) or not all(isinstance(v, str) and v in allowed for v in values):
                raise ResourceError('增量清单含有不支持的路径。')
            lists[key] = set(values)
        deleted = lists['deleted'] | {n for n in FILES if n.split('/')[0] in lists['deleted_dir']}
        added_dirs, deleted_dirs = lists['added_dir'], lists['deleted_dir']
        if (set(docs) != lists['added'] | lists['modified'] or deleted & set(docs)
                or deleted & set(DICTIONARIES)):
            raise ResourceError('增量清单与词库不一致，请改用完整包。')
    else:
        if 'changes.json' in docs or not set(DICTIONARIES) <= set(docs):
            raise ResourceError('缺少完整的日中词库。')
        deleted = NOTICES - set(docs)
        added_dirs, deleted_dirs = set(), set()
    for name, content in docs.items():
        validate(name, content)
    return docs, deleted, added_dirs, deleted_dirs


def _recover(data, state):
    journal = state / 'installing.json'
    if not journal.exists():
        return
    transaction = json.loads(journal.read_text(encoding='utf-8'))
    changed = transaction['files']
    dirs = transaction['dirs']
    if not isinstance(changed, list) or not all(n in FILES or (isinstance(n, str) and
            re.fullmatch(r'licenses/[A-Za-z0-9_-]+\.(?:md|txt)', n)) for n in changed) or set(dirs) != DIRS:
        raise ResourceError('词库恢复清单无效。')
    with ZipFile(state / 'previous.zip') as backup:
        for name in changed:
            dest = safe_path(data, name)
            if name in backup.namelist():
                atomic(dest, backup.read(name))
            elif dest.exists():
                dest.unlink()
        if 'version' in backup.namelist():
            atomic(state / 'version', backup.read('version'))
        else:
            (state / 'version').unlink(missing_ok=True)
    for name, existed in dirs.items():
        directory = safe_path(data, name)
        if existed:
            directory.mkdir(exist_ok=True)
        elif directory.is_dir() and not any(directory.iterdir()):
            directory.rmdir()
    journal.unlink()


def recover(data):
    state = safe_path(data, '.foxo-updates')
    if (state / 'installing.json').exists():
        with update_lock(state):
            _recover(data, state)


def install_update(app, package, release):
    data = app / 'data'
    state = safe_path(data, '.foxo-updates')
    with ZipFile(package) as archive:
        docs, deleted, added_dirs, deleted_dirs = changes(archive, release.mode == 'incremental')
    with update_lock(state):
        _recover(data, state)
        current = local_version(app, 'glossary')
        if version(current) >= version(release.version):
            raise ResourceError('已安装同版或更新的词库。')
        if release.mode == 'incremental' and (current != release.base or
                any(not (data / n).is_file() for n in DICTIONARIES)):
            raise ResourceError('增量包的基础版本已改变，请重新检查或使用完整包。')
        changed = sorted(set(docs) | deleted)
        with tempfile.TemporaryDirectory(dir=state) as temp:
            backup = Path(temp) / 'previous.zip'
            with ZipFile(backup, 'w', ZIP_DEFLATED) as out:
                for name in changed:
                    path = safe_path(data, name)
                    if path.is_file():
                        out.write(path, name)
                if (state / 'version').is_file():
                    out.write(state / 'version', 'version')
            os.replace(backup, state / 'previous.zip')
        old_dirs = {n: safe_path(data, n).is_dir() for n in DIRS}
        atomic(state / 'installing.json', json.dumps({'files': changed, 'dirs': old_dirs}).encode())
        try:
            for name in deleted:
                safe_path(data, name).unlink(missing_ok=True)
            for name in added_dirs:
                safe_path(data, name).mkdir(exist_ok=True)
            for name, content in docs.items():
                atomic(safe_path(data, name), content)
            for name in deleted_dirs:
                path = safe_path(data, name)
                if path.is_dir() and not any(path.iterdir()):
                    path.rmdir()
            atomic(state / 'version', release.version.encode())
            (state / 'installing.json').unlink()
        except BaseException:
            _recover(data, state)
            raise
