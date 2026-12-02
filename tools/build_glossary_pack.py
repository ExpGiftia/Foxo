"""Build the Japanese OCR glossary from approved text pairs and attribution files."""

import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZIP_LZMA, ZipFile, ZipInfo


def read_pairs(mapping):
    if not isinstance(mapping, dict) or not all(
        isinstance(src, str) and src.strip() and isinstance(dst, str) and dst.strip()
        for src, dst in mapping.items()
    ):
        raise ValueError('Expected nonempty source and translation strings')
    return mapping


def build(data, notices, output):
    def read(name):
        return json.loads((data / name).read_text(encoding='utf-8-sig'))

    def compact(obj):
        return json.dumps(obj, ensure_ascii=False, separators=(',', ':')).encode('utf-8')

    pack_path = 'packs/azur_promilia.json'
    local_path = 'local_glossaries/azur_promilia.json'
    pack = read(pack_path)
    entries = []
    for item in pack['entries']:
        if item.get('enabled', True):
            pair = {'src': item['src'], 'dst': item['dst']}
            read_pairs(pair)
            entries.append(pair)
    files = {
        'game_dict.json': compact(read_pairs(read('game_dict.json'))),
        pack_path: compact({'terms': read_pairs(pack['terms']), 'entries': entries}),
        local_path: b'{}',
        'SOURCES.txt': (
            'Foxo public base glossary and templates\n'
            'Source: https://github.com/miaoyu2233/Foxo/tree/5c007cc/data\n'
            'References: https://wiki.biligame.com/ap/ and https://azurpromilia.wikiru.jp/\n'
        ).encode('utf-8'),
        'licenses/Foxo-LICENSE.txt': (notices / 'Foxo-LICENSE.txt').read_bytes(),
    }
    # Verify the reviewed public inputs before packaging. Local dictionaries are user data.
    expected = {
        'game_dict.json': '970aa27f2d4318d360b0494960186bb3e9405284e1d366185e6959ace689c184',
        pack_path: 'dfd9cda97c57e307893dde69a58e9f6489556ee3ff0e31cb7b01a56622d06dac',
    }
    for name, digest in expected.items():
        if hashlib.sha256(files[name]).hexdigest() != digest:
            raise ValueError(f'Unreviewed base dictionary: {name}')
    with ZipFile(output, 'x') as archive:
        for name, content in files.items():
            entry = ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.create_system = 3
            entry.external_attr = 0o100644 << 16
            archive.writestr(entry, content, compress_type=ZIP_LZMA)
    print(hashlib.sha256(output.read_bytes()).hexdigest(), output.name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('data', type=Path)
    parser.add_argument('notices', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    build(args.data, args.notices, args.output)
