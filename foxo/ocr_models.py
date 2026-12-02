"""OCR 模型与显卡加速管理：DirectML 检测及日文 PP-OCRv4 轻量模型按需下载与解析"""

import hashlib
import os
import tempfile
from functools import lru_cache
import requests

from foxo import config as _config_mod

V5_REC_NAME = 'ch_PP-OCRv5_rec_mobile.onnx'
V5_REC_URL = (
    'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/'
    'onnx/PP-OCRv5/rec/' + V5_REC_NAME
)
V5_REC_SHA256 = '5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5'


JAPAN_REC_ONNX_NAME = 'japan_PP-OCRv4_rec_mobile.onnx'
JAPAN_REC_DICT_NAME = 'japan_dict.txt'
JAPAN_REC_MIN_BYTES = 1_000_000

JAPAN_REC_ONNX_URLS = (
    'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/master/onnx/PP-OCRv4/rec/japan_PP-OCRv4_rec_mobile.onnx',
    'https://huggingface.co/DjB314/RapidOCR/resolve/main/onnx/PP-OCRv4/rec/japan_PP-OCRv4_rec_mobile.onnx',
)
JAPAN_REC_DICT_URLS = (
    'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/master/paddle/PP-OCRv4/rec/japan_PP-OCRv4_rec_mobile/japan_dict.txt',
    'https://huggingface.co/DjB314/RapidOCR/resolve/main/paddle/PP-OCRv4/rec/japan_PP-OCRv4_rec_mobile/japan_dict.txt',
)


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


def get_japan_rec_model_paths():
    """查找本地可用的日文 PP-OCRv4 识别模型及词典路径，返回 (onnx_path, dict_path_or_None)"""
    candidates = [get_ocr_models_dir()]
    bundle_dir = getattr(_config_mod, 'BUNDLE_DIR', '')
    if bundle_dir:
        bundle_ocr_dir = os.path.join(bundle_dir, 'models', 'ocr')
        if bundle_ocr_dir not in candidates:
            candidates.append(bundle_ocr_dir)

    for folder in candidates:
        if not folder or not os.path.isdir(folder):
            continue
        onnx_path = os.path.join(folder, JAPAN_REC_ONNX_NAME)
        if os.path.isfile(onnx_path):
            try:
                if os.path.getsize(onnx_path) >= JAPAN_REC_MIN_BYTES:
                    dict_path = os.path.join(folder, JAPAN_REC_DICT_NAME)
                    return onnx_path, (dict_path if os.path.isfile(dict_path) and os.path.getsize(dict_path) > 0 else None)
            except OSError:
                continue
    return None, None


def is_japan_rec_model_ready() -> bool:
    """判断本地日文 PP-OCRv4 识别模型是否已就绪"""
    return get_japan_rec_model_paths()[0] is not None


def _onnx_has_character_meta(onnx_path: str) -> bool:
    """检查 ONNX 模型元数据是否已内嵌 character 字典"""
    try:
        from onnxruntime import InferenceSession, SessionOptions
        opts = SessionOptions()
        opts.log_severity_level = 4
        sess = InferenceSession(onnx_path, sess_options=opts, providers=['CPUExecutionProvider'])
        meta = sess.get_modelmeta().custom_metadata_map or {}
        return bool(meta.get('character'))
    except Exception:
        return False


@lru_cache(maxsize=8)
def _sha256(path, mtime_ns, size):
    # Workers check readiness on each frame. Rehash only after a file change.
    digest = hashlib.sha256()
    with open(path, 'rb') as model:
        for block in iter(lambda: model.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def get_v5_rec_path(dest_dir=None):
    path = os.path.join(dest_dir or get_ocr_models_dir(), V5_REC_NAME)
    try:
        stat = os.stat(path)
        if _sha256(path, stat.st_mtime_ns, stat.st_size) == V5_REC_SHA256:
            return path
    except OSError:
        pass
    return None


def download_v5_rec_model(dest_dir=None, progress_cb=None, cancel_event=None, timeout=45):
    folder = dest_dir or get_ocr_models_dir()
    os.makedirs(folder, exist_ok=True)
    existing = get_v5_rec_path(folder)
    if existing:
        return existing
    return _download_with_mirrors(
        (V5_REC_URL,), os.path.join(folder, V5_REC_NAME),
        progress_cb=progress_cb, cancel_event=cancel_event, timeout=timeout,
        expected_sha256=V5_REC_SHA256,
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


def download_japan_rec_model(dest_dir=None, progress_cb=None, cancel_event=None, timeout=45):
    """下载日文 PP-OCRv4 轻量识别模型与词典文件到指定目录，返回 (onnx_path, dict_path_or_None)"""
    target_dir = dest_dir or get_ocr_models_dir()
    os.makedirs(target_dir, exist_ok=True)

    onnx_path = os.path.join(target_dir, JAPAN_REC_ONNX_NAME)
    dict_path = os.path.join(target_dir, JAPAN_REC_DICT_NAME)

    if not (os.path.isfile(onnx_path) and os.path.getsize(onnx_path) >= JAPAN_REC_MIN_BYTES):
        _download_with_mirrors(
            JAPAN_REC_ONNX_URLS,
            onnx_path,
            min_bytes=JAPAN_REC_MIN_BYTES,
            progress_cb=progress_cb,
            cancel_event=cancel_event,
            timeout=timeout,
        )

    final_dict_path = dict_path if (os.path.isfile(dict_path) and os.path.getsize(dict_path) > 0) else None
    if final_dict_path is None:
        try:
            _download_with_mirrors(
                JAPAN_REC_DICT_URLS,
                dict_path,
                min_bytes=100,
                progress_cb=None,
                cancel_event=cancel_event,
                timeout=timeout,
            )
            final_dict_path = dict_path
        except Exception as e:
            if cancel_event is not None and cancel_event.is_set():
                raise
            if not _onnx_has_character_meta(onnx_path):
                raise RuntimeError(f'日文词典下载失败且模型未内嵌字符集: {e}') from e

    return onnx_path, final_dict_path
