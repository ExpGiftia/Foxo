"""OCR 模型与显卡加速管理：DirectML 检测与 本地识别模型下载、校验"""

import hashlib
import os
import tempfile
from functools import lru_cache
import requests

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
    if model.download_series:
        return tr('请在设置 → 性能中下载 {model}', model=tr(model.label))
    return tr('内置模型缺失或损坏：{model}。请重新安装 Foxo 或选择其他模型。', model=tr(model.label))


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
def _sha256(path, mtime_ns, size):
    # Workers check readiness on each frame. Rehash only after a file change.
    digest = hashlib.sha256()
    with open(path, 'rb') as model:
        for block in iter(lambda: model.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def get_v5_rec_path(dest_dir=None, *, variant=None):
    variant = variant or selected_v5_variant()
    model = RECOGNIZERS[variant]
    if model.download_series:
        folder = dest_dir or get_ocr_models_dir()
    else:
        folder = os.path.join(os.path.dirname(__file__), 'ocr_assets')
    path = os.path.join(folder, model.filename)
    try:
        stat = os.stat(path)
        if _sha256(path, stat.st_mtime_ns, stat.st_size) == model.sha256:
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
    if not model.download_series:
        raise RuntimeError(model_unavailable_message(variant))
    os.makedirs(folder, exist_ok=True)
    url = f'{REC_BASE_URL}/{model.download_series}/rec/{model.filename}'
    return _download_with_mirrors(
        (url,), os.path.join(folder, model.filename),
        progress_cb=progress_cb, cancel_event=cancel_event, timeout=timeout,
        expected_sha256=model.sha256,
    )


def _download_with_mirrors(urls, target_path, min_bytes=1, progress_cb=None, cancel_event=None,
                           timeout=45, expected_sha256=None):
    """按镜像列表顺序流式下载到临时文件并校验最小体积后原子替换"""
    last_err = None
    for url in urls:
        if cancel_event is not None and cancel_event.is_set():
            raise RuntimeError('下载已取消')
        tmp_path = None
        resp = None
        try:
            resp = requests.get(url, stream=True, timeout=timeout, allow_redirects=True)
            if resp.status_code >= 400:
                last_err = f'HTTP {resp.status_code} ({url})'
                continue
            total = int(resp.headers.get('content-length') or 0)
            downloaded = 0
            last_cb = 0
            with tempfile.NamedTemporaryFile(dir=os.path.dirname(target_path), suffix='.tmp', delete=False) as f:
                tmp_path = f.name
                for chunk in resp.iter_content(chunk_size=65536):
                    if cancel_event is not None and cancel_event.is_set():
                        raise RuntimeError('下载已取消')
                    if not chunk:
                        continue
                    f.write(chunk)
                    downloaded += len(chunk)
                    if progress_cb is not None and (downloaded - last_cb >= 65536 or (total > 0 and downloaded >= total)):
                        last_cb = downloaded
                        try:
                            progress_cb(downloaded, total)
                        except Exception:
                            pass
            if downloaded < min_bytes:
                last_err = f'文件大小异常 ({downloaded} bytes < {min_bytes})'
                continue
            if progress_cb is not None:
                try:
                    progress_cb(downloaded, total or downloaded)
                except Exception:
                    pass
            if expected_sha256:
                stat = os.stat(tmp_path)
                if _sha256(tmp_path, stat.st_mtime_ns, stat.st_size) != expected_sha256:
                    raise ValueError('模型 SHA-256 校验失败')
            if cancel_event is not None and cancel_event.is_set():
                raise RuntimeError('下载已取消')
            os.replace(tmp_path, target_path)
            return target_path
        except Exception as e:
            last_err = str(e)
            if cancel_event is not None and cancel_event.is_set():
                raise
        finally:
            if resp is not None:
                try:
                    resp.close()
                except Exception:
                    pass
            if tmp_path and os.path.exists(tmp_path):
                try:
                    os.remove(tmp_path)
                except OSError:
                    pass
    raise RuntimeError(last_err or '模型下载失败')
