"""翻译接口测速面板。"""

import threading
import time
from queue import Empty, SimpleQueue

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QBrush
from PySide6.QtWidgets import QWidget, QDialog, QFrame, QLabel, QVBoxLayout, QHBoxLayout

from foxo.config import config
from foxo.i18n import tr
from foxo.translation import PROVIDERS, build_ai_system_prompt, get_translate_pool, translate_ai_chunk, translate_mymemory
from foxo.ui.motion import animate_window_open
from foxo.ui.widgets import (
    AnimatedPrimaryButton, AnimatedSecondaryButton, FoxoRoundedWindowFrame,
    IconGhostButton, is_window_drag_target, ui_font,
)


def _measure(provider, text, ai, first_token, cancel, dest=None):
    dest = dest or config.get('dest_lang', 'zh-CN')
    start = time.perf_counter()
    metrics = {}
    if provider == 'ai':
        entries, error = translate_ai_chunk(
            [(0, text)], build_ai_system_prompt('ja', dest, is_batch=True), 'ja', dest,
            api_key=ai.get('api_key', ''), base_url=ai.get('base_url', ''), model=ai.get('model', ''),
            metrics_out=metrics, include_usage=True, on_first_token=first_token.put, cancel_event=cancel,
        )
        if error:
            raise RuntimeError(error)
        translated = entries.get(0)
    else:
        translated = translate_mymemory(text, 'ja', dest)
    if not translated:
        raise RuntimeError(tr('接口未返回译文'))
    metrics.setdefault('total_ms', round((time.perf_counter() - start) * 1000))
    return translated, metrics


