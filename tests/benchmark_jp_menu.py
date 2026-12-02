"""Benchmark Japanese menu labels without capturing the desktop."""

import argparse
import os
import statistics
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from foxo import ocr_cloud, worker
from foxo.config import config
from foxo.ocr_models import get_v5_rec_path, selected_v5_variant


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
    parser.add_argument('--model', choices=('ja_ui', 'server'), default=selected_v5_variant())
    parser.add_argument('--cpu', action='store_true', help='Disable DirectML for this benchmark only.')
    args = parser.parse_args()
    config['ocr_rec_variant'] = args.model
    if args.cpu:
        config['use_directml'] = False
    key = os.environ.get('GOOGLE_VISION_API_KEY', '').strip()
    if args.cloud and not key:
        parser.error('--cloud requires GOOGLE_VISION_API_KEY')
    img = sample_menu()
    label = 'PP-OCRv6 medium JA' if args.model == 'ja_ui' else 'PP-OCRv5 server'
    if get_v5_rec_path():
        measure(f'{label}', lambda: worker._run_ocr_on_image(
            img, 'ja', 'window', use_multi_scale=config.get('enable_multi_scale', True))[0], 5)
        print('Recognition provider:', worker.recognition_provider(worker._get_ocr()))
    else:
        print(f'{label}: model unavailable')
        if not args.cloud:
            return 1
    if args.cloud:
        measure('Google Vision', lambda: ocr_cloud.recognize(img, 'ja', key), 1)


if __name__ == '__main__':
    raise SystemExit(main())
