import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from zipfile import ZipFile

from foxo import glossary_update as glossary
from foxo.glossary_resources import DICTIONARIES, ResourceError
from foxo.updates import Release, check, download, local_version, replace_client


class UpdateTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / 'data'
        self.package = self.root / 'terms.zip'
        self.catalog = self.root / 'releases.json'
        self.files = {name: b'{"menu":"old"}' for name in DICTIONARIES}
        self.files['packs/azur_promilia.json'] = b'{"terms":{},"entries":[]}'
        self.files['licenses/Foxo-LICENSE.txt'] = b'notice'
        self.files['SOURCES.txt'] = b'source'

    def build(self, files, target='v1.2', mode='full', base=''):
        with ZipFile(self.package, 'w') as out:
            for name, data in files.items():
                out.writestr(name, data)
        sha = hashlib.sha256(self.package.read_bytes()).hexdigest()
        return Release('glossary', target, '', self.package, sha, mode, base)

    def test_versions_download_and_no_downgrade(self):
        release = self.build(self.files)
        self.catalog.write_text(json.dumps({'glossary': {'version': release.version,
            'file': self.package.name, 'sha256': release.digest}}))
        received = check(self.root, 'glossary', {}, catalog=self.catalog)
        download(received, self.root / 'download.zip', lambda size: None)
        glossary.install_update(self.root, self.root / 'download.zip', received)
        self.assertEqual(local_version(self.root, 'glossary'), 'v1.2')
        self.assertIsNone(check(self.root, 'glossary', {}, catalog=self.catalog))
        with self.assertRaises(ResourceError):
            glossary.install_update(self.root, self.package, release)
        self.catalog.write_text(json.dumps({'client': {'version': '0.2.0b2',
            'file': 'Foxo.exe', 'sha256': release.digest}}))
        self.assertIsNone(check(self.root, 'client', {}, catalog=self.catalog))

    def test_delta_and_restart_recovery(self):
        release = self.build(self.files)
        glossary.install_update(self.root, self.package, release)
        name = 'local_glossaries/azur_promilia.json'
        next_files = {name: b'{"menu":"new"}', 'changes.json': json.dumps({
            'modified': [name], 'deleted': ['SOURCES.txt'], 'deleted_dir': ['licenses']})}
        delta = self.build(next_files, 'v2', 'incremental', release.version)
        glossary.install_update(self.root, self.package, delta)
        self.assertFalse((self.data / 'licenses').exists())
        self.assertFalse((self.data / 'SOURCES.txt').exists())
        self.assertEqual((self.data / name).read_bytes(), next_files[name])
        # Restore a journal as it would exist after interruption before final commit.
        state = self.data / '.foxo-updates'
        (state / 'installing.json').write_text(json.dumps({'files': [name, 'SOURCES.txt',
            'licenses/Foxo-LICENSE.txt'], 'dirs': dict.fromkeys(glossary.DIRS, True)}))
        glossary.recover(self.data)
        self.assertEqual((self.data / name).read_bytes(), self.files[name])
        self.assertEqual(local_version(self.root, 'glossary'), release.version)
        self.assertEqual((self.data / 'SOURCES.txt').read_bytes(), b'source')
        self.assertEqual((self.data / 'licenses/Foxo-LICENSE.txt').read_bytes(), b'notice')

    def test_full_delta_add_and_wrong_base(self):
        seed = self.build({k: v for k, v in self.files.items() if not k.startswith('licenses/')})
        glossary.install_update(self.root, self.package, seed)
        delta = self.build({'licenses/Foxo-LICENSE.txt': b'notice', 'changes.json': json.dumps({
            'added_dir': ['licenses'], 'added': ['licenses/Foxo-LICENSE.txt']})},
            'v2', 'incremental', 'v1')
        with self.assertRaises(ResourceError):
            glossary.install_update(self.root, self.package, delta)
        from dataclasses import replace
        glossary.install_update(self.root, self.package, replace(delta, base=seed.version))
        self.assertEqual((self.data / 'licenses/Foxo-LICENSE.txt').read_bytes(), b'notice')

    def test_validation_precedes_installation(self):
        for bad in ('../outside', '/outside', 'C:/outside', 'packs/../../outside', 'config.json'):
            files = dict(self.files, **{bad: b'bad'})
            release = self.build(files)
            with self.subTest(bad=bad), self.assertRaises(ResourceError):
                glossary.install_update(self.root, self.package, release)
        self.assertFalse((self.root / 'outside').exists())
        with self.assertRaises(ResourceError):
            download(Release('client','v2','',self.package,'0'*64),
                     self.root / 'wrong.bin',lambda _: None)

    def test_rollback_after_partial_write_preserves_user_files(self):
        glossary.install_update(self.root, self.package, self.build(self.files))
        modified = self.data / 'local_glossaries/azur_promilia.json'
        modified.write_text('{"custom":"mine"}')
        real = glossary.atomic
        once = [True]
        def fail(path, data):
            if once and path == self.data / 'packs/azur_promilia.json':
                once.pop()
                raise OSError('simulated write failure')
            real(path, data)
        next_release = self.build(dict(self.files, **{'game_dict.json': b'{"a":"b"}'}), 'v3')
        with patch.object(glossary, 'atomic', side_effect=fail), self.assertRaises(OSError):
            glossary.install_update(self.root, self.package, next_release)
        self.assertEqual(modified.read_text(), '{"custom":"mine"}')
        self.assertEqual(local_version(self.root, 'glossary'), 'v1.2')

    @unittest.skipUnless(os.name == 'nt', 'Windows image replacement')
    def test_windows_replacement_preserves_backup_and_other_files(self):
        old = self.root / 'Foxo.exe'
        old.write_bytes(b'first')
        cfg = self.root / 'config.json'
        cfg.write_bytes(b'config')
        folder = self.root / '.foxo-client-update'
        folder.mkdir()
        stage = folder / 'next.exe'
        stage.write_bytes(b'second')
        with self.assertRaises(ResourceError):
            replace_client(self.root, stage, '0'*64, 1)
        replace_client(self.root, stage, hashlib.sha256(b'second').hexdigest(), 1)
        self.assertEqual(old.read_bytes(), b'second')
        self.assertEqual((folder / 'previous.exe').read_bytes(), b'first')
        self.assertEqual(cfg.read_bytes(), b'config')
