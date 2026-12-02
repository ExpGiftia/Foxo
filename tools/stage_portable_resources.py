"""Prepare the portable ZIP's offline resources from the published, pinned archives."""

import argparse
import hashlib
import os
import shutil
import tempfile
from pathlib import Path
from zipfile import ZipFile

from foxo.glossary_resources import PACK_NAME, install
from foxo.ocr_catalog import RECOGNIZERS


def stage_resources(glossary_zip, model_dir, destination):
    """Create a new bundle directory, publishing it only after all checks pass."""
    if destination.exists():
        raise FileExistsError(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as temp:
        bundle = Path(temp) / 'bundle'
        install(bundle / 'data', glossary_zip)
        with ZipFile(glossary_zip) as glossary:
            for name in ('SOURCES.txt', 'licenses/Foxo-LICENSE.txt'):
                target = bundle / 'glossary-notices' / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(glossary.read(name))
        models = bundle / 'models' / 'ocr'
        models.mkdir(parents=True)
        for variant in ('ja_ui', 'ja_server'):
            model = RECOGNIZERS[variant]
            with (model_dir / model.archive).open('rb') as source:
                if _digest(source) != model.archive_sha256:
                    raise ValueError(f'Invalid archive: {model.archive}')
                source.seek(0)
                with ZipFile(source) as archive:
                    target = models / model.filename
                    with archive.open(model.filename) as weights, target.open('wb') as out:
                        shutil.copyfileobj(weights, out)
                    with target.open('rb') as weights:
                        if _digest(weights) != model.sha256:
                            raise ValueError(f'Invalid recognizer: {model.filename}')
                    notices = bundle / 'licenses' / model.archive.removesuffix('.zip')
                    notices.mkdir(parents=True)
                    for name in ('LICENSE-PaddleOCR.txt', 'NOTICE.txt'):
                        (notices / name).write_bytes(archive.read(name))
        os.rename(bundle, destination)


def _digest(stream):
    digest = hashlib.sha256()
    for chunk in iter(lambda: stream.read(1024 * 1024), b''):
        digest.update(chunk)
    return digest.hexdigest()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('glossary_zip', type=Path, help=PACK_NAME)
    parser.add_argument('model_dir', type=Path, help='Directory containing both Japanese UI model ZIPs')
    parser.add_argument('destination', type=Path, help='New portable bundle directory')
    args = parser.parse_args()
    stage_resources(args.glossary_zip, args.model_dir, args.destination)