class TranslationTestDialog(QDialog):
    """Foxo 无边框圆角翻译测试弹窗：立即打开并实时展示首字延迟 (TTFT)、Token 速度与译文"""
    DEFAULT_TEST_TEXT = '魔法攻撃力が15%上昇し、10秒間スキルクールタイムを短縮する。'

    def __init__(self, parent=None, provider='ai', text=None):
        super().__init__(parent)
        self._provider = provider or 'ai'
        self._text = text or self.DEFAULT_TEST_TEXT
        self._future = None
        self._cancel = None
        self._first_token = SimpleQueue()
        self._drag_pos = None
        self._first_show_animated = False
        self._started_at = 0.0

        self._elapsed_timer = QTimer(self)
        self._elapsed_timer.setInterval(100)
        self._elapsed_timer.timeout.connect(self._refresh_result)

        self.setWindowTitle(tr('翻译速度与效果测试'))
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setWindowModality(Qt.ApplicationModal)
        self.setFont(ui_font(10.0, QFont.Medium))

        if parent is not None and isinstance(parent, QWidget):
            try:
                anchor = parent.window() if parent.window() is not None else parent
                if parent.testAttribute(Qt.WA_DontShowOnScreen) or anchor.testAttribute(Qt.WA_DontShowOnScreen):
                    self.setAttribute(Qt.WA_DontShowOnScreen, True)
            except Exception:
                pass

        self._build_ui()

    @staticmethod
    def _format_ms(ms: int) -> str:
        val = max(0, int(ms))
        return f'{val}ms' if val < 1000 else f'{val / 1000.0:.2f}s'

    def _current_target_tag(self) -> str:
        if self._provider == 'ai':
            model = ((config.get('ai') or {}).get('model', '') or '').strip()
            return tr('模型 {name}', name=model or 'AI')
        p_name = PROVIDERS.get(self._provider, {}).get('name', self._provider)
        return tr('翻译源 {name}', name=p_name)

    def _make_metric_card(self, title_text: str, sub_text: str):
        card = QFrame()
        card.setStyleSheet(
            'QFrame { background-color: #FAF8F5; border: 1px solid #EAE6E1; border-radius: 12px; }'
        )
        lay = QVBoxLayout(card)
        lay.setContentsMargins(14, 12, 14, 12)
        lay.setSpacing(4)

        title_lbl = QLabel(title_text)
        title_lbl.setFont(ui_font(9.0, QFont.Medium))
        title_lbl.setStyleSheet('color: #78716C; background: transparent; border: none;')
        lay.addWidget(title_lbl)

        val_lbl = QLabel('--')
        val_lbl.setFont(ui_font(14.5, QFont.Bold))
        val_lbl.setStyleSheet('color: #78716C; background: transparent; border: none;')
        lay.addWidget(val_lbl)

        sub_lbl = QLabel(sub_text)
        sub_lbl.setFont(ui_font(8.5, QFont.Medium))
        sub_lbl.setStyleSheet('color: #A8A29E; background: transparent; border: none;')
        lay.addWidget(sub_lbl)

        return card, val_lbl, sub_lbl

    def _build_ui(self):
        frame = FoxoRoundedWindowFrame(shadow_margin=18, border_radius=18)
        self._frame = frame
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(frame)

        sm = frame.SHADOW_MARGIN
        cl = QVBoxLayout(frame)
        cl.setContentsMargins(sm + 20, sm + 16, sm + 20, sm + 18)
        cl.setSpacing(12)

        # 标题栏：标题 + 模型/源胶囊 + 关闭按钮
        header = QHBoxLayout()
        header.setSpacing(10)

        title_lbl = QLabel(tr('翻译速度与效果测试'))
        title_lbl.setFont(ui_font(12.0, QFont.Bold))
        title_lbl.setStyleSheet('color: #0F172A; background: transparent;')
        header.addWidget(title_lbl)

        self.target_pill = QLabel(self._current_target_tag())
        self.target_pill.setFont(ui_font(9.0, QFont.Bold))
        self.target_pill.setStyleSheet(
            'color: #B55E31; background-color: #FDF5EE; border: 1px solid #F1C6A5; '
            'border-radius: 8px; padding: 3px 10px;'
        )
        header.addWidget(self.target_pill)
        header.addStretch(1)

        close_x = IconGhostButton('close', tr('关闭'))
        close_x.clicked.connect(self.reject)
        header.addWidget(close_x)
        cl.addLayout(header)

        # 三项核心性能指标卡片：首字延迟 / Token 速度 / 总耗时
        metrics_row = QHBoxLayout()
        metrics_row.setSpacing(10)

        is_ai = self._provider == 'ai'
        c1, self.ttft_value_label, self.ttft_sub_label = self._make_metric_card(
            tr('首字延迟 (TTFT)') if is_ai else tr('响应延迟'),
            tr('首字响应') if is_ai else tr('非流式接口'),
        )
        c2, self.speed_value_label, self.speed_sub_label = self._make_metric_card(
            tr('Token 速度'),
            tr('流式输出') if is_ai else tr('非流式接口'),
        )
        c3, self.total_value_label, self.total_sub_label = self._make_metric_card(
            tr('总耗时'),
            '',
        )
        metrics_row.addWidget(c1, 1)
        metrics_row.addWidget(c2, 1)
        metrics_row.addWidget(c3, 1)
        cl.addLayout(metrics_row)

        # 实时状态行
        self.status_label = QLabel('')
        self.status_label.setFont(ui_font(9.5, QFont.Medium))
        self.status_label.setStyleSheet('color: #78716C; background: transparent;')
        self.status_label.setWordWrap(True)
        self.status_label.setTextFormat(Qt.PlainText)
        cl.addWidget(self.status_label)

        # 原文与译文预览卡
        preview = QFrame()
        preview.setStyleSheet(
            'QFrame { background-color: #FAF8F5; border: 1px solid #EAE6E1; border-radius: 12px; }'
        )
        p_lay = QVBoxLayout(preview)
        p_lay.setContentsMargins(14, 12, 14, 12)
        p_lay.setSpacing(6)

        src_hdr = QLabel(tr('原文 (日语)'))
        src_hdr.setFont(ui_font(9.0, QFont.Bold))
        src_hdr.setStyleSheet('color: #78716C; background: transparent; border: none;')
        p_lay.addWidget(src_hdr)

        self.source_label = QLabel(self._text)
        self.source_label.setFont(ui_font(10.0, QFont.Medium))
        self.source_label.setStyleSheet('color: #44403C; background: transparent; border: none;')
        self.source_label.setWordWrap(True)
        self.source_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        p_lay.addWidget(self.source_label)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet('background-color: #EFECE7; border: none;')
        p_lay.addWidget(sep)

        dst_hdr = QLabel(tr('译文 (英语)' if config.get('dest_lang') == 'en' else '译文 (简体中文)'))
        dst_hdr.setFont(ui_font(9.0, QFont.Bold))
        dst_hdr.setStyleSheet('color: #78716C; background: transparent; border: none;')
        p_lay.addWidget(dst_hdr)

        self.result_label = QLabel(tr('等待返回...'))
        self.result_label.setFont(ui_font(10.5, QFont.Bold))
        self.result_label.setStyleSheet('color: #78716C; background: transparent; border: none;')
        self.result_label.setWordWrap(True)
        self.result_label.setTextFormat(Qt.PlainText)
        self.result_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        p_lay.addWidget(self.result_label)

        cl.addWidget(preview)

        # 底部操作按钮
        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_row.addStretch(1)

        self.retest_btn = AnimatedSecondaryButton(tr('重新测试'), variant='outline', radius=10)
        self.retest_btn.setFont(ui_font(10.0, QFont.Medium))
        self.retest_btn.setFixedHeight(36)
        self.retest_btn.setMinimumWidth(100)
        self.retest_btn.clicked.connect(self.start_test)
        btn_row.addWidget(self.retest_btn)

        self.close_btn = AnimatedPrimaryButton(tr('取消'), variant='primary', radius=10)
        self.close_btn.setFont(ui_font(10.0, QFont.Bold))
        self.close_btn.setFixedHeight(36)
        self.close_btn.setMinimumWidth(96)
        self.close_btn.clicked.connect(self.reject)
        btn_row.addWidget(self.close_btn)

        cl.addLayout(btn_row)

        self.setMinimumWidth(530)
        self.adjustSize()

    def start_test(self):
        if self._future is not None:
            return
        self._cancel = threading.Event()
        self._first_token = SimpleQueue()
        self._started_at = time.perf_counter()
        self.ttft_value_label.setText('--')
        self.speed_value_label.setText('--')
        self.speed_sub_label.setText(tr('流式输出') if self._provider == 'ai' else tr('非流式接口'))
        self.total_value_label.setText('0.0s')
        self.status_label.setText(tr('正在请求翻译，等待首字响应...') if self._provider == 'ai'
                                  else tr('正在请求免费翻译接口...'))
        self.result_label.setText(tr('等待返回...'))
        self.close_btn.setText(tr('取消'))
        self.retest_btn.setEnabled(False)
        self._future = get_translate_pool().submit(
            _measure, self._provider, self._text, dict(config.get('ai') or {}), self._first_token, self._cancel, dest=config.get('dest_lang', 'zh-CN'),
        )
        self._elapsed_timer.start()

    def _refresh_result(self):
        if self._future is None:
            return
        try:
            self.ttft_value_label.setText(self._format_ms(self._first_token.get_nowait()))
        except Empty:
            pass
        elapsed_ms = round((time.perf_counter() - self._started_at) * 1000)
        self.total_value_label.setText(self._format_ms(elapsed_ms))
        if not self._future.done():
            return
        future, self._future = self._future, None
        self._elapsed_timer.stop()
        self.close_btn.setText(tr('关闭'))
        self.retest_btn.setEnabled(True)
        try:
            translated, metrics = future.result()
        except Exception as exc:
            self.status_label.setText(tr('测试失败：{err}', err=str(exc)))
            self.result_label.clear()
            return
        self.result_label.setText(translated)
        self.status_label.setText(tr('测试完成'))
        self.total_value_label.setText(self._format_ms(metrics['total_ms']))
        if metrics.get('is_stream'):
            if metrics.get('ttft_ms') is not None:
                self.ttft_value_label.setText(self._format_ms(metrics['ttft_ms']))
            if metrics.get('tokens_per_sec') is not None:
                self.speed_value_label.setText(f"{metrics['tokens_per_sec']:.1f} tok/s")
                key = '估算 ({n} tok)' if metrics.get('tokens_estimated', True) else '接口统计 ({n} tok)'
                self.speed_sub_label.setText(tr(key, n=metrics.get('output_tokens', 0)))
        else:
            self.speed_sub_label.setText(tr('非流式接口'))
            if self._provider != 'ai':
                self.ttft_value_label.setText(self._format_ms(metrics['total_ms']))

    def done(self, result):
        self._elapsed_timer.stop()
        if self._future is not None:
            self._cancel.set()
            self._future.cancel()
            self._future = None
        super().done(result)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(self.rect(), QBrush(QColor(0, 0, 0, 0)))
        p.end()

    def showEvent(self, event):
        super().showEvent(event)
        if not self._first_show_animated:
            self._first_show_animated = True
            animate_window_open(self, rise_px=8)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and is_window_drag_target(self, event.position().toPoint()):
            self._drag_pos = event.globalPosition() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self._drag_pos is not None:
            self.move((event.globalPosition() - self._drag_pos).toPoint())
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.reject()
            event.accept()
            return
        super().keyPressEvent(event)
