"""Benchmark Japanese menu labels without capturing the desktop."""

import argparse
import os
import statistics
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from foxo import ocr_cloud, ocr_winrt, worker
from foxo.config import config
from foxo.ocr_models import get_v5_rec_path


LABELS = ('ゲームに戻る', 'キャラクター', '設定', 'スタミナ 120/180', '報酬を受け取る')


def sample_menu():
    menu = Image.new('RGB', (640, 320), '#202a46')
    draw = ImageDraw.Draw(menu)
    for i, (label, size) in enumerate(zip(LABELS, (28, 24, 18, 20, 18))):
        draw.text((26, 10 + 58 * i), label, font=ImageFont.truetype('meiryo.ttc', size),
                  fill='white', stroke_width=1, stroke_fill='#101728')
    return np.asarray(menu)


def measure(name, recognize, repeats):
    times = []
    for _ in range(repeats):
        start = time.perf_counter()
        rows = recognize()
        times.append(round((time.perf_counter() - start) * 1000))
    texts = [row[1].replace(' ', '') for row in rows]
    matches = sum(label.replace(' ', '') in texts for label in LABELS)
    print(f'{name}: {matches}/{len(LABELS)} labels, first {times[0]} ms', end='')
    if len(times) > 1:
        print(f', warm median {statistics.median(times[1:]):.0f} ms', end='')
    print()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cloud', action='store_true', help='Send the synthetic menu to Google Vision once.')
    args = parser.parse_args()
    key = os.environ.get('GOOGLE_VISION_API_KEY', '').strip()
    if args.cloud and not key:
        parser.error('--cloud requires GOOGLE_VISION_API_KEY')
    img = sample_menu()
    for engine, available in [('winrt', ocr_winrt.has_language('ja')), ('rapidocr_v5', get_v5_rec_path())]:
        if not available:
            print(f'{engine}: unavailable')
            continue
        config['ocr_engine'] = engine
        measure(engine, lambda: worker._run_ocr_on_image(
            img, 'ja', 'window', use_multi_scale=config.get('enable_multi_scale', True))[0], 5)
    if args.cloud:
        measure('Google Vision', lambda: ocr_cloud.recognize(img, 'ja', key), 1)


if __name__ == '__main__':
    main()
