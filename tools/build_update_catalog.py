"""Write a release index next to Foxo.exe and the separately packaged glossary."""

import argparse
import hashlib
import json
from pathlib import Path


def item(folder, filename, version):
    if Path(filename).name != filename:
        raise ValueError('Expected a filename relative to the distribution folder')
    digest = hashlib.sha256()
    with (folder / filename).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return {'version': version, 'file': filename, 'sha256': digest.hexdigest()}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--client-version', required=True)
    parser.add_argument('--glossary-version', required=True)
    parser.add_argument('--glossary-file', required=True)
    args = parser.parse_args()
    catalog = {
        'client': item(args.folder, 'Foxo.exe', args.client_version),
        'glossary': item(args.folder, args.glossary_file, args.glossary_version),
    }
    (args.folder / 'releases.json').write_text(json.dumps(catalog, indent=2) + '\n', encoding='utf-8')
