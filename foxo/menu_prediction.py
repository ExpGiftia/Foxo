"""Bounded, visual memory with optional local exact-page recall for translated menus."""

from collections import OrderedDict
from dataclasses import dataclass
from hashlib import sha256
from math import ceil, isfinite

import json
import sqlite3
import numpy as np

from foxo import translate_cache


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


def _valid_label(item):
    """A checksum alone cannot detect incomplete labels from older builds."""
    def number(value):
        return type(value) in (int, float) and isfinite(value)

    return (isinstance(item, dict)
            and all(isinstance(item[k], str) and item[k].strip()
                    for k in ('text', 'translated'))
            and isinstance(item['norm'], str)
            and isinstance(item['suppressed'], bool)
            and isinstance(item['style'], dict)
            and all(number(item[k]) for k in ('x1', 'y1', 'x2', 'y2', 'w', 'h', 'cx', 'cy'))
            and item['w'] > 0 and item['h'] > 0
            and isinstance(item['box'], list) and len(item['box']) == 4
            and all(isinstance(p, list) and len(p) == 2 and all(map(number, p))
                    for p in item['box']))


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

    def __init__(self, scope, disk_scope=None):
        self.scope = scope
        self.pages = OrderedDict()
        self.disk_scope = disk_scope
        self.epoch = translate_cache.menu_epoch()
        self._last_saved = None
        # Per-session only. A moving box must not reset the network backoff.
        self.failures = OrderedDict()
        self.retry_at = None

    def record_failures(self, attempted, missing, now):
        for text in attempted:
            count, _ = self.failures.pop(text, (0, 0))
            if text in missing:
                delay = (2, 8, 60)[min(count, 2)]
                self.failures[text] = (count + 1, now + delay)
        while len(self.failures) > 512:
            self.failures.popitem(last=False)
        # Two scheduled retries per static page. A further change or F8 can
        # unlock another attempt, without a permanent idle polling loop.
        self.retry_at = min((due for text, (count, due) in self.failures.items()
                             if text in missing and count < 3), default=None)


    def _key(self, signature):
        return sha256(self.disk_scope + b''.join(signature)).hexdigest()

    def _remember(self, signature, entries, ocr):
        self.pages[signature] = (entries, ocr)
        self.pages.move_to_end(signature)
        if len(self.pages) > MAX_PAGES:
            self.pages.popitem(last=False)

    def _recall(self, signature, shape):
        # Only a complete screen match may load persisted text. No raw frames,
        # handles, provider URLs, or unfiltered OCR output go to disk.
        try:
            payload = translate_cache.menu_read(self._key(signature), self.epoch)
            if not payload or len(payload) > 128 * 1024 or sha256(payload[32:]).digest() != payload[:32]:
                return
            labels = json.loads(payload[32:])
            if not isinstance(labels, list) or not 0 < len(labels) <= MAX_LABELS:
                return
            entries = []
            for item in labels:
                if not _valid_label(item):
                    return
                entries.append((item, _tiles(item, shape[1], shape[0])))
            # A later partial hit must re-run OCR rather than combine it with
            # missing raw detections from an earlier process.
            self._remember(signature, entries, None)
        except (sqlite3.Error, OSError, TypeError, ValueError, KeyError, OverflowError, RecursionError):
            return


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
        self._remember(signature, entries, list(ocr))
        if self.disk_scope is not None:
            try:
                data = json.dumps(labels, ensure_ascii=False, allow_nan=False,
                                  default=lambda v: v.tolist(), separators=(',', ':')).encode()
                # Animated backgrounds can produce a different fingerprint
                # every tick. Do not churn SQLite for identical visible labels.
                digest = sha256(data).digest()
                if self._last_saved != digest:
                    translate_cache.menu_write(self._key(signature), digest + data, self.epoch)
                    self._last_saved = digest
            except (sqlite3.Error, OSError, AttributeError, TypeError, ValueError):
                pass

    def predict(self, signature, shape):
        if self.disk_scope is not None:
            if self.epoch != translate_cache.menu_epoch():
                self.pages.clear()
                return None
            if signature not in self.pages:
                self._recall(signature, shape)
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
