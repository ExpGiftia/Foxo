"""OCR 模型与显卡加速管理：DirectML 检测与 本地识别模型下载、校验"""

import hashlib
import os
import tempfile
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile

from foxo.glossary_resources import open_download

from foxo import config as _config_mod
from foxo.i18n import tr
from foxo.ocr_catalog import RECOGNIZERS

REC_BASE_URL = 'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx'


def selected_v5_variant():
    return _config_mod.config.get('ocr_rec_variant', _config_mod.DEFAULT_CONFIG['ocr_rec_variant'])


def directml_requested(variant=None):
    variant = variant or selected_v5_variant()
    return variant != 'cpu_fast' and bool(_config_mod.config.get('use_directml', True))


def model_unavailable_message(variant):
    model = RECOGNIZERS[variant]
    return tr('请在设置 → 性能中下载 {model}', model=tr(model.label))


def is_directml_available() -> bool:
    """检测当前环境是否支持 DirectML 显卡推理加速"""
    try:
        from onnxruntime import get_available_providers
        return 'DmlExecutionProvider' in (get_available_providers() or ())
    except Exception:
        return False


def get_ocr_models_dir() -> str:
    """返回可写 OCR 模型存储目录"""
    return getattr(_config_mod, 'OCR_MODELS_DIR', os.path.join(_config_mod.APP_DIR, 'models', 'ocr'))


@lru_cache(maxsize=8)
def _sha256(path, mtime_ns, size, file_id):
    # Workers check readiness on each frame. Rehash only after a file change.
    digest = hashlib.sha256()
    with open(path, 'rb') as model:
        for block in iter(lambda: model.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def invalidate_ocr_model_cache():
    _sha256.cache_clear()


def get_v5_rec_path(dest_dir=None, *, variant=None):
    variant = variant or selected_v5_variant()
    model = RECOGNIZERS[variant]
    folder = dest_dir or get_ocr_models_dir()
    path = os.path.join(folder, model.filename)
    try:
        stat = os.stat(path)
        if _sha256(path, stat.st_mtime_ns, stat.st_size, stat.st_ino) == model.sha256:
            return path
    except OSError:
        pass
    return None


def download_v5_rec_model(dest_dir=None, progress_cb=None, cancel_event=None, timeout=45, *, variant=None):
    variant = variant or selected_v5_variant()
    folder = dest_dir or get_ocr_models_dir()
    existing = get_v5_rec_path(folder, variant=variant)
    if existing:
        return existing
    model = RECOGNIZERS[variant]
    directory = Path(folder)
    directory.mkdir(parents=True, exist_ok=True)
    if model.archive:
        url = 'https://github.com/ExpGiftia/Foxo/releases/download/v0.4.0/' + model.archive
    else:
        url = f'{REC_BASE_URL}/{model.download_series}/rec/{model.filename}'

    def check_cancel():
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError('下载已取消')

    check_cancel()
    with tempfile.TemporaryDirectory(dir=directory) as staging:
        tmp = Path(staging)
        downloaded = tmp / 'download'
        digest = hashlib.sha256()
        limit = 100 * 1024 * 1024
        size = 0
        with open_download(url, timeout=timeout) as response, downloaded.open('wb') as output:
            total = int(response.headers.get('Content-Length') or 0)
            for block in response.iter_content(256 * 1024):
                check_cancel()
                size += len(block)
                if size > limit:
                    raise ValueError('模型超过大小上限')
                output.write(block)
                digest.update(block)
                if progress_cb:
                    progress_cb(size, total)
        if digest.hexdigest() != (model.archive_sha256 or model.sha256):
            raise ValueError('模型 SHA-256 校验失败')
        weights = downloaded
        if model.archive:
            weights = tmp / model.filename
            with ZipFile(downloaded) as archive:
                info = archive.getinfo(model.filename)
                if info.file_size > limit:
                    raise ValueError('模型超过大小上限')
                with archive.open(info) as source, weights.open('wb') as output:
                    for block in iter(lambda: source.read(256 * 1024), b''):
                        check_cancel()
                        output.write(block)
            if not get_v5_rec_path(staging, variant=variant):
                raise ValueError('模型 SHA-256 校验失败')
        check_cancel()
        target = directory / model.filename
        os.replace(weights, target)
        invalidate_ocr_model_cache()
        return str(target)
