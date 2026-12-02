"""One-shot Google Cloud Vision OCR for a user-requested refresh."""

import base64
from io import BytesIO

import requests
from PIL import Image


_ENDPOINT = 'https://vision.googleapis.com/v1/images:annotate'
_LINE_BREAKS = {'EOL_SURE_SPACE', 'LINE_BREAK', 'HYPHEN'}


def _lines(paragraph):
    text, points, scores = [], [], []

    def finish():
        line = ''.join(text).strip()
        if line and points:
            xs, ys = zip(*points)
            left, top, right, bottom = min(xs), min(ys), max(xs), max(ys)
            if right > left and bottom > top:
                confidence = sum(scores) / len(scores) if scores else 1.0
                yield ([[left, top], [right, top], [right, bottom], [left, bottom]], line, confidence)
        text.clear()
        points.clear()
        scores.clear()

    for word in paragraph.get('words', []):
        for symbol in word.get('symbols', []):
            boundary = symbol.get('property', {}).get('detectedBreak', {})
            kind = boundary.get('type')
            prefix = boundary.get('isPrefix', False)
            if prefix and kind in _LINE_BREAKS:
                yield from finish()
            elif prefix and kind in ('SPACE', 'SURE_SPACE'):
                text.append(' ')
            text.append(symbol.get('text', ''))
            score = symbol.get('confidence', word.get('confidence', paragraph.get('confidence')))
            if isinstance(score, (int, float)) and 0 <= score <= 1:
                scores.append(score)
            vertices = symbol.get('boundingBox', {}).get('vertices') or word.get('boundingBox', {}).get('vertices', [])
            points.extend((p.get('x', 0), p.get('y', 0)) for p in vertices)
            if not prefix and kind in _LINE_BREAKS:
                yield from finish()
            elif not prefix and kind in ('SPACE', 'SURE_SPACE'):
                text.append(' ')
    yield from finish()


def recognize(img, src_lang, api_key):
    from foxo.ocr_baidu import BaiduRelay
    if isinstance(api_key, BaiduRelay):
        return api_key.recognize(img, src_lang)
    if not api_key or not api_key.strip():
        raise ValueError('请在性能设置中填写 Google Vision API Key')
    buffer = BytesIO()
    Image.fromarray(img).convert('RGB').save(buffer, format='JPEG', quality=92)
    encoded = base64.b64encode(buffer.getvalue()).decode('ascii')
    if len(encoded) > 9_900_000:
        raise ValueError('截图超过 Google Vision 的请求大小限制，请缩小选区')
    item = {'image': {'content': encoded}, 'features': [{'type': 'TEXT_DETECTION'}]}
    if src_lang and src_lang != 'auto':
        item['imageContext'] = {'languageHints': [src_lang]}

    try:
        with requests.post(_ENDPOINT, json={'requests': [item]}, headers={'X-Goog-Api-Key': api_key},
                           timeout=(4, 12), allow_redirects=False) as response:
            if response.status_code != 200:
                raise RuntimeError(f'Google Vision HTTP {response.status_code}，请检查密钥、API 启用状态及配额')
            data = response.json()
    except requests.RequestException as exc:
        raise RuntimeError('Google Vision 请求失败，请检查网络连接') from exc
    responses = data.get('responses')
    if not responses or not isinstance(responses[0], dict):
        raise ValueError('Google Vision 返回了无效的识别结果')
    result = responses[0]
    if result.get('error'):
        raise RuntimeError(f"Google Vision 识别失败（代码 {result['error'].get('code', '?')}）")
    return [line for page in result.get('fullTextAnnotation', {}).get('pages', [])
            for block in page.get('blocks', []) for paragraph in block.get('paragraphs', [])
            for line in _lines(paragraph)]
