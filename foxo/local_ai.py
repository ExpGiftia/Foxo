"""Local inference helpers, adapted for this fork from Foxo v0.8.0."""

import re

from foxo.config import LOOPBACK_HOSTS, api_origin


def is_loopback_ai(url):
    origin = api_origin(url)
    return origin is not None and origin[1] in LOOPBACK_HOSTS


def chat_model(model_id):
    return not re.search(r'embed|rerank|^bge[-/]|^nomic-embed', model_id, re.I)


class VisibleText:
    """Filter reasoning before both JSON extraction and live UI callbacks."""

    def __init__(self):
        self.pending = ''
        self.depth = 0

    def feed(self, chunk):
        data = self.pending + chunk
        self.pending = ''
        visible = []
        while data:
            before, start, tail = data.partition('<')
            if not self.depth:
                visible.append(before)
            if not start:
                break
            tag, end, rest = tail.partition('>')
            if not end and len(tag) < 64 and any(
                    word.startswith(tag.lower().strip()) for word in ('think', '/think')):
                self.pending = start + tail
                break
            if end and tag.strip().lower() in ('think', '/think'):
                self.depth = max(0, self.depth + (-1 if tag.strip().startswith('/') else 1))
                data = rest
            else:
                if not self.depth:
                    visible.append(start)
                data = tail
        return ''.join(visible)

    def finish(self):
        # A standalone less-than symbol can be part of a stat comparison.
        return self.pending if not self.depth and self.pending == '<' else ''


def visible_text(content):
    stream = VisibleText()
    return (stream.feed(content or '') + stream.finish()).strip()
