"""Bounded, session-only visual memory for translated menus."""

from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
from math import ceil

import numpy as np


TILE = 64
MAX_PAGES = 16
MAX_LABELS = 96


def fingerprint(image):
    """Include every pixel, including partial tiles along the bottom and right."""
    height, width = image.shape[:2]
    return tuple(
        sha256(np.ascontiguousarray(image[y:y + TILE, x:x + TILE])).digest()[:16]
        for y in range(0, height, TILE) for x in range(0, width, TILE)
    )


def _tiles(item, width, height):
    # Include a margin for strokes outside tightened OCR boxes and new suffixes.
    x1, x2 = max(0, int(item['x1']) - 12), min(width, ceil(item['x2']) + 12)
    y1, y2 = max(0, int(item['y1']) - 6), min(height, ceil(item['y2']) + 6)
    cols = ceil(width / TILE)
    return tuple(y * cols + x for y in range(y1 // TILE, ceil(y2 / TILE))
                 for x in range(x1 // TILE, ceil(x2 / TILE)))


@dataclass
class Prediction:
    labels: list
    ocr: list
    dirty: list


class MenuMemory:
    """Select a single known page, then require exact tile matches per label."""

    def __init__(self, scope):
        self.scope = scope
        self.pages = OrderedDict()

    def learn(self, signature, image, labels, ocr):
        if not labels or len(labels) > MAX_LABELS or not ocr or len(ocr) > 250:
            return
        height, width = image.shape[:2]
        entries = []
        for item in labels:
            if item.get('miss_count') or not item.get('translated'):
                return
            patch = image[max(0, int(item['y1'])):ceil(item['y2']),
                          max(0, int(item['x1'])):ceil(item['x2']), :3]
            if not patch.size or not np.any(patch != patch[0, 0]):
                return
            entries.append((dict(item), _tiles(item, width, height)))
        self.pages[signature] = (entries, list(ocr))
        self.pages.move_to_end(signature)
        if len(self.pages) > MAX_PAGES:
            self.pages.popitem(last=False)

    def predict(self, signature, shape):
        if not self.pages:
            return None
        if signature in self.pages:
            entries, ocr = self.pages[signature]
            self.pages.move_to_end(signature)
            return Prediction([dict(item) for item, _ in entries], ocr, [])

        # Prefer the page with most verified labels, breaking ties by recency.
        best = None
        for known, (entries, ocr) in reversed(self.pages.items()):
            if best and len(entries) <= len(best.labels):
                continue
            hits = [dict(item) for item, tiles in entries
                    if tiles and all(signature[i] == known[i] for i in tiles)]
            if not hits or (best and len(hits) <= len(best.labels)):
                continue
            height, width = shape[:2]
            cols = ceil(width / TILE)
            dirty = []
            for i, (a, b) in enumerate(zip(signature, known)):
                if a != b:
                    x, y = (i % cols) * TILE, (i // cols) * TILE
                    dirty.append((x, y, min(TILE, width - x), min(TILE, height - y)))
            best = Prediction(hits, ocr, dirty)
        return best
