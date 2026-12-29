"""Offline smoke test of synthetic Japanese menu OCR and final English text."""

import argparse

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from foxo import worker
from foxo.config import config
from foxo.ocr_models import get_v5_rec_path
from foxo.translation import lookup_glossary_exact

CASES = [
    ('ゲームに戻る', 'Resume Game'),
    ('装備を外す', 'Unequip'),
    ('装備強化レベル', 'Gear Enhancement Level'),
    ('装備スコア：83', 'Gear Score: 83'),
    ('スキル詳細', 'Skill Details'),
    ('通常攻撃レベル+2', 'Normal Attack Lv. +2'),
    ('キャラクター', 'Characters'),
    ('設定', 'Settings'),
    ('スタミナ 120/180', 'Stamina 120/180'),
    ('報酬を受け取る', 'Claim Rewards'),
    ('装備者の攻撃力が12%、会心率が5%上昇する。', "Increases the wearer's ATK by 12% and CRIT Rate by 5%."),
    ('星響スキル発動後、チャージ攻撃ダメージ+20%（5秒間）。',
     'After using a Star Echo Skill, Charged Attack DMG increases by 20% for 5s.'),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', required=True, choices=('ja_ui', 'ja_server'))
    args = parser.parse_args()
    config.update(ocr_rec_variant=args.model, dest_lang='en', use_directml=False)
    if not get_v5_rec_path():
        parser.error('Install the selected Japanese recognition model first.')
    image = Image.new('RGB', (1060, 708), '#202a46')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('meiryo.ttc', 26)
    for i, (label, _) in enumerate(CASES):
        draw.text((30, 12 + 56*i), label, font=font, fill='white')
    rows = worker._run_ocr_on_image(np.asarray(image), 'ja', 'window',
                                    use_multi_scale=config.get('enable_multi_scale', True))[0]
    texts = [row[1] for row in sorted(rows, key=lambda row: min(p[1] for p in row[0]))]
    raw = matched = 0
    for (source, target), text in zip(CASES, texts):
        raw += text.replace(' ', '') == source.replace(' ', '')
        result = lookup_glossary_exact(text, dest='en')
        if result == target:
            matched += 1
        else:
            print('Mismatch:', source, text, result)
    print(f'{args.model}: {len(texts)} rows, OCR {raw}/{len(CASES)}, English {matched}/{len(CASES)}')
    return int(len(texts) != len(CASES) or matched != len(CASES))


if __name__ == '__main__':
    raise SystemExit(main())
