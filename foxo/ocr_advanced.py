"""高级 OCR 引擎：多尺度识别 + 时空滤波

多尺度策略：
  1. 全屏低分辨率快速检测（只跑检测网络，不跑识别网络）
  2. 对每个文字区域裁剪后放大到高分辨率再识别
  3. 兼顾速度和小字体准确率

时空滤波：
  1. 连续 N 帧出现同一段文字才认为是"真文本"
  2. 过滤 OCR 抖动（偶尔误识别的单帧噪声）
"""

import numpy as np
from collections import defaultdict

# 时空滤波状态
# 归一化文本对应的连续确认帧数
_text_frame_count = defaultdict(int)


def normalize_text(text):
    """归一化文本：去除空格、标点差异，用于时空滤波比较"""
    import re
    t = text.strip().lower()
    # 去除常见 OCR 抖动字符
    t = re.sub(r'[\s\.,;:!?。，；：！？\'"`]+', '', t)
    return t


def temporal_filter(texts, min_frames=2):
    """时空滤波：只保留连续 min_frames 帧出现的文本

    Args:
        texts: 本次 OCR 识别到的文本列表
        min_frames: 连续出现的最小帧数

    Returns:
        set - 确认稳定的文本集合
    """
    global _text_frame_count

    cur_texts = set()
    for t in texts:
        if t and t.strip():
            cur_texts.add(normalize_text(t))

    # 只保留在当前帧出现的文本。
    new_counts = defaultdict(int)
    for norm_text in cur_texts:
        # 上一帧也存在 → 累加；否则从 1 开始
        new_counts[norm_text] = _text_frame_count.get(norm_text, 0) + 1

    _text_frame_count = new_counts

    # 筛选确认的文本
    confirmed = set()
    for t in texts:
        if t and t.strip():
            norm = normalize_text(t)
            if _text_frame_count.get(norm, 0) >= min_frames:
                confirmed.add(t)

    return confirmed


def reset_temporal_filter():
    """重置时空滤波状态"""
    _text_frame_count.clear()


def multi_scale_ocr(ocr_model, img, ocr_kwargs, detect_width=640, recog_scale=2.0):
    """多尺度 OCR — 真正的多尺度识别

    策略：
      1. 阶段一：原图标准 OCR（捕获大部分文字）
      2. 阶段二：对小字体框 (<25px) 裁剪后，尝试 2x/3x/4x 多档放大重识别
      3. 阶段三：对中等字体框 (25-50px) 低置信度，尝试 1.5x 放大重识别
      4. 每档放大重识别时，选取置信度最高的结果
      5. 坐标正确映射回原图

    Args:
        ocr_model: RapidOCR 实例
        img: 原始 RGB 图像
        ocr_kwargs: OCR 参数 (box_thresh, unclip_ratio, text_score)
        detect_width: 未使用（保留接口兼容）
        recog_scale: 未使用（保留接口兼容）

    Returns:
        list of (box, text, conf) - box 为原图坐标
    """
    import cv2

    h, w = img.shape[:2]

    if not img.flags['C_CONTIGUOUS']:
        img = np.ascontiguousarray(img)

    # 阶段一：原图标准 OCR
    result, _ = ocr_model(img, use_cls=False, **ocr_kwargs)
    if not result:
        return []

    final_results = []
    recheck_count = 0
    MAX_RECHECKS = 16  # 最多重识别 16 个框，避免性能退化

    for item in result:
        if not item or len(item) < 2:
            continue
        box, text = item[0], item[1]
        conf = _to_float(item[2]) if len(item) >= 3 else 1.0

        ys = [p[1] for p in box]
        xs = [p[0] for p in box]
        box_h = max(ys) - min(ys)
        box_w = max(xs) - min(xs)

        # 阶段二：小字体 (<25px) 多档放大重识别
        is_small = box_h < 25 and box_h > 4 and box_w > 6
        is_low_conf = _to_float(conf) < 0.7
        is_empty = not text.strip()

        retry_small = is_small and (is_low_conf or is_empty)
        retry_medium = 25 <= box_h <= 50 and is_low_conf
        if (retry_small or retry_medium) and recheck_count < MAX_RECHECKS:
            pad = max(2, int(box_h * (0.4 if retry_small else 0.2)))
            x1, x2 = max(0, int(min(xs)) - pad), min(w, int(max(xs)) + pad)
            y1, y2 = max(0, int(min(ys)) - pad), min(h, int(max(ys)) + pad)
            crop = img[y1:y2, x1:x2]
            if crop.size:
                scales = [1.5]
                if retry_small:
                    scales = [4, 3, 2] if crop.shape[0] < 12 else [3, 2] if crop.shape[0] < 20 else [2]
                recheck_count += 1
                for scale in scales:
                    resized = cv2.resize(crop, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
                    candidates, _ = ocr_model(resized, use_cls=False, **ocr_kwargs)
                    for candidate in candidates or []:
                        if len(candidate) < 3 or not candidate[1].strip():
                            continue
                        score = _to_float(candidate[2])
                        if score <= conf:
                            continue
                        # Compare geometry in the source frame so an adjacent label cannot win on confidence.
                        cx = [p[0] * crop.shape[1] / resized.shape[1] + x1 for p in candidate[0]]
                        cy = [p[1] * crop.shape[0] / resized.shape[0] + y1 for p in candidate[0]]
                        iw = max(0, min(max(xs), max(cx)) - max(min(xs), min(cx)))
                        ih = max(0, min(max(ys), max(cy)) - max(min(ys), min(cy)))
                        area = (max(cx) - min(cx)) * (max(cy) - min(cy))
                        if iw * ih >= 0.5 * max(area, box_w * box_h):
                            text, conf = candidate[1], score

        final_results.append((box, text, conf))

    return final_results


def _to_float(v, default=0.0):
    """安全转 float（OCR 返回的 conf 可能是字符串）"""
    try:
        return float(v)
    except (TypeError, ValueError):
        return default
