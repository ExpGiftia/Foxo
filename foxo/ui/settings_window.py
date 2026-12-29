"""设置窗口 - 主页三模式 + 左导航设置面板"""

import os
import time
import threading

from foxo.ui.theme import tcol
from PySide6.QtCore import (
    Qt, QTimer, QRect, QPropertyAnimation, QParallelAnimationGroup,
    QVariantAnimation, QEasingCurve, Signal, QThread,
)
from PySide6.QtGui import (
    QFont, QColor, QPainter, QPen, QBrush, QPixmap, QIcon, QLinearGradient,
)
from PySide6.QtWidgets import (
    QWidget, QLabel, QVBoxLayout, QPushButton, QComboBox, QHBoxLayout,
    QSystemTrayIcon, QFrame, QRadioButton, QButtonGroup,
    QInputDialog, QMessageBox, QLineEdit, QDialog,
    QGridLayout, QCheckBox, QSlider, QScrollArea, QSizePolicy,
    QGraphicsOpacityEffect, QCompleter, QLayout,
    QTableWidget, QTableWidgetItem, QHeaderView, QAbstractItemView,
)

from foxo import __version__
from foxo.local_ai import is_loopback_ai
from foxo.config import (
    config, save_config, DEFAULT_CONFIG, AI_PRESETS, PROJECT_ROOT,
    AUTHOR_NAME, api_origin, backup_api_error,
)
from foxo.ocr_baidu import BaiduRelay
from foxo.ocr_catalog import RECOGNIZERS
from foxo.ocr_models import (directml_requested, download_v5_rec_model, get_v5_rec_path,
                             is_directml_available, model_unavailable_message, selected_v5_variant)
from foxo.i18n import tr
from foxo.translation import (
    PROVIDERS, translate_pool, fetch_ai_models,
    clear_translation_memory, warmup_ai_connection,
)
from foxo.capture import (
    enum_visible_windows, capture_fullscreen,
    get_window_rect, get_window_process_id, is_window_valid, window_obscured, frame_hash, frame_hash_distance,
    frame_hash_local_distance,
)
from foxo.logo import load_logo_icon, load_logo_icon_tight
from foxo.hotkey import GlobalHotkeyManager

# 黄金级引擎与 OCR 后端可用性检测（仅用于设置页显示状态与全屏 DXGI 预检）
try:
    from foxo.dxgi_capture import (
        is_available as _dxgi_is_available,
        capture_fullscreen_dxgi as _capture_fullscreen_dxgi,
    )
    _DXGI_AVAILABLE = _dxgi_is_available()
except ImportError:
    _DXGI_AVAILABLE = False
    _capture_fullscreen_dxgi = None
try:
    from foxo.translate_cache import get_batch as _cache_get_batch  # noqa: F401
    _CACHE_AVAILABLE = True
except ImportError:
    _CACHE_AVAILABLE = False
try:
    from foxo.ocr_advanced import multi_scale_ocr  # noqa: F401
    _ADV_OCR_AVAILABLE = True
except ImportError:
    _ADV_OCR_AVAILABLE = False

_DIRECTML_AVAILABLE = is_directml_available()

# ============================================================
# 对话框辅助：修复 WA_TranslucentBackground 主窗口弹出黑窗问题
# ============================================================
# 根因：主窗口设置了 WA_TranslucentBackground，导致其子 QMessageBox /
# QInputDialog 在 Windows DWM 中被当作透明窗口渲染 → 显示为黑色。
# 解决：对话框仍挂在父窗口下（保持模态 & 置顶），但通过强制清除透明
#       属性 + 应用不透明背景样式来覆盖继承的透明渲染。

_DIALOG_QSS = """
QMessageBox, QInputDialog, QDialog {
    background-color: #FFFFFF;
    border: 1px solid #EAE6E1;
    border-radius: 12px;
}
QLabel { color: #0F172A; }
QPushButton {
    background-color: #F8F6F3;
    border: 1px solid #DDD7D0;
    border-radius: 8px;
    padding: 6px 18px;
    color: #0F172A;
    min-width: 70px;
}
QPushButton:hover { background-color: #F2EFEA; border-color: #C8C0B7; }
QPushButton:pressed { background-color: #EAE6E1; }
QComboBox {
    background: #FFFFFF;
    border: 1px solid #DDD7D0;
    border-radius: 8px;
    padding: 6px 10px;
    color: #0F172A;
}
QComboBox::drop-down { border: none; width: 22px; }
QComboBox QAbstractItemView {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #DDD7D0;
    selection-background-color: #FDF5EE;
    selection-color: #B55E31;
    outline: 0;
}
QLineEdit {
    background: #FFFFFF;
    border: 1px solid #DDD7D0;
    border-radius: 8px;
    padding: 6px 10px;
    color: #0F172A;
}
QLineEdit:focus { border: 1.5px solid #DC7B45; }
QListWidget {
    background-color: #FFFFFF;
    color: #0F172A;
    border: 1px solid #EAE6E1;
    border-radius: 10px;
    padding: 4px;
    outline: 0;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 7px;
    color: #0F172A;
}
QListWidget::item:hover {
    background-color: #F8F6F3;
}
QListWidget::item:selected {
    background-color: #FDF5EE;
    color: #B55E31;
    font-weight: bold;
}
"""


def _center_dialog_on_parent(dlg, parent):
    """将对话框居中到父窗口屏幕位置"""
    if parent is None:
        return
    try:
        pw = parent.frameGeometry()
        cx = pw.center().x()
        cy = pw.center().y()
        cw = dlg.sizeHint()
        dlg.move(cx - cw.width() // 2, cy - cw.height() // 2)
    except Exception:
        pass


def _force_opaque_topmost(dlg):
    """强制对话框：独立顶层 + 不透明背景 + 显示前置

    根因 1：主窗口设置了 WA_TranslucentBackground，在 Windows DWM 下
    子窗口无法真正脱离透明渲染，必须让对话框成为独立顶层窗口。
    根因 2：主窗口设置了 WindowStaysOnTopHint，对话框必须同样设置
    该标志，否则会被主窗口遮挡而看不见，导致“弹窗失效 / 主窗口卡死”
    （ApplicationModal 阻塞了事件循环，但对话框被遮住无法操作）。
    必须在 show() / exec() 之前调用 setWindowFlags，避免运行中改
    flags 触发原生窗口重建导致闪烁或崩溃。
    注意：PySide6 中 QPalette 的枚举属性名变为小写（QPalette.Window →
    QPalette.window），直接用 setStyleSheet 设置背景即可，无需 QPalette。
    """
    # 关键：在 show() 之前设置 flags（包含置顶），避免运行中改 flags
    dlg.setWindowFlags(dlg.windowFlags() | Qt.WindowStaysOnTopHint | Qt.Window)
    dlg.setAttribute(Qt.WA_TranslucentBackground, False)
    dlg.setAttribute(Qt.WA_NoSystemBackground, False)
    dlg.setAutoFillBackground(True)
    # 不透明背景通过 QSS 控制，避免 PySide6/PyQt5 间 QPalette 枚举名差异
    dlg.setStyleSheet(_DIALOG_QSS)
    for combo in dlg.findChildren(QComboBox):
        style_combobox_popup(combo)
    # 设为应用模态，阻塞主窗口直到对话框关闭
    dlg.setWindowModality(Qt.ApplicationModal)


def _show_message_box(parent, icon, title, text, buttons=QMessageBox.Ok, default=QMessageBox.Ok):
    """统一弹出 Foxo 无边框圆角消息框（保持 QMessageBox 签名与返回值兼容）"""
    from foxo.ui.widgets import show_foxo_message_box
    return show_foxo_message_box(parent, icon, title, text, buttons=buttons, default=default)


def _show_input_dialog(parent, title, label, items=None, default=0, editable=False):
    """包装 QInputDialog：独立顶层窗口 + 置顶 + 不透明背景"""
    dlg = QInputDialog(parent=None)
    dlg.setWindowTitle(title)
    dlg.setLabelText(label)
    if items is not None:
        dlg.setComboBoxItems(items)
        # 关键：让 ComboBox 不可编辑（与 editable 参数语义一致）
        # PySide6 中 setComboBoxItems 默认会让 ComboBox 可编辑，需显式关闭
        dlg.setComboBoxEditable(editable)
        if items and 0 <= default < len(items):
            dlg.setTextValue(items[default])
    _force_opaque_topmost(dlg)
    _center_dialog_on_parent(dlg, parent)
    result = dlg.exec()
    return dlg.textValue(), result == QDialog.Accepted


from foxo.worker import (TranslationWorker, reset_dedup_state, reset_ocr_engine,
                         get_stable_text_frames, menu_text_changed, reconcile_menu_overlay, invalidate_visible_menu, menu_retry_due)
from foxo.ui.overlay import TranslationOverlay
from foxo.ui.region_selector import RegionSelector
from foxo.ui.game_dict_dialog import GameDictDialog
from foxo.ui.translation_test_dialog import TranslationTestDialog
from foxo.ui.widgets import (
    AnimatedToggleSwitch,
    AnimatedModeCard,
    AnimatedNavButton,
    AnimatedPrimaryButton,
    AnimatedSecondaryButton,
    AnimatedSegmentedControl,
    AnimatedCollapsibleBar,
    AnimatedSettingCard,
    PulseStatusDot,
    IconGhostButton,
    NoWheelSlider,
    NoWheelComboBox,
    FoxoTrayMenu,
    FoxoRoundedWindowFrame,
    RoundedTableFrame,
    FOXO_INPUT_QSS,
    FOXO_TABLE_QSS,
    is_window_drag_target,
    build_foxo_title_bar,
    show_foxo_message_box,
    style_combobox_popup,
    ui_font,

    mono_font,
)
from foxo.ui.motion import (
    attach_smooth_scroll,
    FloatingNavIndicator,
    CascadeEntranceController,
    animate_window_open,
    animate_window_hide,
    animate_widget_fade_in,
    current_motion_profile,
    make_ease_out,
    get_motion_level,
    set_motion_level,
)


# ============================================================
# 品牌配置
# ============================================================

_PROVIDER_COLORS = {
    'ai':           '#10A37F',
    'baidu':       '#2932E1',
    'youdao':      '#E8380D',
    'deepl':       '#0F2B46',
    'google_free': '#4285F4',
    'mymemory':    '#7B1FA2',
}
_PROVIDER_SHORT = {
    'ai':           'AI',
    'baidu':       'du',
    'youdao':      'yd',
    'deepl':       'D',
    'google_free': 'G',
    'mymemory':    'M',
}


# ============================================================
# 自定义圆角带阴影容器：复用 FoxoRoundedWindowFrame
# ============================================================

_RoundedShadowFrame = FoxoRoundedWindowFrame


# ============================================================
# 图标绘制
# ============================================================

def _load_provider_icon(provider_key, size=40):
    """优先从 assets/providers/ 加载图标，回退到代码绘制

    支持的图标格式：.png / .jpg / .jpeg / .ico / .svg
    命名规则：{provider_key}.png，如 baidu.png, deepl.png, ai.png
    """
    providers_dir = os.path.join(PROJECT_ROOT, 'assets', 'providers')
    for ext in ('.png', '.jpg', '.jpeg', '.ico'):
        p = os.path.join(providers_dir, f'{provider_key}{ext}')
        if os.path.exists(p):
            pm = QPixmap(p)
            if not pm.isNull():
                return QIcon(pm.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    # 回退：代码绘制彩色圆形 + 缩写
    color = QColor(_PROVIDER_COLORS.get(provider_key, '#DC7B45'))
    text = _PROVIDER_SHORT.get(provider_key, '?')
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    p.setBrush(QBrush(color))
    p.setPen(Qt.NoPen)
    p.drawEllipse(0, 0, size, size)
    p.setPen(QPen(QColor('white')))
    font = ui_font(max(10, int(size * 0.4)), QFont.Bold)
    p.setFont(font)
    p.drawText(pix.rect(), Qt.AlignCenter, text)
    p.end()
    return QIcon(pix)


def _make_mode_icon(mode, size=56, color='#DC7B45'):
    """绘制三模式图标，color 控制图标主色"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)

    c = QColor(color)
    pen = QPen(c, max(2, int(size * 0.05)))
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    m = int(size * 0.22)
    iw = size - 2 * m

    if mode == 'fullscreen':
        h = int(iw * 0.6)
        p.drawRoundedRect(m, m, iw, h, 3, 3)
        # 底部两个小支架
        p.setBrush(QBrush(c))
        leg_w = max(2, int(size * 0.06))
        leg_h = max(2, int(size * 0.05))
        cx = m + iw // 2
        p.drawRect(cx - leg_w - 1, m + h + 1, leg_w, leg_h)
        p.drawRect(cx + 1, m + h + 1, leg_w, leg_h)
    elif mode == 'window':
        p.drawRoundedRect(m, m, iw, iw, 3, 3)
        p.setBrush(QBrush(c))
        p.drawRect(m, m, iw, max(3, int(size * 0.1)))
    else:
        dash = QPen(c, max(1.5, size * 0.035), Qt.DashLine)
        p.setPen(dash)
        p.drawRect(m, m, iw, iw)
        p.setPen(pen)
        c2 = max(3, int(size * 0.06))
        lines = [
            (m, m, m + c2, m), (m, m, m, m + c2),
            (m + iw, m, m + iw - c2, m), (m + iw, m, m + iw, m + c2),
            (m, m + iw, m + c2, m + iw), (m, m + iw, m, m + iw - c2),
            (m + iw, m + iw, m + iw - c2, m + iw), (m + iw, m + iw, m + iw, m + iw - c2),
        ]
        for x1, y1, x2, y2 in lines:
            p.drawLine(x1, y1, x2, y2)
    p.end()
    return QIcon(pix)


def _make_gear_icon(size=20):
    """绘制简洁齿轮图标"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    cx, cy = size / 2, size / 2
    outer_r = size * 0.42
    inner_r = size * 0.22
    pen = QPen(QColor('#888'), max(1.5, size * 0.08))
    p.setPen(pen)
    p.drawEllipse(int(cx - outer_r), int(cy - outer_r), int(outer_r * 2), int(outer_r * 2))
    p.drawEllipse(int(cx - inner_r), int(cy - inner_r), int(inner_r * 2), int(inner_r * 2))
    for i, (dx, dy) in enumerate([
        (outer_r - 1, -2), (outer_r - 1, 2),
        (-2, outer_r - 1), (2, outer_r - 1),
        (-outer_r + 1, -2), (-outer_r + 1, 2),
        (-2, -outer_r + 1), (2, -outer_r + 1),
    ]):
        x1 = int(cx + dx)
        y1 = int(cy + dy)
        if i % 2 == 0:
            x2 = x1 + 3 if dx > 0 else x1 - 3 if dx < 0 else x1
            y2 = y1
        else:
            x2 = x1
            y2 = y1 + 3 if dy > 0 else y1 - 3 if dy < 0 else y1
        p.drawLine(x1, y1, x2, y2)
    p.end()
    return QIcon(pix)


def _draw_nav_icon(icon_type, size=22, color='#6b7785'):
    """绘制左侧导航图标，color 控制图标主色"""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing, True)
    c = QColor(color)
    pen = QPen(c, 2)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)

    if icon_type == 'provider':
        # 翻译源：语言翻译图标
        p.drawRoundedRect(1, 2, 14, 11, 2, 2)
        p.setBrush(QBrush(c))
        p.setPen(Qt.NoPen)
        p.drawRect(4, 5, 2, 5)
        p.drawRect(10, 7, 2, 5)
        p.setBrush(Qt.NoBrush)
        p.setPen(QPen(c, 2))
        # 箭头
        p.drawLine(14, 4, 18, 4)
        p.drawLine(16, 2, 18, 4)
        p.drawLine(16, 6, 18, 4)
    elif icon_type == 'perf':
        # 性能：仪表盘
        cx, cy = size / 2, size - 4
        r = 7
        p.drawArc(int(cx - r), int(cy - r - 2), int(r * 2), int(r * 2), 200 * 16, 140 * 16)
        p.setBrush(QBrush(c))
        p.setPen(Qt.NoPen)
        p.drawEllipse(int(cx - 1.5), int(cy - r - 4), 3, 3)
    elif icon_type == 'ui':
        # 界面：窗口
        light_c = QColor(color)
        light_c.setAlpha(60)
        p.setBrush(QBrush(light_c))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(2, 2, 18, 16, 3, 3)
        p.setBrush(QBrush(c))
        p.drawEllipse(4, 5, 2, 2)
        p.drawEllipse(7, 5, 2, 2)
        p.drawEllipse(10, 5, 2, 2)
        p.setBrush(Qt.NoBrush)
        sep_c = QColor(color)
        sep_c.setAlpha(80)
        p.setPen(QPen(sep_c, 1))
        p.drawLine(2, 9, 20, 9)

    p.end()
    return QIcon(pix)


# ============================================================
# 模式卡片
# ============================================================

class ModeCard(QFrame):
    clicked = Signal(str)

    def __init__(self, mode_key, title, desc, parent=None):
        super().__init__(parent)
        self.mode_key = mode_key
        self._selected = False
        self.setObjectName(f'modeCard_{mode_key}')
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(140)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 10)
        layout.setSpacing(5)
        layout.setAlignment(Qt.AlignHCenter | Qt.AlignTop)

        # 顶部图标胶囊（更大，让细节清晰）
        self.icon_wrap = QFrame()
        self.icon_wrap.setObjectName(f'iconWrap_{mode_key}')
        self.icon_wrap.setFixedSize(64, 64)
        icon_wrap_lay = QVBoxLayout(self.icon_wrap)
        icon_wrap_lay.setContentsMargins(0, 0, 0, 0)
        icon_wrap_lay.setAlignment(Qt.AlignCenter)
        self._icon_white = _make_mode_icon(mode_key, 52, color='#ffffff')
        self._icon_blue = _make_mode_icon(mode_key, 52, color='#DC7B45')
        self.icon_label = QLabel()
        self.icon_label.setAlignment(Qt.AlignCenter)
        icon_wrap_lay.addWidget(self.icon_label)
        layout.addWidget(self.icon_wrap, 0, Qt.AlignCenter)

        title_l = QLabel(title)
        title_l.setFont(ui_font(11.5, QFont.Bold))
        title_l.setAlignment(Qt.AlignCenter)
        layout.addWidget(title_l)

        desc_l = QLabel(desc)
        desc_l.setFont(ui_font(9.5, QFont.Medium))
        desc_l.setStyleSheet('color: #78716C;')
        desc_l.setAlignment(Qt.AlignCenter)
        layout.addWidget(desc_l)

        self._update_style()

    def set_selected(self, selected):
        self._selected = selected
        self._update_style()

    def _update_style(self):
        key = self.mode_key
        obj = self.objectName()
        if self._selected:
            self.setStyleSheet(f'''
                ModeCard#{obj} {{
                    background: qlineargradient(x1:0, y1:0, x2:0, y2:1,
                        stop:0 #FFFAF5, stop:1 #FDF5EE);
                    border: 2px solid #DC7B45;
                    border-radius: 16px;
                }}
                ModeCard#{obj} > QLabel {{ background: transparent; color: #0F172A; }}
                ModeCard#{obj} QFrame#iconWrap_{key} {{
                    background: #DC7B45;
                    border-radius: 16px;
                }}
                ModeCard#{obj} QFrame#iconWrap_{key} QLabel {{ background: transparent; }}
            ''')
            self.icon_label.setPixmap(self._icon_white.pixmap(52, 52))
        else:
            self.setStyleSheet(f'''
                ModeCard#{obj} {{
                    background: #ffffff;
                    border: 1.5px solid #EAE6E1;
                    border-radius: 16px;
                }}
                ModeCard#{obj}:hover {{
                    background: #F8F6F3;
                    border: 1.5px solid #F1C6A5;
                }}
                ModeCard#{obj} > QLabel {{ background: transparent; color: #0F172A; }}
                ModeCard#{obj} QFrame#iconWrap_{key} {{
                    background: #F2EFEA;
                    border-radius: 16px;
                }}
                ModeCard#{obj} QFrame#iconWrap_{key} QLabel {{ background: transparent; }}
            ''')
            self.icon_label.setPixmap(self._icon_blue.pixmap(52, 52))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit(self.mode_key)
            event.accept()
        super().mousePressEvent(event)


# ============================================================
# 设置面板（左导航）
# ============================================================

class NavButton(QFrame):
    clicked = Signal()

    def __init__(self, icon_type, text, parent=None):
        super().__init__(parent)
        self._selected = False
        self._icon_type = icon_type
        self.setCursor(Qt.PointingHandCursor)
        self.setFixedHeight(42)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.setSpacing(0)

        # 选中态左边条
        self.indicator = QFrame()
        self.indicator.setFixedWidth(3)
        self.indicator.setStyleSheet('background: #DC7B45; border-radius: 2px;')
        self.indicator.hide()
        lay.addWidget(self.indicator)

        # 内容器
        inner = QHBoxLayout()
        inner.setContentsMargins(10, 6, 14, 6)
        inner.setSpacing(10)

        self.icon_lbl = QLabel()
        self.icon_lbl.setFixedSize(22, 22)
        self._icon_gray = _draw_nav_icon(icon_type, 22, color='#78716C')
        self._icon_blue = _draw_nav_icon(icon_type, 22, color='#B55E31')
        self.icon_lbl.setPixmap(self._icon_gray.pixmap(22, 22))
        inner.addWidget(self.icon_lbl)
        self.text_lbl = QLabel(text)
        self.text_lbl.setFont(ui_font(10, QFont.Medium))
        inner.addWidget(self.text_lbl)
        inner.addStretch()

        lay.addLayout(inner, 1)

        self._update_style()

    def set_selected(self, selected):
        self._selected = selected
        self._update_style()

    def _update_style(self):
        if self._selected:
            self.indicator.show()
            self.setStyleSheet('''
                NavButton {
                    background: #FDF5EE;
                    border: none;
                    border-radius: 10px;
                }
                NavButton > QLabel { background: transparent; color: #B55E31; }
            ''')
            self.text_lbl.setFont(ui_font(10, QFont.Bold))
            self.icon_lbl.setPixmap(self._icon_blue.pixmap(22, 22))
        else:
            self.indicator.hide()
            self.setStyleSheet('''
                NavButton {
                    background: transparent;
                    border: none;
                    border-radius: 10px;
                }
                NavButton:hover {
                    background: #F2EFEA;
                }
                NavButton > QLabel { background: transparent; color: #78716C; }
            ''')
            self.text_lbl.setFont(ui_font(10, QFont.Medium))
            self.icon_lbl.setPixmap(self._icon_gray.pixmap(22, 22))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
            event.accept()
        super().mousePressEvent(event)


class _ModelFetchThread(QThread):
    """后台线程拉取 OpenAI 兼容接口的官方模型列表，避免阻塞 Qt 主线程"""
    fetched = Signal(list, str)

    def __init__(self, base_url, api_key='', parent=None):
        super().__init__(parent)
        self._base_url = base_url
        self._api_key = api_key

    def run(self):
        models, err = fetch_ai_models(self._base_url, self._api_key,
                                      timeout=3 if is_loopback_ai(self._base_url) else 10)
        self.fetched.emit(models, err)


def _is_thread_running(thread) -> bool:
    """安全检查 QThread 运行状态，规避 C++ 对象已销毁时的 RuntimeError"""
    if thread is None:
        return False
    try:
        return bool(thread.isRunning())
    except RuntimeError:
        return False


class _OcrModelDownloadThread(QThread):
    """后台线程流式下载所选的识别模型，避免阻塞 Qt 主线程"""
    progress = Signal(int, int)
    finished_ok = Signal(str)
    failed = Signal(str)

    def __init__(self, variant, parent=None):
        super().__init__(parent)
        self.variant = variant
        self._cancel_event = threading.Event()

    def cancel(self):
        self._cancel_event.set()

    def run(self):
        try:
            onnx_path = download_v5_rec_model(progress_cb=self.progress.emit, cancel_event=self._cancel_event,
                                              variant=self.variant)
            self.finished_ok.emit(str(onnx_path))
        except Exception:
            self.failed.emit(tr('请检查网络、模型校验或目录写入权限'))


class SettingsPanel(QFrame):
    target_changed = Signal(str)
    translation_running = False
    update_requested = Signal()

    def __init__(self, parent=None, on_back=None, logo_icon=None):
        super().__init__(parent)
        self._on_back_callback = on_back
        self._logo_icon = logo_icon
        self.update_cdk = ''
        self.cloud_ocr_key = ''
        self.baidu_relay_token = ''
        self._model_fetch_thread = None
        self._model_fetch_token = 0
        self._retiring_threads = set()
        self._test_dialog = None
        self._ocr_model_download_thread = None
        self._ocr_model_status_label = None
        self._ocr_model_btn = None
        self._ocr_model_selector = None
        self.setObjectName('settingsPanel')
        # 与主窗口同样的无残影配置：避免 Windows 下透明窗口背景与 QSS 渐变合成残影
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setFont(ui_font(10.0, QFont.Medium))
        self.setStyleSheet('''
            QFrame#settingsPanel QLabel { background: transparent; }
            QFrame#settingsPanel QComboBox {
                padding: 7px 30px 7px 12px; border: 1px solid #DDD7D0; border-radius: 10px;
                background: #FFFFFF; color: #0F172A; font-size: 10pt;
            }
            QFrame#settingsPanel QComboBox:hover { border-color: #C8C0B7; background: #FDFCFB; }
            QFrame#settingsPanel QComboBox:focus { border: 1.5px solid #DC7B45; background: #FFFFFF; }
            QFrame#settingsPanel QComboBox QLineEdit {
                padding: 0px; border: none; border-radius: 0px;
                background: transparent; color: #0F172A; font-size: 10pt;
            }
            QFrame#settingsPanel QComboBox QLineEdit:focus { border: none; background: transparent; }
            QFrame#settingsPanel QComboBox::drop-down { border: none; width: 26px; background: transparent; }
            QFrame#settingsPanel QComboBox::down-arrow {
                image: none; border: none; width: 0px; height: 0px;
            }
            QFrame#settingsPanel QComboBox QAbstractItemView {
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #DDD7D0;
                padding: 4px;
                selection-background-color: #FDF5EE;
                selection-color: #B55E31;
                outline: 0;
            }
            QFrame#settingsPanel QComboBox QAbstractItemView QWidget {
                background-color: #FFFFFF;
                color: #0F172A;
            }
            QFrame#settingsPanel QLineEdit {
                padding: 8px 12px; border: 1px solid #DDD7D0; border-radius: 10px;
                background: #FFFFFF; color: #0F172A; font-size: 10pt;
            }
            QFrame#settingsPanel QLineEdit:focus { border: 1.5px solid #DC7B45; background: #FFFFFF; }
            QFrame#settingsPanel QCheckBox { color: #44403C; spacing: 8px; font-size: 10pt; }
            QFrame#settingsPanel QCheckBox::indicator {
                width: 17px; height: 17px; border-radius: 5px;
                border: 1.5px solid #DDD7D0; background: #FFFFFF;
            }
            QFrame#settingsPanel QCheckBox::indicator:checked {
                border-color: #DC7B45; background: #DC7B45;
            }
            QFrame#settingsPanel QCheckBox::indicator:hover {
                border-color: #DC7B45;
            }
            QFrame#settingsPanel QRadioButton { color: #44403C; spacing: 7px; }
            QFrame#settingsPanel QRadioButton::indicator {
                width: 14px; height: 14px; border-radius: 9px;
                border: 2px solid #DDD7D0; background: #FFFFFF;
            }
            QFrame#settingsPanel QRadioButton::indicator:hover {
                border-color: #DC7B45;
            }
            QFrame#settingsPanel QRadioButton::indicator:checked {
                width: 8px; height: 8px; border-radius: 9px;
                border: 5px solid #DC7B45; background: #FFFFFF;
            }
            QFrame#settingsPanel QPushButton#cardBtn {
                background: #FFFFFF; border: 1px solid #EAE6E1;
                border-radius: 12px; padding: 14px 16px;
            }
            QFrame#settingsPanel QPushButton#cardBtn:hover {
                border-color: #F1C6A5; background: #FDFCFB;
            }
        ''')

        self._provider_btns = {}
        self._nav_buttons = {}
        self._nav_indicator = None
        self._nav_frame = None
        self._scroll_ctrl = None
        self._cascade = CascadeEntranceController(self)
        self._cache_size_label = None
        self._clear_cache_btn = None
        self._current_tab = 'provider'
        self._settings_mode = config.get('settings_mode', 'simple')
        if self._settings_mode not in ('simple', 'pro'):
            self._settings_mode = 'simple'
        self.current_provider = config.get('translation_source', 'ai')
        if self.current_provider not in ('ai', 'mymemory'):
            self.current_provider = 'ai'

        self._build_ui()

    def showEvent(self, event):
        super().showEvent(event)
        if self._current_tab == 'perf':
            self._refresh_cache_stats()
        if self._nav_indicator is not None:
            self._nav_indicator.sync_immediate()

    def paintEvent(self, event):
        """SettingsPanel 的 paintEvent：清透明 + 手动绘制圆角渐变背景。"""
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing, True)
        # Step 1: 清透明
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(self.rect(), QBrush(QColor(0, 0, 0, 0)))
        p.setCompositionMode(QPainter.CompositionMode_SourceOver)
        # Step 2: 温润暖瓷白圆角背景（与主面板严丝合缝）
        lg = QLinearGradient(0, 0, 0, self.height())
        lg.setColorAt(0.0, QColor('#FFFFFF'))
        lg.setColorAt(0.5, tcol('#FDFCFB'))
        lg.setColorAt(1.0, tcol('#F6F3EF'))
        p.setBrush(QBrush(lg))
        p.setPen(QPen(QColor(120, 113, 108, 36), 1))
        p.drawRoundedRect(self.rect().adjusted(0, 0, -1, -1), 22, 22)
        p.end()

    def _build_ui(self):
        main_hbox = QHBoxLayout(self)
        main_hbox.setContentsMargins(1, 1, 1, 1)
        main_hbox.setSpacing(0)

        # ============== 左侧导航 ==============
        nav_frame = QFrame()
        nav_frame.setObjectName('navFrame')
        nav_frame.setFixedWidth(168)
        nav_frame.setStyleSheet('''
            QFrame#navFrame {
                background: #FCFBF9;
                border-top-left-radius: 21px;
                border-bottom-left-radius: 21px;
                border-right: 1px solid #EAE6E1;
            }
        ''')
        self._nav_frame = nav_frame
        self._nav_indicator = FloatingNavIndicator(nav_frame)

        nav_lay = QVBoxLayout(nav_frame)
        self._nav_layout = nav_lay
        nav_lay.setContentsMargins(14, 18, 14, 18)
        nav_lay.setSpacing(6)

        # 返回按钮
        back_btn = AnimatedSecondaryButton(tr('← 返回'), variant='ghost', radius=8)
        back_btn.setFont(ui_font(10.0, QFont.Bold))
        back_btn.setFixedHeight(34)
        back_btn.clicked.connect(lambda: self._on_back_callback() if self._on_back_callback else self.hide())
        nav_lay.addWidget(back_btn)

        nav_lay.addSpacing(8)

        # 品牌行
        nav_brand_row = QHBoxLayout()
        nav_brand_row.setContentsMargins(6, 0, 4, 0)
        nav_brand_row.setSpacing(8)
        nav_logo_lbl = QLabel()
        nav_logo_lbl.setPixmap(self._logo_icon.pixmap(28, 28))
        nav_logo_lbl.setAlignment(Qt.AlignCenter)
        nav_logo_lbl.setStyleSheet('background: transparent;')
        nav_brand_row.addWidget(nav_logo_lbl)
        nl_txt = QLabel(tr('Foxo'))
        nl_txt.setToolTip(f'Foxo v{__version__} · {AUTHOR_NAME}')
        nl_txt.setFont(ui_font(13.0, QFont.Bold))
        nl_txt.setStyleSheet('color: #0F172A; background: transparent;')
        nav_brand_row.addWidget(nl_txt)
        nav_brand_row.addStretch()
        nav_lay.addLayout(nav_brand_row)

        nav_lay.addSpacing(10)

        # 导航项（AnimatedNavButton 60fps 动效 + 浮动滑行背景指示器）
        for key, text in [
            ('provider', tr('翻译源')),
            ('ui', tr('界面')),
            ('perf', tr('性能')),
            ('update', tr('软件更新')),
        ]:
            btn = AnimatedNavButton(key, text)
            btn.set_external_indicator(True)
            btn.clicked.connect(lambda k=key: self._switch_tab(k))
            self._nav_buttons[key] = btn
            nav_lay.addWidget(btn)
        self._nav_indicator.lower()

        nav_lay.addStretch()

        mode_sep = QFrame()
        mode_sep.setFixedHeight(1)
        mode_sep.setStyleSheet('background: #EAE6E1;')
        nav_lay.addWidget(mode_sep)
        nav_lay.addSpacing(4)

        self._mode_seg_control = AnimatedSegmentedControl(
            [('simple', tr('简约')), ('pro', tr('专业'))],
            current_key=self._settings_mode,
            height=34,
            font_size=9.2,
            radius=9.0,
        )
        self._mode_seg_control.setToolTip(
            tr('切换设置模式：简约模式仅保留常用设置，专业模式显示全部底层参数')
        )
        self._mode_seg_control.changed.connect(self._on_settings_mode_changed)
        nav_lay.addWidget(self._mode_seg_control)

        # 恢复默认按钮
        reset_btn = AnimatedSecondaryButton(tr('恢复默认'), variant='danger_ghost', radius=9)
        reset_btn.setFont(ui_font(9.5, QFont.Bold))
        reset_btn.setFixedHeight(34)
        reset_btn.clicked.connect(self._on_factory_reset)
        self._reset_btn = reset_btn
        nav_lay.addWidget(reset_btn)

        main_hbox.addWidget(nav_frame)

        # ============== 右侧内容区（滚动，绝不纵向挤压） ==============
        scroll = QScrollArea()
        scroll.setObjectName('settingsScroll')
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet('''
            QScrollArea#settingsScroll {
                background: transparent;
                border: none;
                border-top-right-radius: 21px;
                border-bottom-right-radius: 21px;
            }
        ''')
        self._scroll = scroll

        content_frame = QFrame()
        content_frame.setObjectName('settingsContentFrame')
        content_frame.setStyleSheet('QFrame#settingsContentFrame { background: transparent; }')
        content_frame.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.MinimumExpanding)
        self._content_frame = content_frame
        content_lay = QVBoxLayout(content_frame)
        content_lay.setSizeConstraint(QLayout.SetMinimumSize)
        content_lay.setContentsMargins(24, 22, 22, 22)
        content_lay.setSpacing(14)

        # 标题栏 + 一致副标题
        title_col = QVBoxLayout()
        title_col.setSpacing(3)
        title_col.setContentsMargins(0, 0, 0, 0)

        self.tab_title = QLabel(tr('常规'))
        self.tab_title.setFont(ui_font(16.5, QFont.Bold))
        self.tab_title.setStyleSheet('color: #0F172A; letter-spacing: 0.5px;')
        title_col.addWidget(self.tab_title)

        self.tab_subtitle = QLabel('')
        self.tab_subtitle.setFont(ui_font(9.8, QFont.Medium))
        self.tab_subtitle.setStyleSheet('color: #78716C;')
        self.tab_subtitle.setWordWrap(True)
        title_col.addWidget(self.tab_subtitle)

        content_lay.addLayout(title_col)

        # 动态内容堆叠
        self.content_container = QVBoxLayout()
        self.content_container.setSpacing(12)
        content_lay.addLayout(self.content_container, 1)

        scroll.setWidget(content_frame)
        self._scroll_ctrl = attach_smooth_scroll(scroll)
        main_hbox.addWidget(scroll, 1)

        # 默认打开翻译源页（填 API Key / 选词库包一步到位）
        self._switch_tab('provider')

    # ============== 导航切换 ==============

    @staticmethod
    def _clear_layout(layout):
        """递归彻底清理布局中的所有控件与子布局，杜绝残影叠字"""
        if layout is None:
            return
        while layout.count():
            item = layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.setParent(None)
                w.deleteLater()
            elif item.layout() is not None:
                SettingsPanel._clear_layout(item.layout())

    def _is_pro_mode(self) -> bool:
        return self._settings_mode == 'pro'

    def set_settings_mode(self, mode_key, animate=True):
        if mode_key not in ('simple', 'pro'):
            mode_key = 'simple'
        self._settings_mode = mode_key
        if hasattr(self, '_mode_seg_control') and self._mode_seg_control is not None:
            if self._mode_seg_control.current_key() != mode_key:
                self._mode_seg_control.set_current(mode_key, animate=animate)
        config['settings_mode'] = mode_key
        save_config(config)
        self._switch_tab(self._current_tab)

    def _on_settings_mode_changed(self, mode_key):
        self.set_settings_mode(mode_key, animate=True)

    def trigger_tab_entrance(self, start_opacity: float = 0.0):
        if not hasattr(self, '_cascade') or self._cascade is None:
            return
        targets = []
        if hasattr(self, 'tab_title') and self.tab_title is not None:
            targets.append(self.tab_title)
        if hasattr(self, 'content_container') and self.content_container is not None:
            for i in range(self.content_container.count()):
                item = self.content_container.itemAt(i)
                w = item.widget() if item is not None else None
                if w is not None:
                    targets.append(w)
        self._cascade.animate_targets(targets, start_opacity=start_opacity)

    def _switch_tab(self, tab_key):
        self._model_fetch_token += 1
        self._current_tab = tab_key
        animate = self.isVisible()
        for k, btn in self._nav_buttons.items():
            btn.set_selected(k == tab_key, animate=animate)
        if hasattr(self, '_nav_indicator') and self._nav_indicator is not None:
            target_nav = self._nav_buttons.get(tab_key)
            if target_nav is not None:
                self._nav_indicator.move_to(target_nav, animate=animate)
        if hasattr(self, '_cascade') and self._cascade is not None:
            self._cascade.cancel()
        if hasattr(self, '_scroll_ctrl') and self._scroll_ctrl is not None:
            self._scroll_ctrl.stop_and_sync()
        self._cache_size_label = None
        self._clear_cache_btn = None
        self._ocr_model_status_label = None
        self._ocr_model_btn = None
        self._ocr_model_selector = None
        self._clear_layout(self.content_container)

        is_pro = self._is_pro_mode()
        subtitles = {
            'provider': tr('配置 AI 兼容接口、游戏术语词库与免费翻译源'),
            'ui': (
                tr('调整原位覆盖层外观、边距、容差与全局热键说明')
                if is_pro else tr('调整原位覆盖层外观、字号与全局热键说明')
            ),
            'perf': (
                tr('调优 DXGI 截屏、OCR 引擎、脏矩形检测与段落合并')
                if is_pro else tr('选择常用截屏与 OCR 引擎，更多底层参数请切换至专业模式')
            ),
        }
        self.tab_subtitle.setText(subtitles.get(tab_key, ''))

        if tab_key == 'provider':
            self.tab_title.setText(tr('翻译源'))
            self._build_provider_tab()
        elif tab_key == 'update':
            self.tab_title.setText(tr('软件更新'))
            self._build_update_tab()
        elif tab_key == 'perf':
            self.tab_title.setText(tr('性能'))
            self._build_perf_tab()
        else:
            self.tab_title.setText(tr('界面'))
            self._build_ui_tab()

        from foxo.ui.theme import apply_theme_to_widget_tree
        apply_theme_to_widget_tree(self)
        if hasattr(self, '_content_frame'):
            self._content_frame.updateGeometry()
            self._content_frame.adjustSize()
        if hasattr(self, '_scroll'):
            self._scroll.verticalScrollBar().setValue(0)
        if hasattr(self, '_scroll_ctrl') and self._scroll_ctrl is not None:
            self._scroll_ctrl.stop_and_sync()
        if animate:
            self.trigger_tab_entrance(start_opacity=0.0)

    def _make_card(self):
        """创建统一风格的自绘暖瓷白动效卡片"""
        return AnimatedSettingCard()

    def _build_update_tab(self):
        card = self._make_card()
        layout = QVBoxLayout(card)
        layout.setContentsMargins(18, 16, 18, 16)
        layout.setSpacing(10)
        layout.addWidget(QLabel(tr('软件下载源')))
        source = QComboBox()
        source.addItem('GitHub Releases', 'github')
        source.addItem(tr('Mirror 酱（国内镜像）'), 'mirror')
        source.setCurrentIndex(int(config.get('client_update_source') == 'mirror'))
        layout.addWidget(source)
        key = QLineEdit(self.update_cdk)
        key.setEchoMode(QLineEdit.Password)
        key.setPlaceholderText(tr('下载需要个人 CDK，仅本次运行使用'))
        key.textChanged.connect(lambda value: setattr(self, 'update_cdk', value.strip()))
        key.setVisible(source.currentData() == 'mirror')
        layout.addWidget(key)
        def select_source():
            config['client_update_source'] = source.currentData()
            save_config(config)
            key.setVisible(source.currentData() == 'mirror')
        source.currentIndexChanged.connect(select_source)
        launch = AnimatedSecondaryButton(tr('检查更新'), variant='outline', radius=10)
        launch.clicked.connect(self.update_requested.emit)
        layout.addWidget(launch)
        self.content_container.addWidget(card)

    def _build_provider_tab(self):
        c = self.content_container

        if self.current_provider not in ('ai', 'mymemory'):
            self.current_provider = 'ai'

        target = self._target_combo = NoWheelComboBox()
        target.addItem(tr('日语 → 简体中文'), 'zh-CN')
        target.addItem(tr('日语 → 英语'), 'en')
        target.setCurrentIndex(1 if config.get('dest_lang') == 'en' else 0)
        target.setEnabled(not self.translation_running)
        c.addWidget(target)

        # macOS 风格 60fps 滑动胶囊分段切换器
        self._provider_btns = {}
        self._seg_control = AnimatedSegmentedControl(
            [('ai', tr('AI 智能翻译（推荐）')), ('mymemory', tr('免配置免费体验'))],
            current_key=self.current_provider,
        )
        self._seg_control.changed.connect(self._on_provider_clicked)
        c.addWidget(self._seg_control)

        # 简明说明
        self.provider_name_label = QLabel('')
        self.provider_name_label.setFont(ui_font(9.5, QFont.Medium))
        self.provider_name_label.setStyleSheet('color: #78716C;')
        self.provider_name_label.setWordWrap(True)
        self.provider_name_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        c.addWidget(self.provider_name_label)

        # 洁白圆角配置卡片
        self.api_container = self._make_card()
        self.api_layout = QVBoxLayout(self.api_container)
        self.api_layout.setContentsMargins(18, 16, 18, 16)
        self.api_layout.setSpacing(10)
        c.addWidget(self.api_container)

        # 底部操作行：编辑词库 + 测试翻译
        t_row = QHBoxLayout()
        t_row.setSpacing(10)
        dict_btn = AnimatedSecondaryButton(tr('编辑词库 / 技能直替'), variant='outline', radius=10)
        dict_btn.setFont(ui_font(10.0, QFont.Bold))
        dict_btn.setFixedHeight(40)
        dict_btn.clicked.connect(self._open_game_dict)

        t_btn = AnimatedPrimaryButton(tr('测试翻译效果'), variant='primary', radius=10)
        t_btn.setFont(ui_font(10.0, QFont.Bold))
        t_btn.setFixedHeight(40)
        t_btn.clicked.connect(self._test_translation)

        en_hint = QLabel(tr('英文词库已启用'))
        en_hint.setWordWrap(True)
        en_hint.setVisible(target.currentData() == 'en')
        dict_btn.setVisible(target.currentData() != 'en')

        def change_target():
            dest = target.currentData()
            config['dest_lang'] = dest
            save_config(config)
            reset_dedup_state()
            en_hint.setVisible(dest == 'en')
            dict_btn.setVisible(dest != 'en')
            self._rebuild_api_form(self.current_provider)
            self.target_changed.emit(target.currentText())

        target.currentIndexChanged.connect(change_target)
        t_row.addWidget(en_hint)
        t_row.addWidget(dict_btn)
        t_row.addStretch()
        t_row.addWidget(t_btn)
        c.addLayout(t_row)

        self._add_glossary_miss_settings(c)
        c.addStretch()

        self._refresh_provider_ui(self.current_provider)
        self._rebuild_api_form(self.current_provider)

    @staticmethod
    def _bind_endpoint_key(address, key):
        origin = api_origin(address.text().strip())

        def on_address_changed(text):
            nonlocal origin
            updated = api_origin(text.strip())
            if origin is not None and updated != origin:
                key.clear()
            origin = updated

        address.textChanged.connect(on_address_changed)

    def _add_glossary_miss_settings(self, layout):
        saved = config['glossary_miss_api']
        card = self._make_card()
        form = QVBoxLayout(card)
        enabled = QCheckBox(tr('词库和缓存未命中时使用备用 API'))
        enabled.setChecked(saved['enabled'])
        form.addWidget(enabled)
        fields = QWidget()
        grid = QGridLayout(fields)
        grid.setContentsMargins(0, 0, 0, 0)
        edits = {}
        for row, (key, label, example) in enumerate((
                ('base_url', 'API 地址', 'https://…/v1'),
                ('model', '模型名', 'model-name'),
                ('api_key', 'API Key', ''))):
            edit = QLineEdit(saved[key])
            edit.setPlaceholderText(example)
            if key == 'api_key':
                edit.setEchoMode(QLineEdit.Password)
            grid.addWidget(QLabel(tr(label)), row, 0)
            grid.addWidget(edit, row, 1)
            edits[key] = edit
        self._bind_endpoint_key(edits['base_url'], edits['api_key'])
        form.addWidget(fields)
        fields.setVisible(enabled.isChecked())
        enabled.toggled.connect(fields.setVisible)
        note = QLabel(tr('仅向此兼容 Chat Completions 的接口发送未命中的 OCR 文字。'))
        note.setWordWrap(True)
        form.addWidget(note)
        apply = QPushButton(tr('保存备用 API 设置'))
        form.addWidget(apply)

        def apply_settings():
            settings = {k: e.text().strip() for k, e in edits.items()}
            settings['enabled'] = enabled.isChecked()
            error = backup_api_error(settings) if settings['enabled'] else ''
            if error:
                note.setText(tr(error))
                return
            config['glossary_miss_api'] = settings
            save_config(config)
            reset_dedup_state()
            note.setText(tr('备用 API 设置已保存'))

        apply.clicked.connect(apply_settings)
        layout.addWidget(card)

    def _on_provider_clicked(self, key):
        self.current_provider = key
        self._refresh_provider_ui(key)
        self._rebuild_api_form(key)
        config['translation_source'] = key
        save_config(config)

    def _refresh_provider_ui(self, key):
        if hasattr(self, '_seg_control') and self._seg_control is not None:
            if self._seg_control.current_key() != key:
                self._seg_control.set_current(key, animate=True)
        desc_map = {
            'ai': '支持阿里云百炼 / DeepSeek / 豆包 / OpenAI / OpenRouter / OpenCode / Gemini / Grok / LM Studio / 本地 Ollama，结合词库精准翻译日语游戏。',
            'mymemory': '无需 API Key 即开即用；选填邮箱可将每日免费额度从 5,000 字符提升至 50,000 字符。',
        }
        if hasattr(self, 'provider_name_label'):
            self.provider_name_label.setText(desc_map.get(key, ''))

    def _apply_fetched_models(self, models, open_popup=False):
        """将官方拉取的模型列表写入可编辑下拉框，同时保留用户当前手动输入"""
        em = getattr(self, '_ai_model_combo', None)
        if em is None:
            return
        cur = em.currentText().strip()
        em.blockSignals(True)
        em.clear()
        em.addItems(models)
        if cur:
            if cur in models:
                em.setCurrentIndex(models.index(cur))
            else:
                em.setCurrentIndex(-1)
                em.setEditText(cur)
        elif models:
            em.setCurrentIndex(0)
        em.blockSignals(False)

        final_model = em.currentText().strip()
        if final_model != config.get('ai', {}).get('model'):
            config['ai'] = {**config.get('ai', {}), 'model': final_model}
            save_config(config)

        completer = QCompleter(models, em)
        completer.setCaseSensitivity(Qt.CaseInsensitive)
        completer.setFilterMode(Qt.MatchContains)
        popup = completer.popup()
        if popup is not None:
            popup.setAutoFillBackground(True)
            popup.setStyleSheet('''
                QAbstractItemView {
                    background-color: #FFFFFF;
                    color: #0F172A;
                    border: 1px solid #DDD7D0;
                    padding: 4px;
                    selection-background-color: #FDF5EE;
                    selection-color: #B55E31;
                    outline: 0;
                }
            ''')
        em.setCompleter(completer)
        style_combobox_popup(em)

        if open_popup and em.isVisible() and self.isVisible():
            em.showPopup()

    def _rebuild_api_form(self, provider_key):
        if not hasattr(self, 'api_layout'):
            return
        self._model_fetch_token += 1
        self._clear_layout(self.api_layout)

        if provider_key == 'mymemory':
            from foxo.translation import is_valid_email

            tip = QLabel(tr('✓ 此翻译源无需配置 API Key，可直接使用'))
            tip.setFont(ui_font(10.0, QFont.Bold))
            tip.setStyleSheet('color: #10B981;')
            self.api_layout.addWidget(tip)

            mm_cfg = config.get('mymemory') or {}
            row = QHBoxLayout()
            row.setSpacing(8)
            lbl = QLabel(tr('邮箱'))
            lbl.setFixedWidth(48)
            lbl.setFont(ui_font(10.0, QFont.Medium))
            lbl.setStyleSheet('color: #78716C;')

            email_edit = QLineEdit()
            email_edit.setPlaceholderText(tr('选填：输入邮箱将每日免费额度提至 50,000 字符（无需注册）'))
            email_edit.setText(mm_cfg.get('email', ''))
            row.addWidget(lbl)
            row.addWidget(email_edit, 1)
            self.api_layout.addLayout(row)

            status_lbl = QLabel('')
            status_lbl.setFont(ui_font(9.5, QFont.Medium))
            status_lbl.setWordWrap(True)
            self.api_layout.addWidget(status_lbl)

            def _update_mm_email(val, persist=False):
                cleaned = (val or '').strip()
                config['mymemory'] = {**(config.get('mymemory') or {}), 'email': cleaned}
                if not cleaned:
                    status_lbl.setText(tr('当前档位：匿名模式（5,000 字符/天）。填写任意有效邮箱即可免费扩容 10 倍。'))
                    status_lbl.setStyleSheet('color: #78716C;')
                elif is_valid_email(cleaned):
                    status_lbl.setText(tr('✓ 邮箱格式有效，已启用高配额模式（50,000 字符/天）'))
                    status_lbl.setStyleSheet('color: #10B981;')
                else:
                    status_lbl.setText(tr('⚠ 邮箱格式不正确，请求时将暂按匿名模式（5,000 字符/天）发送'))
                    status_lbl.setStyleSheet('color: #D97706;')
                if persist:
                    save_config(config)

            _update_mm_email(email_edit.text(), persist=False)
            email_edit.textChanged.connect(lambda v: _update_mm_email(v, persist=False))
            email_edit.editingFinished.connect(lambda: _update_mm_email(email_edit.text(), persist=True))
            return

        needs_key = PROVIDERS.get(provider_key, {}).get('needs_key', False)
        if not needs_key:
            tip = QLabel(tr('✓ 此翻译源无需配置 API Key，可直接使用'))
            tip.setFont(ui_font(10.0, QFont.Bold))
            tip.setStyleSheet('color: #10B981; padding: 4px;')
            self.api_layout.addWidget(tip)
            return

        if provider_key != 'ai':
            k_lbl = QLabel(tr('API 密钥'))
            k_lbl.setFont(ui_font(9.5, QFont.Medium))
            k_lbl.setStyleSheet('color: #78716C;')
            self.api_layout.addWidget(k_lbl)

        if provider_key == 'baidu':
            r1 = QHBoxLayout()
            r1.setSpacing(6)
            l1 = QLabel('AppID'); l1.setFixedWidth(48); l1.setFont(ui_font(9.5, QFont.Medium)); l1.setStyleSheet('color: #78716C;')
            e1 = QLineEdit(); e1.setPlaceholderText(tr('百度 AppID'))
            e1.setText(config.get('baidu', {}).get('appid', ''))
            e1.textChanged.connect(lambda v: config.__setitem__('baidu', {**config.get('baidu', {}), 'appid': v}))
            r1.addWidget(l1); r1.addWidget(e1)
            self.api_layout.addLayout(r1)

            r2 = QHBoxLayout()
            r2.setSpacing(6)
            l2 = QLabel('Secret'); l2.setFixedWidth(48); l2.setFont(ui_font(9.5, QFont.Medium)); l2.setStyleSheet('color: #78716C;')
            e2 = QLineEdit(); e2.setPlaceholderText(tr('百度 Secret Key')); e2.setEchoMode(QLineEdit.Password)
            e2.setText(config.get('baidu', {}).get('secret', ''))
            e2.textChanged.connect(lambda v: config.__setitem__('baidu', {**config.get('baidu', {}), 'secret': v}))
            r2.addWidget(l2); r2.addWidget(e2)
            self.api_layout.addLayout(r2)

        elif provider_key == 'youdao':
            r1 = QHBoxLayout()
            r1.setSpacing(6)
            l1 = QLabel('AppID'); l1.setFixedWidth(48); l1.setFont(ui_font(9.5, QFont.Medium)); l1.setStyleSheet('color: #78716C;')
            e1 = QLineEdit(); e1.setPlaceholderText(tr('有道 AppID（应用ID）'))
            e1.setText(config.get('youdao', {}).get('appid', ''))
            e1.textChanged.connect(lambda v: config.__setitem__('youdao', {**config.get('youdao', {}), 'appid': v}))
            r1.addWidget(l1); r1.addWidget(e1)
            self.api_layout.addLayout(r1)

            r2 = QHBoxLayout()
            r2.setSpacing(6)
            l2 = QLabel('Secret'); l2.setFixedWidth(48); l2.setFont(ui_font(9.5, QFont.Medium)); l2.setStyleSheet('color: #78716C;')
            e2 = QLineEdit(); e2.setPlaceholderText(tr('有道 Secret Key（应用密钥）')); e2.setEchoMode(QLineEdit.Password)
            e2.setText(config.get('youdao', {}).get('secret', ''))
            e2.textChanged.connect(lambda v: config.__setitem__('youdao', {**config.get('youdao', {}), 'secret': v}))
            r2.addWidget(l2); r2.addWidget(e2)
            self.api_layout.addLayout(r2)

            tip = QLabel(tr('注册地址：https://ai.youdao.com/console/  免费额度 48 万字符/月'))
            tip.setFont(ui_font(9.0, QFont.Medium))
            tip.setStyleSheet('color: #A8A29E; padding: 2px;')
            self.api_layout.addWidget(tip)

        elif provider_key == 'deepl':
            r = QHBoxLayout()
            r.setSpacing(6)
            l3 = QLabel('Key'); l3.setFixedWidth(48); l3.setFont(ui_font(9.5, QFont.Medium)); l3.setStyleSheet('color: #78716C;')
            e3 = QLineEdit(); e3.setPlaceholderText('DeepL API Key'); e3.setEchoMode(QLineEdit.Password)
            e3.setText(config.get('deepl', {}).get('api_key', ''))
            e3.textChanged.connect(lambda v: config.__setitem__('deepl', {'api_key': v}))
            r.addWidget(l3); r.addWidget(e3)
            self.api_layout.addLayout(r)

        elif provider_key == 'ai':
            ai_cfg = config.get('ai', {})

            # 快捷预设置于 API 密钥上方（默认收起的展开式表格选择器）
            preset_lbl = QLabel(tr('快捷预设（一键填充接口与模型）'))
            preset_lbl.setFont(ui_font(9.5, QFont.Medium))
            preset_lbl.setStyleSheet('color: #78716C;')
            self._ai_preset_label = preset_lbl
            self.api_layout.addWidget(preset_lbl)

            toggle_btn = AnimatedCollapsibleBar()
            self._ai_preset_toggle_btn = toggle_btn
            self.api_layout.addWidget(toggle_btn)

            preset_panel = QFrame()
            preset_panel.setObjectName('aiPresetPanel')
            preset_panel.setStyleSheet('QFrame#aiPresetPanel { background: transparent; border: none; }')
            preset_panel_lay = QVBoxLayout(preset_panel)
            preset_panel_lay.setContentsMargins(0, 4, 0, 0)
            preset_panel_lay.setSpacing(0)
            self._ai_preset_panel = preset_panel

            preset_table = QTableWidget(len(AI_PRESETS), 3)
            preset_table.setHorizontalHeaderLabels([tr('预设'), tr('默认模型'), tr('接口地址')])
            preset_table.setSelectionBehavior(QAbstractItemView.SelectRows)
            preset_table.setSelectionMode(QAbstractItemView.SingleSelection)
            preset_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
            preset_table.setFocusPolicy(Qt.NoFocus)
            preset_table.setShowGrid(False)
            preset_table.setWordWrap(False)
            preset_table.setTextElideMode(Qt.ElideRight)
            preset_table.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            preset_table.setCursor(Qt.PointingHandCursor)
            preset_table.setMinimumHeight(0)

            preset_table.setFont(ui_font(9.5, QFont.Medium))

            vh = preset_table.verticalHeader()
            vh.setVisible(False)
            vh.setDefaultSectionSize(34)

            hh = preset_table.horizontalHeader()
            hh.setFixedHeight(32)
            hh.setFont(ui_font(9.0, QFont.Bold))
            hh.setHighlightSections(False)
            hh.setDefaultAlignment(Qt.AlignLeft | Qt.AlignVCenter)
            hh.setSectionResizeMode(0, QHeaderView.Fixed)
            hh.setSectionResizeMode(1, QHeaderView.Stretch)
            hh.setSectionResizeMode(2, QHeaderView.Stretch)
            preset_table.setColumnWidth(0, 146)

            preset_table.setStyleSheet('''
                QTableWidget {
                    background-color: #FFFFFF;
                    color: #0F172A;
                    border: none;
                    border-radius: 0px;
                    outline: 0;
                }
                QTableWidget::item {
                    padding: 4px 10px;
                    border-bottom: 1px solid #F5F2EE;
                    background-color: #FFFFFF;
                    color: #0F172A;
                }
                QTableWidget::item:hover {
                    background-color: #FAF8F5;
                }
                QTableWidget::item:selected {
                    background-color: #FDF5EE;
                    color: #B55E31;
                }
                QHeaderView {
                    background-color: #F8F6F3;
                    border: none;
                }
                QHeaderView::section {
                    background-color: #F8F6F3;
                    color: #78716C;
                    border: none;
                    border-bottom: 1px solid #EAE6E1;
                    padding: 4px 10px;
                }
                QTableCornerButton::section {
                    background-color: #F8F6F3;
                    border: none;
                }
            ''')

            # setStyleSheet 之后再显式启用不透明浅色填充，防止 Windows 深色模式或主窗透明属性导致黑底
            preset_table.setAutoFillBackground(True)
            if preset_table.viewport() is not None:
                preset_table.viewport().setAutoFillBackground(True)
            hh.setAutoFillBackground(True)
            if hh.viewport() is not None:
                hh.viewport().setAutoFillBackground(True)

            self._ai_preset_rows = {}
            for idx_p, (name, url, model) in enumerate(AI_PRESETS):
                short_url = url
                for prefix in ('https://', 'http://'):
                    if short_url.startswith(prefix):
                        short_url = short_url[len(prefix):]
                        break
                tip_text = f'{tr(name)}\n{model}\n{url}'

                it_name = QTableWidgetItem(tr(name))
                it_name.setToolTip(tip_text)

                it_model = QTableWidgetItem(model or tr('自动检测模型'))
                it_model.setForeground(QBrush(QColor('#44403C')))
                it_model.setToolTip(tip_text)

                it_url = QTableWidgetItem(short_url)
                it_url.setForeground(QBrush(QColor('#78716C')))
                it_url.setToolTip(tip_text)

                preset_table.setItem(idx_p, 0, it_name)
                preset_table.setItem(idx_p, 1, it_model)
                preset_table.setItem(idx_p, 2, it_url)
                self._ai_preset_rows[name] = idx_p

            self._ai_preset_table = preset_table
            attach_smooth_scroll(preset_table)
            preset_table_frame = RoundedTableFrame(preset_table)
            preset_panel_lay.addWidget(preset_table_frame)
            panel_target_h = min(248, 32 + len(AI_PRESETS) * 34 + 8) + 4
            preset_panel.setFixedHeight(0)
            preset_panel.setVisible(False)
            self.api_layout.addWidget(preset_panel)

            self._ai_presets_expanded = False
            preset_anim = QVariantAnimation(preset_panel)
            preset_anim.setDuration(230)
            preset_anim.setEasingCurve(make_ease_out())
            preset_anim.valueChanged.connect(lambda v, p=preset_panel: p.setFixedHeight(max(0, int(v))))
            preset_anim.finished.connect(
                lambda p=preset_panel: (not self._ai_presets_expanded) and p.setVisible(False)
            )
            self._ai_preset_anim = preset_anim

            sep_preset = QFrame()
            sep_preset.setFixedHeight(1)
            sep_preset.setStyleSheet('background: #F2EFEA;')
            self.api_layout.addWidget(sep_preset)

            k_lbl = QLabel(tr('API 密钥'))
            k_lbl.setFont(ui_font(9.5, QFont.Medium))
            k_lbl.setStyleSheet('color: #78716C;')
            self._ai_key_section_label = k_lbl
            self.api_layout.addWidget(k_lbl)

            # API 地址
            r1 = QHBoxLayout()
            r1.setSpacing(8)
            la = QLabel(tr('地址')); la.setFixedWidth(48); la.setFont(ui_font(10.0, QFont.Medium)); la.setStyleSheet('color: #78716C;')
            ea = QLineEdit(); ea.setPlaceholderText('https://api.openai.com/v1')
            ea.setText(ai_cfg.get('base_url', ''))
            ea.editingFinished.connect(lambda: save_config(config))
            self._ai_url_edit = ea
            r1.addWidget(la); r1.addWidget(ea)
            self.api_layout.addLayout(r1)

            # API Key
            r2 = QHBoxLayout()
            r2.setSpacing(8)
            lk = QLabel('Key'); lk.setFixedWidth(48); lk.setFont(ui_font(10.0, QFont.Medium)); lk.setStyleSheet('color: #78716C;')
            ek = QLineEdit(); ek.setPlaceholderText('sk-...'); ek.setEchoMode(QLineEdit.Password)
            ek.setText(ai_cfg.get('api_key', ''))
            ek.textChanged.connect(lambda v: config.__setitem__('ai', {**config.get('ai', {}), 'api_key': v.strip()}))
            ek.editingFinished.connect(lambda: save_config(config))
            self._ai_key_edit = ek
            self._bind_endpoint_key(ea, ek)
            r2.addWidget(lk); r2.addWidget(ek)
            self.api_layout.addLayout(r2)

            # 模型（支持直接手动输入，也支持点击拉取官方模型列表下拉选择）
            r3 = QHBoxLayout()
            r3.setSpacing(8)
            lm = QLabel(tr('模型')); lm.setFixedWidth(48); lm.setFont(ui_font(10.0, QFont.Medium)); lm.setStyleSheet('color: #78716C;')
            em = NoWheelComboBox()
            em.setEditable(True)
            em.setInsertPolicy(QComboBox.NoInsert)
            em.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            em.setMinimumContentsLength(14)
            em.lineEdit().setPlaceholderText(tr('可手动输入或点击右侧获取官方列表'))
            em.lineEdit().setStyleSheet('border: none; padding: 0px; background: transparent; color: #0F172A;')
            cur_model = ai_cfg.get('model', '')
            if cur_model:
                em.addItem(cur_model)
            em.setCurrentText(cur_model)
            em.lineEdit().editingFinished.connect(lambda: save_config(config))
            em.activated.connect(lambda _idx: save_config(config))
            self._ai_model_combo = em

            fetch_btn = AnimatedSecondaryButton(tr('获取列表'), variant='outline', radius=10)
            fetch_btn.setFont(ui_font(9.5, QFont.Bold))
            fetch_btn.setFixedHeight(36)
            self._ai_fetch_models_btn = fetch_btn

            r3.addWidget(lm)
            r3.addWidget(em, 1)
            r3.addWidget(fetch_btn)
            self.api_layout.addLayout(r3)

            model_status_lbl = QLabel('')
            model_status_lbl.setFont(ui_font(9.5, QFont.Medium))
            model_status_lbl.setWordWrap(True)
            model_status_lbl.hide()
            self._ai_model_status_lbl = model_status_lbl
            self.api_layout.addWidget(model_status_lbl)

            def _sync_preset_state():
                cur_u = ea.text().strip()
                cur_m = em.currentText().strip()
                matched_idx = -1
                matched_name = ''
                for idx_p, (p_name, p_url, p_model) in enumerate(AI_PRESETS):
                    if cur_u == p_url and (cur_m == p_model or not p_model):
                        matched_idx = idx_p
                        matched_name = p_name
                        break
                badge = tr('收起') if self._ai_presets_expanded else tr('共 {n} 项', n=len(AI_PRESETS))
                if matched_idx >= 0:
                    toggle_btn.set_content(tr(matched_name), cur_m, badge, active=True)
                    if preset_table.currentRow() != matched_idx:
                        preset_table.selectRow(matched_idx)
                else:
                    toggle_btn.set_content(tr('自定义配置'), cur_m or cur_u, badge, active=False)
                    preset_table.clearSelection()
                    preset_table.setCurrentCell(-1, -1)

            def _set_presets_expanded(expanded: bool, animate: bool = True):
                expanded = bool(expanded)
                self._ai_presets_expanded = expanded
                preset_anim.stop()
                toggle_btn.set_expanded(expanded, animate=animate)
                _sync_preset_state()
                use_anim = bool(animate and self.isVisible())
                cur_h = preset_panel.maximumHeight() if preset_panel.isVisible() else 0
                cur_h = max(0, min(panel_target_h, cur_h))
                if expanded:
                    preset_panel.setVisible(True)
                    preset_table.setAutoFillBackground(True)
                    if preset_table.viewport() is not None:
                        preset_table.viewport().setAutoFillBackground(True)
                    if hh.viewport() is not None:
                        hh.viewport().setAutoFillBackground(True)
                    cur_row = preset_table.currentRow()
                    if cur_row >= 0:
                        item = preset_table.item(cur_row, 0)
                        if item is not None:
                            preset_table.scrollToItem(item, QAbstractItemView.PositionAtCenter)
                    if use_anim:
                        preset_anim.setStartValue(cur_h)
                        preset_anim.setEndValue(panel_target_h)
                        preset_anim.start()
                    else:
                        preset_panel.setFixedHeight(panel_target_h)
                else:
                    if use_anim and cur_h > 0:
                        preset_anim.setStartValue(cur_h)
                        preset_anim.setEndValue(0)
                        preset_anim.start()
                    else:
                        preset_panel.setFixedHeight(0)
                        preset_panel.setVisible(False)

            self._set_ai_presets_expanded = _set_presets_expanded

            def _apply_preset_choice(row: int):
                if row < 0 or row >= len(AI_PRESETS):
                    return
                _name, u, m = AI_PRESETS[row]
                if is_loopback_ai(u) and ea.text().strip() == u:
                    m = em.currentText().strip()
                ea.setText(u)
                em.blockSignals(True)
                em.clear()
                if m:
                    em.addItem(m)
                em.setCurrentText(m)
                em.setCompleter(None)
                em.blockSignals(False)
                config['ai'] = {**config.get('ai', {}), 'base_url': u, 'model': m}
                save_config(config)
                model_status_lbl.hide()
                _sync_preset_state()
                _set_presets_expanded(False, animate=True)

                if is_loopback_ai(u):
                    _on_fetch_models()

            def _invalidate_model_list():
                self._model_fetch_token += 1
                fetch_btn.setEnabled(True)
                fetch_btn.setText(tr('获取列表'))
                model_status_lbl.hide()
                current = em.currentText()
                em.blockSignals(True)
                em.clear()
                em.setEditText(current)
                em.setCompleter(None)
                em.blockSignals(False)

            ea.textChanged.connect(_invalidate_model_list)
            ek.textChanged.connect(_invalidate_model_list)
            ea.textChanged.connect(lambda v: (
                config.__setitem__('ai', {**config.get('ai', {}), 'base_url': v.strip()}),
                _sync_preset_state(),
            ))
            em.currentTextChanged.connect(lambda v: (
                config.__setitem__('ai', {**config.get('ai', {}), 'model': v.strip()}),
                _sync_preset_state(),
            ))
            toggle_btn.clicked.connect(lambda: _set_presets_expanded(not self._ai_presets_expanded, animate=True))
            preset_table.cellClicked.connect(lambda row, _col: _apply_preset_choice(row))
            _sync_preset_state()

            def _on_fetch_models():
                url_val = ea.text().strip()
                key_val = ek.text().strip()
                self._model_fetch_token += 1
                tok = self._model_fetch_token
                fetch_btn.setEnabled(False)
                fetch_btn.setText(tr('获取中...'))
                model_status_lbl.setText(tr('正在获取官方模型列表...'))
                model_status_lbl.setStyleSheet('color: #78716C; padding-left: 50px;')
                model_status_lbl.show()

                prev_worker = self._model_fetch_thread
                if _is_thread_running(prev_worker):
                    self._retiring_threads.add(prev_worker)
                    prev_worker.finished.connect(
                        lambda w=prev_worker: self._retiring_threads.discard(w)
                    )
                worker = _ModelFetchThread(url_val, key_val, parent=self)
                self._model_fetch_thread = worker

                def _on_fetched(models, err, expected_tok=tok):
                    if expected_tok != self._model_fetch_token:
                        return
                    fetch_btn.setEnabled(True)
                    fetch_btn.setText(tr('获取列表'))
                    if err:
                        model_status_lbl.setText(tr('获取失败：{err}', err=err))
                        model_status_lbl.setStyleSheet('color: #D94B4B; padding-left: 50px;')
                        model_status_lbl.show()
                        return
                    self._apply_fetched_models(models, open_popup=True)
                    model_status_lbl.setText(
                        tr('已获取 {n} 个模型，可下拉选择或手动输入', n=len(models))
                    )
                    model_status_lbl.setStyleSheet('color: #10B981; padding-left: 50px;')
                    model_status_lbl.show()

                def _on_fetch_finished(w=worker):
                    self._retiring_threads.discard(w)
                    if self._model_fetch_thread is w:
                        self._model_fetch_thread = None
                    w.deleteLater()

                worker.fetched.connect(_on_fetched)
                worker.finished.connect(_on_fetch_finished)
                worker.start()

            fetch_btn.clicked.connect(_on_fetch_models)

            # 细分隔线
            sep_ai = QFrame()
            sep_ai.setFixedHeight(1)
            sep_ai.setStyleSheet('background: #F2EFEA;')
            self.api_layout.addWidget(sep_ai)

            # AI 高并发极速模式开关（简约与专业模式均展示）
            turbo_row = QHBoxLayout()
            turbo_txt = QVBoxLayout()
            turbo_txt.setSpacing(2)
            turbo_lbl = QLabel(tr('AI 高并发极速模式'))
            turbo_lbl.setFont(ui_font(10.0, QFont.Bold))
            turbo_lbl.setStyleSheet('color: #0F172A;')
            turbo_desc = QLabel(tr('细粒度多线程并发分片与长句独立快车道，大幅降低整屏等待时间'))
            turbo_desc.setFont(ui_font(9.2, QFont.Medium))
            turbo_desc.setStyleSheet('color: #78716C;')
            turbo_desc.setWordWrap(True)
            turbo_txt.addWidget(turbo_lbl)
            turbo_txt.addWidget(turbo_desc)
            turbo_sw = AnimatedToggleSwitch(checked=bool(config.get('ai_turbo_concurrency', True)))
            turbo_sw.toggled.connect(lambda v: (
                config.__setitem__('ai_turbo_concurrency', v), save_config(config)
            ))
            turbo_row.addLayout(turbo_txt, 1)
            turbo_row.addWidget(turbo_sw, 0, Qt.AlignVCenter)
            self.api_layout.addLayout(turbo_row)

            # AI 高级开关（仅专业模式显示，竖排极简拨动开关）
            if self._is_pro_mode():
                for lbl_txt, cfg_k, def_v in [
                    ('关闭思考模式（低延迟直出）', 'ai_disable_thinking', True),
                    ('注入游戏术语词典（稳定命中 Prompt Cache）', 'ai_use_glossary', True),
                ]:
                    sw_row = QHBoxLayout()
                    sw_lbl = QLabel(tr(lbl_txt))
                    sw_lbl.setFont(ui_font(10.0, QFont.Medium))
                    sw_lbl.setStyleSheet('color: #44403C;')
                    sw = AnimatedToggleSwitch(checked=bool(config.get(cfg_k, def_v)))
                    sw.toggled.connect(lambda v, k=cfg_k: (
                        config.__setitem__(k, v), save_config(config)
                    ))
                    sw_row.addWidget(sw_lbl)
                    sw_row.addStretch()
                    sw_row.addWidget(sw)
                    self.api_layout.addLayout(sw_row)

                self._add_slider_to_layout(
                    self.api_layout, tr('AI 最大并发数'),
                    'ai_max_concurrency', 2, 32, 16, 2,
                    fmt=lambda v: tr('{v} 并发', v=v),
                    tip=tr('同时在途的最大 AI 请求数；DeepSeek 等高并发接口建议 12 到 24'),
                )
                self._add_slider_to_layout(
                    self.api_layout, tr('极速模式每批条数'),
                    'ai_turbo_chunk_size', 1, 6, 2, 1,
                    fmt=lambda v: tr('{v}条/片', v=v),
                    tip=tr('1=单条全并发最快，2=推荐兼顾速度与 Prompt Cache 成本'),
                )

            # Only Chinese packs are editable. English has a separate built-in index.
            if config.get('dest_lang') == 'en':
                return
            # 游戏专属词库包选择
            pack_row = QHBoxLayout()
            pack_row.setSpacing(10)
            pack_lbl = QLabel('游戏词库包')
            pack_lbl.setFixedWidth(86)
            pack_lbl.setFont(ui_font(10.0, QFont.Medium))
            pack_lbl.setStyleSheet('color: #44403C;')
            pack_combo = NoWheelComboBox()
            pack_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            pack_combo.setMinimumContentsLength(14)
            pack_combo.addItem('无（仅通用日语词典）', 'none')
            from foxo.game_pack import pack_manager
            pack_manager.reload()
            cur_pack = config.get('active_game_pack', 'azur_promilia')
            sel_idx = 0
            for pid, pname, nt, ne in pack_manager.list_packs():
                pack_combo.addItem(f'{pname} ({nt}词/{ne}段)', pid)
                if pid == cur_pack:
                    sel_idx = pack_combo.count() - 1
            pack_combo.setCurrentIndex(sel_idx)
            pack_combo.currentIndexChanged.connect(lambda _i, c=pack_combo: (
                config.__setitem__('active_game_pack', c.currentData() or 'none'),
                save_config(config),
            ))
            pack_row.addWidget(pack_lbl)
            pack_row.addWidget(pack_combo, 1)
            self.api_layout.addLayout(pack_row)

    def _open_game_dict(self):
        if not hasattr(self, '_dict_dialog') or self._dict_dialog is None:
            self._dict_dialog = GameDictDialog()
        self._dict_dialog.show()
        self._dict_dialog.raise_()
        self._dict_dialog.activateWindow()

    def _test_translation(self):
        dialog = TranslationTestDialog(self, provider=self.current_provider)
        self._test_dialog = dialog
        try:
            dialog.adjustSize()
            rect = dialog.frameGeometry()
            rect.moveCenter(self.window().frameGeometry().center())
            dialog.move(rect.topLeft())
            dialog.start_test()
            dialog.exec()
        finally:
            dialog.deleteLater()
            self._test_dialog = None

    def wait_threads(self, timeout_ms=2000):
        """退出设置面板时停止测试和下载任务。"""
        if self._test_dialog is not None:
            self._test_dialog.reject()
        threads = list(self._retiring_threads)
        for th in (
            self._model_fetch_thread,
            self._ocr_model_download_thread,
        ):
            if th is not None and th not in threads:
                threads.append(th)
        for th in threads:
            try:
                if _is_thread_running(th):
                    if hasattr(th, 'cancel'):
                        try:
                            th.cancel()
                        except Exception:
                            pass
                    th.quit()
                    th.wait(timeout_ms)
            except Exception:
                pass

    # ============== 性能页 ==============

    def _add_engine_status_badges(self, row_layout):
        """添加 DXGI / GPU / 缓存可用性状态徽标"""
        dxgi_badge = tr('可用') if _DXGI_AVAILABLE else tr('未安装')
        dxgi_badge_color = '#10B981' if _DXGI_AVAILABLE else '#D94B4B'
        dml_badge = tr('可用') if _DIRECTML_AVAILABLE else tr('未安装')
        dml_badge_color = '#10B981' if _DIRECTML_AVAILABLE else '#78716C'
        cache_badge = tr('缓存可用') if _CACHE_AVAILABLE else tr('缓存缺失')
        cache_badge_color = '#10B981' if _CACHE_AVAILABLE else '#D94B4B'
        for txt, col in (('DXGI: ' + dxgi_badge, dxgi_badge_color),
                         ('GPU: ' + dml_badge, dml_badge_color),
                         (cache_badge, cache_badge_color)):
            b_lbl = QLabel(txt)
            b_lbl.setFont(ui_font(9.0, QFont.Bold))
            b_lbl.setStyleSheet(
                f'color: {col}; background: {col}14; padding: 2px 8px; '
                f'border-radius: 8px; border: 1px solid {col}38;'
            )
            row_layout.addWidget(b_lbl)

    def _add_ocr_gpu_model_bar(self, target_layout):
        """在引擎选择下方展示 DirectML 显卡加速与日文识别模型状态及下载入口"""
        bar = QFrame()
        bar.setObjectName('ocrModelBar')
        bar.setStyleSheet(
            'QFrame#ocrModelBar { background: #F8F6F3; border: 1px solid #EAE6E1; border-radius: 10px; }'
        )
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(12, 8, 10, 8)
        bar_lay.setSpacing(10)

        selector = QComboBox()
        selector.setAccessibleName(tr('本地识别模型'))
        for variant, model in RECOGNIZERS.items():
            selector.addItem(tr(model.label), variant)
        selector.setCurrentIndex(selector.findData(selected_v5_variant()))
        selector.currentIndexChanged.connect(lambda: self._on_ocr_model_change(selector.currentData()))
        self._ocr_model_selector = selector
        bar_lay.addWidget(selector)

        self._ocr_model_status_label = QLabel('')
        self._ocr_model_status_label.setFont(ui_font(9.5, QFont.Medium))
        self._ocr_model_status_label.setStyleSheet('color: #44403C; background: transparent; border: none;')
        self._ocr_model_status_label.setWordWrap(True)
        bar_lay.addWidget(self._ocr_model_status_label, 1)

        self._ocr_model_btn = AnimatedSecondaryButton('', variant='outline', radius=8)
        self._ocr_model_btn.setFont(ui_font(9.2, QFont.Bold))
        self._ocr_model_btn.setFixedHeight(30)
        self._ocr_model_btn.clicked.connect(self._on_download_ocr_model_clicked)
        bar_lay.addWidget(self._ocr_model_btn, 0, Qt.AlignVCenter)

        target_layout.addWidget(bar)
        self._refresh_ocr_gpu_model_bar()

    def _on_ocr_model_change(self, variant):
        config['ocr_rec_variant'] = variant
        save_config(config)
        reset_ocr_engine()
        reset_dedup_state()
        self._refresh_ocr_gpu_model_bar()

    def _refresh_ocr_gpu_model_bar(self):
        lbl = getattr(self, '_ocr_model_status_label', None)
        btn = getattr(self, '_ocr_model_btn', None)
        if lbl is None or btn is None:
            return
        variant = selected_v5_variant()
        model = RECOGNIZERS[variant]
        use_dml = _DIRECTML_AVAILABLE and directml_requested()
        dml_txt = tr('DirectML GPU 已就绪') if use_dml else tr('DirectML 未启用（CPU 模式）')
        downloading = _is_thread_running(self._ocr_model_download_thread)
        self._ocr_model_selector.setEnabled(not downloading)
        ready = bool(get_v5_rec_path())
        if ready:
            lbl.setText(f'{dml_txt}  ·  ' + tr('模型已就绪'))
            lbl.setStyleSheet('color: #059669; background: transparent; border: none;')
            btn.setText(tr('已下载'))
            btn.setEnabled(False)
        else:
            lbl.setText(f'{dml_txt}  ·  ' + tr('模型未下载'))
            lbl.setStyleSheet('color: #78716C; background: transparent; border: none;')
            if downloading:
                btn.setText(tr('下载中...'))
                btn.setEnabled(False)
            else:
                btn.setText(tr('下载模型 ({size} MB)', size=model.download_mb))
                btn.setEnabled(True)

    def _on_download_ocr_model_clicked(self):
        if _is_thread_running(self._ocr_model_download_thread):
            return
        btn = getattr(self, '_ocr_model_btn', None)
        lbl = getattr(self, '_ocr_model_status_label', None)
        if btn is not None:
            btn.setEnabled(False)
            btn.setText(tr('下载中...'))
        if lbl is not None:
            lbl.setText(tr('正在下载 OCR 模型...'))
            lbl.setStyleSheet('color: #B55E31; background: transparent; border: none;')

        self._ocr_model_selector.setEnabled(False)
        worker = _OcrModelDownloadThread(selected_v5_variant(), parent=self)
        self._ocr_model_download_thread = worker

        def _on_prog(done, total):
            cur_lbl = getattr(self, '_ocr_model_status_label', None)
            if cur_lbl is None:
                return
            if total > 0:
                pct = min(100, int(done * 100 / total))
                cur_lbl.setText(tr('正在下载 OCR 模型... {pct}%', pct=pct))
            else:
                mb = done / (1024.0 * 1024.0)
                cur_lbl.setText(tr('正在下载 OCR 模型... {mb:.1f}MB', mb=mb))

        def _on_ok(_path):
            reset_ocr_engine()
            reset_dedup_state()
            self._refresh_ocr_gpu_model_bar()

        def _on_fail(err):
            cur_lbl = getattr(self, '_ocr_model_status_label', None)
            cur_btn = getattr(self, '_ocr_model_btn', None)
            if cur_lbl is not None:
                cur_lbl.setText(tr('日文模型下载失败：{err}', err=str(err)[:80]))
                cur_lbl.setStyleSheet('color: #D94B4B; background: transparent; border: none;')
            if cur_btn is not None:
                cur_btn.setText(tr('重试下载'))
                cur_btn.setEnabled(True)

        def _on_fin(w=worker):
            self._retiring_threads.discard(w)
            if self._ocr_model_download_thread is w:
                self._ocr_model_download_thread = None
                if self._ocr_model_selector is not None:
                    self._ocr_model_selector.setEnabled(True)
            w.deleteLater()

        worker.progress.connect(_on_prog)
        worker.finished_ok.connect(_on_ok)
        worker.failed.connect(_on_fail)
        worker.finished.connect(_on_fin)
        worker.start()

    def _add_engine_selectors(self, target_layout):
        """添加 OCR 引擎与截图引擎单选组"""
        # 截图引擎选择（单选）
        cap_row = QHBoxLayout()
        cap_row.setSpacing(10)
        cap_lbl = QLabel(tr('截图引擎'))
        cap_lbl.setFont(ui_font(10.0, QFont.Medium))
        cap_lbl.setStyleSheet('color: #44403C;')
        cap_lbl.setMinimumWidth(94)
        cap_lbl.setMaximumWidth(94)
        cap_row.addWidget(cap_lbl)
        self._cap_engine_group = QButtonGroup(self)
        self._cap_engine_group.setExclusive(True)
        cur_engine = config.get('capture_engine', 'dxgi')
        for key, name in (('dxgi', tr('DXGI 高速（推荐）')),
                          ('wgc', tr('WGC 窗口')),
                          ('mss', tr('mss 兼容（旧方案）'))):
            rb = QRadioButton(name)
            rb.setFont(ui_font(10.0, QFont.Medium))
            if key == 'wgc':
                from foxo.wgc_capture import is_available
                rb.setEnabled(is_available())
                rb.setChecked(cur_engine == key)
            elif key == 'dxgi' and not _DXGI_AVAILABLE:
                rb.setEnabled(False)
                rb.setToolTip(tr('未安装 dxcam，无法使用 DXGI 引擎'))
            else:
                rb.setChecked(cur_engine == key)
            rb.toggled.connect(lambda checked, k=key: self._on_capture_engine_change(k, checked))
            self._cap_engine_group.addButton(rb)
            cap_row.addWidget(rb)
        cap_row.addStretch()
        target_layout.addLayout(cap_row)

        self._add_ocr_gpu_model_bar(target_layout)
        cloud_check = QCheckBox(tr('F8 在线复核：上传当前捕获范围至所选服务'))
        enabled = bool(config.get('cloud_ocr_on_refresh', False))
        cloud_check.setChecked(enabled)
        target_layout.addWidget(cloud_check)
        provider = QComboBox()
        provider.addItem('Google Vision', 'google')
        provider.addItem(tr('百度智能云（自有中转）'), 'baidu')
        provider.setCurrentIndex(max(0, provider.findData(config.get('cloud_ocr_provider', 'google'))))
        target_layout.addWidget(provider)
        relay_edit = QLineEdit(self.baidu_relay_token)
        relay_edit.setEchoMode(QLineEdit.Password)
        relay_edit.setPlaceholderText(tr('中转访问令牌（仅本次运行）'))
        relay_edit.textChanged.connect(lambda value: setattr(self, 'baidu_relay_token', value.strip()))
        relay_edit.setToolTip('FOXO_BAIDU_RELAY_URL')
        target_layout.addWidget(relay_edit)
        key_edit = QLineEdit(self.cloud_ocr_key)
        key_edit.setEchoMode(QLineEdit.Password)
        key_edit.setPlaceholderText(tr('Google Vision API Key（仅本次运行，也可设置 GOOGLE_VISION_API_KEY）'))
        target_layout.addWidget(key_edit)

        def update_cloud_fields():
            checked = cloud_check.isChecked()
            baidu = provider.currentData() == 'baidu'
            provider.setVisible(checked)
            relay_edit.setVisible(checked and baidu)
            key_edit.setVisible(checked and not baidu)

        def save_cloud_choice():
            config['cloud_ocr_on_refresh'] = cloud_check.isChecked()
            config['cloud_ocr_provider'] = provider.currentData()
            update_cloud_fields()
            save_config(config)

        update_cloud_fields()
        provider.currentIndexChanged.connect(save_cloud_choice)

        key_edit.textChanged.connect(lambda value: setattr(self, 'cloud_ocr_key', value.strip()))
        cloud_check.toggled.connect(save_cloud_choice)


    def _build_perf_tab(self):
        c = self.content_container

        if not self._is_pro_mode():
            core_card = self._make_card()
            core_lay = QVBoxLayout(core_card)
            core_lay.setContentsMargins(18, 16, 18, 16)
            core_lay.setSpacing(10)

            title_row = QHBoxLayout()
            title_row.setSpacing(8)
            core_title = QLabel(tr('常用引擎设置'))
            core_title.setFont(ui_font(11.0, QFont.Bold))
            core_title.setStyleSheet('color: #0F172A;')
            title_row.addWidget(core_title)
            title_row.addStretch()
            self._add_engine_status_badges(title_row)
            core_lay.addLayout(title_row)

            core_desc = QLabel(
                tr('默认配置已针对主流游戏优化；仅在出现黑屏或识别异常时调整引擎。')
            )
            core_desc.setFont(ui_font(9.5, QFont.Medium))
            core_desc.setStyleSheet('color: #78716C;')
            core_desc.setWordWrap(True)
            core_desc.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            core_lay.addWidget(core_desc)

            self._add_engine_selectors(core_lay)

            div = QFrame()
            div.setFixedHeight(1)
            div.setStyleSheet('background: #F2EFEA;')
            core_lay.addWidget(div)

            simple_items = [
                ('菜单预测', '开启翻译缓存后本地记住菜单文字、译文、位置和指纹，不保存截图。清除缓存可删除记录',
                    'menu_prediction', True, True),
                ('显卡加速 OCR (DirectML)', '使用独显/核显加速 RapidOCR 日文模型识别，兼顾高精度与低延迟',
                    'use_directml', True, _DIRECTML_AVAILABLE),
                ('翻译结果缓存', 'SQLite 持久化缓存翻译结果，重复内容 0 延迟',
                    'enable_cache', True, _CACHE_AVAILABLE),
                ('过滤 URL/代码', '过滤 URL、路径、代码符号等无意义内容',
                    'filter_url_meaningless', True, True),
            ]
            for title, desc, key, default, dep_ok in simple_items:
                row = QHBoxLayout()
                row.setSpacing(10)
                t_col = QVBoxLayout()
                t_col.setSpacing(2)
                tl = QLabel(tr(title))
                tl.setFont(ui_font(10.0, QFont.Bold))
                tl.setStyleSheet('color: #0F172A;')
                dl = QLabel(tr(desc))
                dl.setFont(ui_font(9.5, QFont.Medium))
                dl.setStyleSheet('color: #78716C;')
                dl.setWordWrap(True)
                dl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
                t_col.addWidget(tl)
                t_col.addWidget(dl)
                row.addLayout(t_col, 1)
                cb = AnimatedToggleSwitch(checked=bool(config.get(key, default)))
                if not dep_ok:
                    cb.setEnabled(False)
                    cb.setToolTip(tr('依赖模块未安装，无法启用'))
                cb.toggled.connect(lambda b, k=key: self._on_perf_toggle(k, b))
                row.addWidget(cb, 0, Qt.AlignVCenter)
                core_lay.addLayout(row)
                if key == 'enable_cache':
                    self._add_cache_manage_bar(core_lay)

            c.addWidget(core_card)

            tip = QLabel(tr(
                '当前为简约模式，已内置《蓝色星原》最优默认参数并隐藏底层微调项；'
                '如需精细调节，请在左下角切换至「专业」模式。'
            ))
            tip.setFont(ui_font(9.5, QFont.Medium))
            tip.setStyleSheet('color: #A8A29E;')
            tip.setWordWrap(True)
            tip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            c.addWidget(tip)
            c.addStretch()
            return

        # ========== 基础开关分组卡片（4 合 1 暖石细线分隔，减少卡片视觉噪音） ==========
        items = [
            ('OCR 预热', '启动后台线程提前加载 OCR 模型，避免首次翻译卡顿',
                'ocr_warmup', True),
            ('画面变化检测', '全屏模式下仅在画面变化时重新翻译，节省资源',
                'frame_hash', True),
            ('动态循环间隔', '根据处理速度动态调整截图间隔',
                'dyn_interval', True),
            ('过滤 URL/代码', '过滤 URL、路径、代码符号等无意义内容',
                'filter_url_meaningless', True),
        ]

        base_card = self._make_card()
        base_lay = QVBoxLayout(base_card)
        base_lay.setContentsMargins(18, 14, 18, 14)
        base_lay.setSpacing(12)
        for idx_i, (title, desc, key, default) in enumerate(items):
            if idx_i > 0:
                div = QFrame()
                div.setFixedHeight(1)
                div.setStyleSheet('background: #F2EFEA;')
                base_lay.addWidget(div)
            row = QHBoxLayout()
            row.setSpacing(14)
            txt_col = QVBoxLayout()
            txt_col.setSpacing(2)
            t_lbl = QLabel(tr(title))
            t_lbl.setFont(ui_font(10.2, QFont.Bold))
            t_lbl.setStyleSheet('color: #0F172A;')
            d_lbl = QLabel(tr(desc))
            d_lbl.setFont(ui_font(9.5, QFont.Medium))
            d_lbl.setStyleSheet('color: #78716C;')
            d_lbl.setWordWrap(True)
            d_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            txt_col.addWidget(t_lbl)
            txt_col.addWidget(d_lbl)
            row.addLayout(txt_col, 1)

            cb = AnimatedToggleSwitch(checked=config.get(key, default))
            cb.toggled.connect(lambda b, k=key: self._on_perf_toggle(k, b))
            row.addWidget(cb, 0, Qt.AlignVCenter)
            base_lay.addLayout(row)
        c.addWidget(base_card)

        # ========== 截图与识别引擎 ==========
        gold_card = self._make_card()
        gold_lay = QVBoxLayout(gold_card)
        gold_lay.setContentsMargins(18, 16, 18, 16)
        gold_lay.setSpacing(10)

        gold_title_row = QHBoxLayout()
        gold_title_row.setSpacing(8)
        gold_title = QLabel(tr('截图与识别引擎'))
        gold_title.setFont(ui_font(11.0, QFont.Bold))
        gold_title.setStyleSheet('color: #0F172A;')
        gold_title_row.addWidget(gold_title)
        gold_title_row.addStretch()
        self._add_engine_status_badges(gold_title_row)
        gold_lay.addLayout(gold_title_row)

        gold_desc = QLabel(tr(
            '通过 DXGI 高速截图、本地 OCR 识别、局部脏矩形增量更新与 SQLite 缓存，'
            '在全屏和游戏窗口模式下实现「固定 UI 稳住不闪 + 详情实时刷新」。'
        ))
        gold_desc.setFont(ui_font(9.5, QFont.Medium))
        gold_desc.setStyleSheet('color: #78716C;')
        gold_desc.setWordWrap(True)
        gold_desc.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        gold_lay.addWidget(gold_desc)

        self._add_engine_selectors(gold_lay)

        # 黄金级引擎开关项（内联卡片）
        gold_items = [
            ('菜单预测', '开启翻译缓存后本地记住菜单文字、译文、位置和指纹，不保存截图。清除缓存可删除记录',
                'menu_prediction', True, True),
            ('显卡加速 OCR (DirectML)', '使用独显/核显加速 RapidOCR，免去纯 CPU 高耗时推理',
                'use_directml', True, _DIRECTML_AVAILABLE),
            ('翻译结果缓存', 'SQLite 持久化缓存翻译结果，重复内容 0 延迟',
                'enable_cache', True, _CACHE_AVAILABLE),
            ('增量 OCR（脏矩形）', '全屏与游戏窗口均生效：固定 UI 不重算，仅刷新像素变化区域',
                'enable_incremental_ocr', True, True),
            ('多尺度识别', '低分辨率快速检测 + 小字体区域高清重识别（RapidOCR CPU 模式）',
                'enable_multi_scale', True, _ADV_OCR_AVAILABLE),
            ('时空滤波', '连续多帧确认文本稳定性，过滤 OCR 单帧抖动',
                'enable_temporal_filter', True, _ADV_OCR_AVAILABLE),
        ]
        for title, desc, key, default, dep_ok in gold_items:
            row = QHBoxLayout()
            row.setSpacing(10)
            t_col = QVBoxLayout()
            t_col.setSpacing(2)
            tl = QLabel(tr(title))
            tl.setFont(ui_font(10.0, QFont.Bold))
            tl.setStyleSheet('color: #0F172A;')
            dl = QLabel(tr(desc))
            dl.setFont(ui_font(9.5, QFont.Medium))
            dl.setStyleSheet('color: #78716C;')
            dl.setWordWrap(True)
            dl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            t_col.addWidget(tl)
            t_col.addWidget(dl)
            row.addLayout(t_col, 1)
            cb = AnimatedToggleSwitch(checked=bool(config.get(key, default)))
            if not dep_ok:
                cb.setEnabled(False)
                cb.setToolTip(tr('依赖模块未安装，无法启用'))
            cb.toggled.connect(lambda b, k=key: self._on_perf_toggle(k, b))
            row.addWidget(cb, 0, Qt.AlignVCenter)
            gold_lay.addLayout(row)
            if key == 'enable_cache':
                self._add_cache_manage_bar(gold_lay)

        # 黄金级引擎参数滑块
        self._add_slider_to_layout(gold_lay, tr('时空滤波确认帧数'),
            'temporal_confirm_frames', 1, 5, 2, 1,
            fmt=lambda v: tr('{v}帧', v=v),
            tip=tr('连续多少帧识别到相同文本才输出；1=立即输出，3=最稳定但延迟略增'))
        self._add_slider_to_layout(gold_lay, tr('脏矩形网格大小'),
            'dirty_block_size', 16, 64, 32, 4,
            fmt=lambda v: f'{v}px',
            tip=tr('增量 OCR 的检测网格大小；越小越精细但 CPU 占用更高'))
        self._add_slider_to_layout(gold_lay, tr('脏矩形 MAD 阈值'),
            'dirty_threshold', 3, 20, 8, 1,
            fmt=lambda v: str(v),
            tip=tr('像素差均值超过此值才判定为变化；越小越敏感，越大越抗噪'))
        self._add_slider_to_layout(gold_lay, tr('多尺度检测宽度'),
            'multi_scale_detect_width', 480, 960, 640, 32,
            fmt=lambda v: f'{v}px',
            tip=tr('低分辨率检测阶段的目标宽度；越小越快但可能漏小字'))

        c.addWidget(gold_card)

        # ========== OCR 全屏参数 ==========
        ocr_fs_card = self._make_card()
        ocr_fs_lay = QVBoxLayout(ocr_fs_card)
        ocr_fs_lay.setContentsMargins(18, 16, 18, 16)
        ocr_fs_lay.setSpacing(10)
        fs_title = QLabel(tr('OCR 参数 - 全屏模式'))
        fs_title.setFont(ui_font(11.0, QFont.Bold))
        fs_title.setStyleSheet('color: #0F172A;')
        ocr_fs_lay.addWidget(fs_title)

        # 全屏分辨率上限
        self._add_slider_to_layout(ocr_fs_lay, tr('分辨率上限 (像素)'),
            'ocr_max_width', 768, 1536, 1280, 64,
            fmt=lambda v: f'{v}px',
            tip=tr('更小 = 更快，但可能降低小字识别率；1088~1280 为推荐范围'))

        # 全屏 box_thresh
        self._add_slider_to_layout(ocr_fs_lay, tr('检测阈值 (box_thresh)'),
            'ocr_box_thresh', 30, 80, 55, 1,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('越高 = 越快但可能漏字；0.50~0.65 为推荐范围'))

        # 全屏 unclip_ratio
        self._add_slider_to_layout(ocr_fs_lay, tr('框扩展比 (unclip_ratio)'),
            'ocr_unclip_ratio', 10, 25, 15, 1,
            fmt=lambda v: f'{v/10:.1f}',
            tip=tr('检测框扩展倍数；1.5~2.0 为推荐范围'))

        # 全屏 text_score
        self._add_slider_to_layout(ocr_fs_lay, tr('文本置信度 (text_score)'),
            'ocr_text_score', 30, 70, 45, 1,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('低于此值的识别结果被过滤；0.40~0.55 为推荐范围'))

        # OCR 置信度过滤阈值
        self._add_slider_to_layout(ocr_fs_lay, tr('结果过滤阈值 (conf)'),
            'ocr_conf_threshold', 20, 70, 40, 1,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('OCR 置信度低于此值的结果被丢弃；0.30~0.50 为推荐范围'))

        c.addWidget(ocr_fs_card)

        # ========== OCR 字幕参数 ==========
        ocr_sub_card = self._make_card()
        ocr_sub_lay = QVBoxLayout(ocr_sub_card)
        ocr_sub_lay.setContentsMargins(18, 16, 18, 16)
        ocr_sub_lay.setSpacing(10)
        sub_title = QLabel(tr('OCR 参数 - 字幕模式（选区/窗口）'))
        sub_title.setFont(ui_font(11.0, QFont.Bold))
        sub_title.setStyleSheet('color: #0F172A;')
        ocr_sub_lay.addWidget(sub_title)

        # 字幕分辨率上限
        self._add_slider_to_layout(ocr_sub_lay, tr('分辨率上限 (像素)'),
            'ocr_max_width_subtitle', 512, 1152, 896, 64,
            fmt=lambda v: f'{v}px',
            tip=tr('字幕区域小，640~960px 足够且更快'))

        # 字幕 box_thresh
        self._add_slider_to_layout(ocr_sub_lay, tr('检测阈值 (box_thresh)'),
            'ocr_box_thresh_subtitle', 40, 85, 60, 1,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('字幕字体大，可用高阈值加速；0.60~0.70 为推荐范围'))

        # 字幕 unclip_ratio
        self._add_slider_to_layout(ocr_sub_lay, tr('框扩展比 (unclip_ratio)'),
            'ocr_unclip_ratio_subtitle', 10, 25, 14, 1,
            fmt=lambda v: f'{v/10:.1f}',
            tip=tr('字幕字体大，减少框扩展加速；1.3~1.8 为推荐范围'))

        # 字幕 text_score
        self._add_slider_to_layout(ocr_sub_lay, tr('文本置信度 (text_score)'),
            'ocr_text_score_subtitle', 35, 75, 48, 1,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('0.45~0.55 为推荐范围'))

        c.addWidget(ocr_sub_card)

        # ========== 循环速度 ==========
        speed_card = self._make_card()
        speed_lay = QVBoxLayout(speed_card)
        speed_lay.setContentsMargins(18, 16, 18, 16)
        speed_lay.setSpacing(10)
        speed_title = QLabel(tr('循环速度'))
        speed_title.setFont(ui_font(11.0, QFont.Bold))
        speed_title.setStyleSheet('color: #0F172A;')
        speed_lay.addWidget(speed_title)

        # 字幕模式循环间隔
        self._add_slider_to_layout(speed_lay, tr('字幕模式循环间隔 (ms)'),
            'subtitle_interval_ms', 100, 500, 100, 10,
            fmt=lambda v: f'{v}ms',
            tip=tr('选区/窗口模式的基础检测间隔；越小越快但 CPU 占用越高'))

        # 全屏模式循环间隔
        self._add_slider_to_layout(speed_lay, tr('全屏模式循环间隔 (ms)'),
            'fullscreen_interval_ms', 100, 1000, 150, 10,
            fmt=lambda v: f'{v}ms',
            tip=tr('全屏模式的基础检测间隔'))

        # 画面变化敏感度
        self._add_slider_to_layout(speed_lay, tr('画面变化敏感度 (MAD阈值)'),
            'frame_hash_threshold', 2, 15, 4, 1,
            fmt=lambda v: str(v),
            tip=tr('全屏模式专用；越小越敏感（2=极敏感，8=迟钝）；字幕模式跳过此检测'))

        # 帧确认数
        self._add_slider_to_layout(speed_lay, tr('帧确认数'),
            'frame_confirm_frames', 1, 5, 2, 1,
            fmt=lambda v: tr('{v}帧', v=v),
            tip=tr('连续多少帧变化才触发翻译；1=立即触发，2=避免单帧噪声；字幕模式固定为1'))

        c.addWidget(speed_card)

        # ========== 段落合并 ==========
        merge_card = self._make_card()
        merge_lay = QVBoxLayout(merge_card)
        merge_lay.setContentsMargins(18, 16, 18, 16)
        merge_lay.setSpacing(10)
        merge_title = QLabel(tr('段落合并算法'))
        merge_title.setFont(ui_font(11.0, QFont.Bold))
        merge_title.setStyleSheet('color: #0F172A;')
        merge_lay.addWidget(merge_title)

        # 相对行距合并阈值
        self._add_slider_to_layout(merge_lay, tr('相对行距阈值 (rel_gap)'),
            'merge_rel_gap', 50, 200, 120, 5,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('行距/行高的最大比值；1.0=紧贴，1.5=宽松，2.0=极宽松；越大越容易合并'))

        # 硬断阈值
        self._add_slider_to_layout(merge_lay, tr('硬断阈值 (hard_cut)'),
            'merge_hard_cut_gap', 150, 350, 200, 10,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('行距超过此值时绝对断开；应大于相对行距阈值'))

        # 左缩进差
        self._add_slider_to_layout(merge_lay, tr('左缩进差阈值 (rel_indent)'),
            'merge_rel_indent', 50, 300, 150, 10,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('左缩进差/行高的最大比值；1.5=允许1.5倍行高的缩进差'))

        # 字号差
        self._add_slider_to_layout(merge_lay, tr('字号差阈值 (size_diff)'),
            'merge_size_diff', 20, 80, 40, 5,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('相邻行字号差最大比值；0.4=允许40%字号差异'))

        # x重叠
        self._add_slider_to_layout(merge_lay, tr('水平重叠阈值 (x_overlap)'),
            'merge_x_overlap', 20, 80, 45, 5,
            fmt=lambda v: f'{v/100:.2f}',
            tip=tr('相邻行水平重叠最小比值；0.45=需45%重叠才合并'))

        c.addWidget(merge_card)

        c.addStretch()

    def _add_slider_to_layout(self, layout, title, config_key, min_val, max_val, default, step, fmt=None, tip=None):
        """通用滑块组件：添加到指定 layout

        Args:
            layout: 目标 QVBoxLayout
            title: 显示标题
            config_key: config 字典中的键名
            min_val, max_val, default, step: 滑块参数
            fmt: 格式化函数 v -> str
            tip: 提示文字
        """
        row = QHBoxLayout()
        row.setSpacing(10)
        lbl = QLabel(title)
        lbl.setFont(ui_font(9.8, QFont.Medium))
        lbl.setStyleSheet('color: #44403C;')
        lbl.setWordWrap(True)
        lbl.setMinimumWidth(140)
        lbl.setMaximumWidth(166)
        slider = NoWheelSlider(Qt.Horizontal)
        slider.setMinimum(min_val)
        slider.setMaximum(max_val)
        slider.setSingleStep(step)
        cur_val = int(config.get(config_key, default))
        slider.setValue(cur_val)
        val_lbl = QLabel(fmt(cur_val) if fmt else str(cur_val))
        val_lbl.setMinimumWidth(64)
        val_lbl.setFixedHeight(28)
        val_lbl.setAlignment(Qt.AlignCenter)
        val_lbl.setFont(mono_font(9.5, QFont.Bold))
        val_lbl.setStyleSheet('''
            color: #B55E31;
            background: #FDF5EE; border: 1px solid #F5D8C0;
            padding: 0 8px; border-radius: 7px;
        ''')

        def on_change(v):
            val_lbl.setText(fmt(v) if fmt else str(v))
            config[config_key] = v
            save_config(config)

        slider.valueChanged.connect(on_change)
        row.addWidget(lbl)
        row.addWidget(slider, 1)
        row.addWidget(val_lbl)
        layout.addLayout(row)

        if tip:
            tip_lbl = QLabel(tip)
            tip_lbl.setFont(ui_font(9.3, QFont.Medium))
            tip_lbl.setStyleSheet('color: #A8A29E;')
            tip_lbl.setWordWrap(True)
            tip_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            layout.addWidget(tip_lbl)

    def _on_perf_toggle(self, key, value):
        config[key] = value
        save_config(config)
        if key in ('menu_prediction', 'enable_cache'):
            reset_dedup_state()
        if key == 'use_directml':
            reset_ocr_engine()
            reset_dedup_state()
            self._refresh_ocr_gpu_model_bar()

    def _add_cache_manage_bar(self, target_layout):
        """在翻译结果缓存开关下方添加当前缓存大小展示与清除按钮条"""
        bar = QFrame()
        bar.setObjectName('cacheManageBar')
        bar.setStyleSheet(
            'QFrame#cacheManageBar { background: #F8F6F3; border: 1px solid #EAE6E1; border-radius: 10px; }'
        )
        bar_lay = QHBoxLayout(bar)
        bar_lay.setContentsMargins(12, 8, 10, 8)
        bar_lay.setSpacing(10)

        self._cache_size_label = QLabel('')
        self._cache_size_label.setFont(ui_font(9.5, QFont.Medium))
        self._cache_size_label.setStyleSheet('color: #44403C; background: transparent; border: none;')
        self._cache_size_label.setWordWrap(True)
        bar_lay.addWidget(self._cache_size_label, 1)

        self._clear_cache_btn = AnimatedSecondaryButton(tr('清除缓存'), variant='danger_ghost', radius=8)
        self._clear_cache_btn.setFont(ui_font(9.5, QFont.Bold))
        self._clear_cache_btn.setFixedHeight(30)
        self._clear_cache_btn.clicked.connect(self._on_clear_cache_clicked)
        bar_lay.addWidget(self._clear_cache_btn, 0, Qt.AlignVCenter)

        target_layout.addWidget(bar)
        self._refresh_cache_stats()

    def _refresh_cache_stats(self):
        """刷新翻译结果缓存大小与条目数显示"""
        if self._cache_size_label is None or self._clear_cache_btn is None:
            return
        if not _CACHE_AVAILABLE:
            self._cache_size_label.setText(tr('当前缓存：不可用'))
            self._clear_cache_btn.setEnabled(False)
            self._clear_cache_btn.setToolTip('')
            return
        try:
            from foxo.translate_cache import stats as cache_stats
            cs = cache_stats()
            self._cache_size_label.setText(
                tr('当前缓存：{size}（{entries} 条）', size=cs['size_text'], entries=cs['entries'])
            )
            has_cache = (cs.get('entries', 0) > 0) or (cs.get('size_bytes', 0) > 0)
            self._clear_cache_btn.setEnabled(has_cache)
            self._clear_cache_btn.setToolTip('' if has_cache else tr('当前暂无可清除的缓存'))
        except Exception:
            self._cache_size_label.setText(tr('当前缓存：不可用'))
            self._clear_cache_btn.setEnabled(False)
            self._clear_cache_btn.setToolTip('')

    def _on_clear_cache_clicked(self):
        """点击清除缓存：明确提示危害与影响，经用户二次确认后再清空"""
        if not _CACHE_AVAILABLE:
            return
        try:
            from foxo.translate_cache import stats as cache_stats, clear as clear_cache
            cs = cache_stats()
        except Exception as e:
            _show_message_box(
                self,
                QMessageBox.Warning,
                tr('清除失败'),
                tr('清除翻译缓存时出错：{err}', err=str(e)),
                QMessageBox.Ok,
                QMessageBox.Ok,
            )
            return

        if cs.get('entries', 0) == 0 and cs.get('size_bytes', 0) == 0:
            self._refresh_cache_stats()
            return

        risk_msg = tr(
            '当前缓存：{size}（共 {entries} 条记录）。\n\n'
            '清除翻译缓存会带来以下影响与风险：\n'
            '1. 历史译文全部丢失：已缓存的游戏文本需要重新请求翻译，无法再 0 延迟直接复用。\n'
            '2. 翻译速度明显变慢：再次进入相同游戏界面或对话时，需重新等待网络与 AI 响应，画面刷新延迟增加。\n'
            '3. 增加接口费用与额度消耗：使用付费 AI API（按 Token 计费）或有每日额度限制的免费翻译源时，重复内容将重新计费或扣减额度。\n'
            '4. 不可撤销：缓存数据库清空后无法恢复（不影响游戏词库包与软件设置）。\n\n'
            '确定要继续清除吗？',
            size=cs['size_text'],
            entries=cs['entries'],
        )
        confirm = _show_message_box(
            self,
            QMessageBox.Warning,
            tr('确认清除翻译结果缓存？'),
            risk_msg,
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if confirm != QMessageBox.Yes:
            return

        try:
            clear_cache()
            clear_translation_memory()
            reset_dedup_state()
        except Exception as e:
            self._refresh_cache_stats()
            _show_message_box(
                self,
                QMessageBox.Warning,
                tr('清除失败'),
                tr('清除翻译缓存时出错：{err}', err=str(e)),
                QMessageBox.Ok,
                QMessageBox.Ok,
            )
            return

        self._refresh_cache_stats()
        _show_message_box(
            self,
            QMessageBox.Information,
            tr('缓存已清除'),
            tr(
                '翻译结果缓存已清空，已释放 {size}（原 {entries} 条记录）。',
                size=cs['size_text'],
                entries=cs['entries'],
            ),
            QMessageBox.Ok,
            QMessageBox.Ok,
        )

    def _on_capture_engine_change(self, engine_key, checked):
        """截图引擎切换：dxgi / mss（两种截图方式均支持脏矩形局部增量 OCR）"""
        if not checked:
            return
        if config.get('capture_engine') == 'wgc':
            from foxo.wgc_capture import release_wgc_capture
            release_wgc_capture()
        config['capture_engine'] = engine_key
        save_config(config)

    # ============== 界面页 ==============

    def _build_ui_tab(self):
        c = self.content_container

        from foxo.i18n import SUPPORTED_LANGS
        language = QComboBox()
        for code, name in SUPPORTED_LANGS.items():
            language.addItem(name, code)
        language.setCurrentIndex(language.findData(config.get('language', 'zh')))
        def save_language(index):
            config['language'] = language.itemData(index)
            save_config(config)
        language.currentIndexChanged.connect(save_language)
        c.addWidget(QLabel(tr('界面语言（重启后生效）')))
        c.addWidget(language)
        from foxo.ui.theme import get_ui_theme, set_ui_theme
        theme = QComboBox()
        theme.addItem(tr('经典'), 'classic')
        theme.addItem(tr('浅暖杏'), 'soft_porcelain')
        theme.setCurrentIndex(theme.findData(get_ui_theme()))
        theme.currentIndexChanged.connect(lambda i: set_ui_theme(theme.itemData(i)))
        c.addWidget(QLabel(tr('界面配色')))
        c.addWidget(theme)
        logs = QCheckBox(tr('本地诊断日志（重启后生效）'))
        logs.setChecked(bool(config.get('diagnostic_logging')))
        def toggle_logs(checked):
            config['diagnostic_logging'] = checked
            save_config(config)
        logs.toggled.connect(toggle_logs)
        c.addWidget(logs)
        clip = QCheckBox(tr('F10 剪贴板中译日，未命中词库时发送给 AI（重启后生效）'))
        clip.setChecked(config.get('clipboard_enabled') is True)
        def toggle_clip(checked):
            config['clipboard_enabled'] = checked
            save_config(config)
        clip.toggled.connect(toggle_clip)
        c.addWidget(clip)

        # 翻译弹层样式
        style_card = self._make_card()
        s_lay = QVBoxLayout(style_card)
        s_lay.setContentsMargins(18, 16, 18, 16)
        s_lay.setSpacing(10)

        t = QLabel(tr('翻译弹层样式'))
        t.setFont(ui_font(11.0, QFont.Bold))
        t.setStyleSheet('color: #0F172A;')
        s_lay.addWidget(t)

        # 原位底色采样融合 + 显示边框 + 匹配原字体大小（AnimatedToggleSwitch）
        for label_txt, cfg_key, default_val in [
            (tr('原位底色采样融合'), 'adaptive_overlay_color', True),
            (tr('显示弹层边框'), 'overlay_show_border', False),
            (tr('匹配原字体大小'), 'match_original_font', True),
        ]:
            row_cb = QHBoxLayout()
            row_cb.setContentsMargins(0, 3, 0, 3)
            row_cb.setSpacing(10)
            lbl_cb = QLabel(label_txt)
            lbl_cb.setMinimumHeight(26)
            lbl_cb.setFont(ui_font(10.0, QFont.Medium))
            lbl_cb.setStyleSheet('color: #44403C;')
            lbl_cb.setMinimumWidth(156)
            cb_item = AnimatedToggleSwitch(checked=bool(config.get(cfg_key, default_val)))
            cb_item.toggled.connect(lambda v, k=cfg_key: (
                config.__setitem__(k, v),
                save_config(config),
            ))
            row_cb.addWidget(lbl_cb)
            row_cb.addStretch()
            row_cb.addWidget(cb_item)
            s_lay.addLayout(row_cb)

        # 背景不透明度
        self._add_slider_to_layout(s_lay, tr('背景不透明度'),
            'overlay_opacity', 30, 100, 85, 1,
            fmt=lambda v: f'{v}%',
            tip=tr('弹层背景透明度，值越大越不透明；85% 为默认'))

        # 字号比例
        self._add_slider_to_layout(s_lay, tr('字号比例'),
            'font_scale', 50, 150, 72, 1,
            fmt=lambda v: f'{v}%',
            tip=tr('翻译文字大小缩放；100% = 与原字号完全一致'))

        if self._is_pro_mode():
            # 背景圆角
            self._add_slider_to_layout(s_lay, tr('背景圆角'),
                'overlay_border_radius', 0, 20, 5, 1,
                fmt=lambda v: f'{v}px',
                tip=tr('弹层背景圆角大小；0 = 直角，10 = 中等圆角'))

            # 水平 padding
            self._add_slider_to_layout(s_lay, tr('水平边距 (X)'),
                'overlay_pad_x', 4, 30, 14, 1,
                fmt=lambda v: f'{v}px',
                tip=tr('弹层左右内边距；值越大越宽'))

            # 垂直 padding
            self._add_slider_to_layout(s_lay, tr('垂直边距 (Y)'),
                'overlay_pad_y', 2, 30, 12, 1,
                fmt=lambda v: f'{v}px',
                tip=tr('弹层上下内边距；值越大越高'))

            # 弹层最小间距
            self._add_slider_to_layout(s_lay, tr('弹层最小间距'),
                'overlay_min_gap', 0, 30, 4, 1,
                fmt=lambda v: f'{v}px',
                tip=tr('相邻弹层之间的最小距离；防止叠加'))

            # 位置容差（复用）
            self._add_slider_to_layout(s_lay, tr('位置复用容差'),
                'overlay_pos_tolerance', 10, 80, 30, 2,
                fmt=lambda v: f'{v}px',
                tip=tr('同位置文字判定距离；值越大越容易复用旧标签（减少闪烁）'))
        else:
            ui_tip = QLabel(tr(
                '简约模式已隐藏圆角、边距与位置容差等微调项，可在左下角切换至「专业」模式调节。'
            ))
            ui_tip.setFont(ui_font(9.5, QFont.Medium))
            ui_tip.setStyleSheet('color: #A8A29E;')
            ui_tip.setWordWrap(True)
            ui_tip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
            s_lay.addWidget(ui_tip)

        c.addWidget(style_card)

        # 界面动效强度
        motion_card = self._make_card()
        m_lay = QVBoxLayout(motion_card)
        m_lay.setContentsMargins(18, 16, 18, 16)
        m_lay.setSpacing(10)

        mt = QLabel(tr('界面动效'))
        mt.setFont(ui_font(11.0, QFont.Bold))
        mt.setStyleSheet('color: #0F172A;')
        m_lay.addWidget(mt)

        m_row = QHBoxLayout()
        m_row.setSpacing(12)
        m_lbl = QLabel(tr('动效强度'))
        m_lbl.setFont(ui_font(10.0, QFont.Medium))
        m_lbl.setStyleSheet('color: #44403C;')
        m_lbl.setMinimumWidth(96)

        self._motion_seg_control = AnimatedSegmentedControl(
            [
                ('performance', tr('轻快')),
                ('balanced', tr('均衡')),
                ('comfort', tr('丰富')),
            ],
            current_key=get_motion_level(),
            height=36,
            font_size=9.5,
            radius=10.0,
        )
        self._motion_seg_control.changed.connect(lambda lvl: set_motion_level(lvl, persist=True))
        m_row.addWidget(m_lbl)
        m_row.addWidget(self._motion_seg_control, 1)
        m_lay.addLayout(m_row)

        m_tip = QLabel(tr('调节页面切换、平滑滚动、卡片与按钮的动效丰富度'))
        m_tip.setFont(ui_font(9.3, QFont.Medium))
        m_tip.setStyleSheet('color: #A8A29E;')
        m_tip.setWordWrap(True)
        m_tip.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        m_lay.addWidget(m_tip)

        c.addWidget(motion_card)

        # 快捷方式说明
        sc_card = self._make_card()
        sc_lay = QVBoxLayout(sc_card)
        sc_lay.setContentsMargins(18, 16, 18, 16)
        sc_lay.setSpacing(10)

        st = QLabel(tr('快捷键'))
        st.setFont(ui_font(11.0, QFont.Bold))
        st.setStyleSheet('color: #0F172A;')
        sc_lay.addWidget(st)

        for sc, desc in [
            ('F6', tr('开始/停止翻译')),
            ('F7', tr('显示/隐藏覆盖层（游戏内一键隐身）')),
            ('F8', tr('立即强制刷新当前画面翻译')),
            ('Esc', tr('停止当前翻译任务')),
        ]:
            r = QHBoxLayout()
            r.setSpacing(10)
            k_lbl = QLabel(sc)
            k_lbl.setFont(mono_font(9.5, QFont.Bold))
            k_lbl.setAlignment(Qt.AlignCenter)
            k_lbl.setStyleSheet('''
                color: #B55E31; background: #FDF5EE; border: 1px solid #F5D8C0;
                padding: 2px 8px; border-radius: 6px;
            ''')
            k_lbl.setFixedSize(50, 26)
            d_lbl = QLabel(desc)
            d_lbl.setFont(ui_font(10.0, QFont.Medium))
            d_lbl.setStyleSheet('color: #78716C;')
            r.addWidget(k_lbl)
            r.addWidget(d_lbl)
            r.addStretch()
            sc_lay.addLayout(r)
        c.addWidget(sc_card)

        c.addStretch()

    # ============== 恢复默认设置 ==============

    def _on_factory_reset(self):
        from PySide6.QtWidgets import QMessageBox

        # 1. 二次确认
        confirm = _show_message_box(
            self,
            QMessageBox.Warning,
            tr('确认恢复出厂设置？'),
            tr('此操作将清空所有设置和翻译缓存。\n\n请确认：\n• 所有翻译源 API 密钥将被删除\n• 所有自定义参数将恢复默认\n• 翻译缓存数据库将清空\n\n此操作无法撤销，是否继续？'),
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if confirm != QMessageBox.Yes:
            return

        # 2. 清空 config 到纯默认值
        import copy
        defaults = copy.deepcopy(DEFAULT_CONFIG)
        self.update_cdk = ''
        self.cloud_ocr_key = ''
        self.baidu_relay_token = ''
        clear_translation_memory()
        reset_dedup_state()
        config.clear()
        config.update(defaults)
        save_config(config)
        self._settings_mode = config.get('settings_mode', 'simple')
        if hasattr(self, '_mode_seg_control') and self._mode_seg_control is not None:
            self._mode_seg_control.set_current(self._settings_mode, animate=True)
        self.current_provider = config.get('translation_source', 'ai')

        # 3. 清空 SQLite 翻译缓存
        try:
            from foxo.translate_cache import clear as clear_cache
            clear_cache()
        except Exception:
            pass

        # 4. 清空游戏词典（内存中的）
        try:
            from foxo.config import game_dict as _gd
            _gd.clear()
        except Exception:
            pass

        # 5. 刷新当前设置面板，让 UI 显示默认值
        self._switch_tab(self._current_tab)

        # 6. 提示完成（不重启）
        _show_message_box(
            self,
            QMessageBox.Information,
            tr('已恢复出厂设置'),
            tr('所有设置已恢复为默认值。'),
            QMessageBox.Ok,
            QMessageBox.Ok
        )


# ============================================================
# 无边框应用窗口选择器
# ============================================================

class _WindowPickerDialog(QDialog):
    """Foxo 统一样式无边框圆角应用窗口选择器"""

    def __init__(self, parent=None, logo_icon=None):
        super().__init__(parent)
        self._drag_pos = None
        self._first_show_animated = False
        self.setWindowTitle(tr('选择应用窗口'))
        if logo_icon is not None:
            self.setWindowIcon(logo_icon)
        self.setWindowFlags(Qt.Dialog | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setWindowModality(Qt.ApplicationModal)
        self.setFixedSize(480 + 36, 440 + 36)
        self.setFont(ui_font(10.0, QFont.Medium))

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
            anim = getattr(self, '_win_motion_anim', None)
            if anim is not None:
                try:
                    anim.stop()
                except Exception:
                    pass
                self._win_motion_anim = None
                self.setWindowOpacity(1.0)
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


# ============================================================
# 主窗口
# ============================================================

class SettingsWindow(QWidget):
    update_hint = Signal(str)
    clipboard_done = Signal(str, dict)

    def __init__(self):
        super().__init__()
        self.overlay = TranslationOverlay()
        self.running = False
        self.worker = None
        self._retiring_workers = set()
        self._last_error_toast = ('', 0.0)
        self._drag_pos = None
        self.target_hwnd = None
        self.target_pid = None
        self.region = None
        self.region_selector = None
        self.mode = 'fullscreen'
        self.logo_icon = load_logo_icon(256)
        self.logo_icon_tight = load_logo_icon_tight(64)
        self.setWindowIcon(self.logo_icon)
        self.initUI()
        self.init_tray()
        self._init_global_hotkeys()
        QTimer.singleShot(100, self._preload_ocr)

    def _translate_clipboard(self):
        from PySide6.QtWidgets import QApplication
        from foxo.clipboard_translate import translate_clipboard_text, is_recent_clipboard_output
        if self._clip_closed or self._clip_busy or config.get('clipboard_enabled') is not True:
            return
        original = QApplication.clipboard().text()
        if not original.strip() or is_recent_clipboard_output(original):
            return
        self._clip_busy = True
        def translate():
            try:
                result = translate_clipboard_text(original)
            except Exception:
                result = {'ok': False}
            if not self._clip_closed:
                self.clipboard_done.emit(original, result)
        threading.Thread(target=translate, daemon=True).start()

    def _finish_clipboard(self, original, result):
        from PySide6.QtWidgets import QApplication
        self._clip_busy = False
        if self._clip_closed or not config.get('clipboard_enabled'):
            return
        clipboard = QApplication.clipboard()
        if clipboard.text() != original:
            return
        if result.get('ok') and result.get('translated'):
            clipboard.setText(result['translated'])
        else:
            self.tray.showMessage('Foxo', result.get('error') or tr('剪贴板翻译失败'))

    def _init_global_hotkeys(self):
        from PySide6.QtWidgets import QApplication
        self._hotkey_mgr = GlobalHotkeyManager(self)
        self._hotkey_mgr.toggle_translate.connect(self.toggle_translation)
        self._hotkey_mgr.toggle_overlay.connect(self.toggle_overlay_visibility)
        self._hotkey_mgr.force_refresh.connect(self.force_refresh_translation)
        self._clip_busy = False
        self._clip_closed = False
        self._hotkey_mgr.clipboard_translate.connect(self._translate_clipboard)
        self.clipboard_done.connect(self._finish_clipboard)
        app = QApplication.instance()
        if app is not None:
            self._hotkey_mgr.register_defaults(app)

    def paintEvent(self, event):
        """自定义 paintEvent：彻底清除背景，避免 Windows 下透明窗口出现残影。

        关键要点：
          1. 不调用 super().paintEvent(event)：QWidget 的默认 paintEvent 会根据
             WA_OpaquePaintEvent / WA_NoSystemBackground 做系统级合成，而这些
             属性在 Windows DWM 下不一定可靠，容易留下"复制残影"。
          2. 只用 CompositionMode_Clear 把整窗画成全透明，子控件的 paintEvent
             会紧接着在上面正常绘制。
        """
        p = QPainter(self)
        # 清屏为全透明，不保留任何旧像素
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.fillRect(self.rect(), QBrush(QColor(0, 0, 0, 0)))
        p.end()

    def _preload_ocr(self):
        if not config.get('ocr_warmup', True):
            return
        try:
            import threading
            def _warmup():
                try:
                    from foxo.worker import _run_ocr_on_image
                    if not get_v5_rec_path():
                        return
                    import numpy as np
                    np.random.seed(42)
                    dummy = np.random.randint(0, 200, (640, 1152, 3), dtype=np.uint8)
                    _run_ocr_on_image(dummy, 'ja', 'window')
                except Exception as e:
                    print(f'[预热] OCR 预热失败: {e}')
            threading.Thread(target=_warmup, daemon=True).start()
        except Exception:
            pass

    def initUI(self):
        self.setWindowTitle(tr('Foxo'))
        self.setWindowFlags(Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setWindowIcon(self.logo_icon)
        self.setAttribute(Qt.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setAttribute(Qt.WA_PaintOnScreen, False)
        self._first_show_animated = False
        self._main_size = (568, 584)
        self._settings_size = (840, 732)
        self.setMinimumSize(568, 664)
        self.resize(*self._main_size)
        self.setFont(ui_font(10.0, QFont.Medium))

        self.setStyleSheet('''
            QWidget { background: transparent; }
            QToolTip {
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #DDD7D0;
                padding: 4px 8px;
            }
            QMenu {
                background-color: #FFFFFF;
                color: #0F172A;
                border: 1px solid #E6E0D8;
                padding: 5px;
            }
            QMenu::item {
                padding: 6px 14px;
                color: #0F172A;
                background: transparent;
                border-radius: 6px;
            }
            QMenu::item:selected {
                background-color: #FDF5EE;
                color: #B55E31;
            }
            QMenu::item:disabled { color: #A8A29E; }
            QMenu::separator {
                height: 1px;
                background: #EFECE7;
                margin: 4px 8px;
            }
        ''')

        # ========== 核心容器：自定义绘制圆角背景 + 外阴影 ==========
        self._container = _RoundedShadowFrame()
        container = self._container
        container.setObjectName('container')
        # _RoundedShadowFrame 自带 24px 阴影边距，内部内容布局只需要设置正常的 UI 边距
        # 注意：此处不设置 QSS 背景，背景已由 paintEvent 绘制

        # 把 container 放到主窗口上，使用独立 layout 居中
        outer_wrapper = QVBoxLayout(self)
        outer_wrapper.setContentsMargins(0, 0, 0, 0)
        outer_wrapper.setSpacing(0)
        outer_wrapper.addWidget(container)

        sm = container.SHADOW_MARGIN
        cl = QVBoxLayout(container)
        # 阴影边距（24px）+ 舒朗紧凑的 UI 内容内边距
        cl.setContentsMargins(sm + 20, sm + 16, sm + 20, sm + 16)
        cl.setSpacing(10)

        # ========== 顶部标题栏 ==========
        header = QHBoxLayout()
        header.setSpacing(12)

        # 品牌 logo （直接显示，不带外框）
        logo_inner = QLabel()
        logo_inner.setPixmap(self.logo_icon_tight.pixmap(44, 44))
        logo_inner.setAlignment(Qt.AlignCenter)
        logo_inner.setStyleSheet('background: transparent;')
        header.addWidget(logo_inner)

        # 文字区
        title_col = QVBoxLayout()
        title_col.setSpacing(1)
        app_name = QLabel(tr('Foxo'))
        app_name.setFont(ui_font(18.0, QFont.Bold))
        app_name.setStyleSheet('color: #0F172A; letter-spacing: 0.5px;')
        title_col.addWidget(app_name)

        tagline = QLabel(tr('日语 → 英语' if config.get('dest_lang') == 'en' else '日语 → 简体中文'))
        tagline.setFont(ui_font(10.0, QFont.Medium))
        tagline.setStyleSheet('color: #78716C;')
        title_col.addWidget(tagline)
        header.addLayout(title_col)

        header.addStretch()

        self.updates_button = QPushButton(tr('检查更新'))
        self.updates_button.clicked.connect(self._open_updates)
        self.update_hint.connect(self.updates_button.setText)
        header.addWidget(self.updates_button)

        # 顶部极简功能按钮组：设置（悬停旋齿） / 最小化到托盘 / 关闭
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        gear_btn = IconGhostButton('gear', tr('设置'))
        gear_btn.clicked.connect(self._show_settings)
        min_btn = IconGhostButton('minimize', tr('最小化到托盘'))
        min_btn.clicked.connect(self.minimize_to_tray)
        close_btn = IconGhostButton('close', tr('关闭'))
        close_btn.clicked.connect(self.close)
        btn_row.addWidget(gear_btn)
        btn_row.addWidget(min_btn)
        btn_row.addWidget(close_btn)
        header.addLayout(btn_row)

        cl.addLayout(header)

        # 极细渐变分隔线
        deco = QFrame()
        deco.setFixedHeight(1)
        deco.setStyleSheet('background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 transparent, stop:0.15 #EAE6E1, stop:0.85 #EAE6E1, stop:1 transparent);')
        cl.addWidget(deco)

        # ========== 翻译模式 ==========
        sub_row = QHBoxLayout()
        sub_row.setSpacing(6)
        sub = QLabel(tr('选择翻译模式'))
        sub.setFont(ui_font(11.0, QFont.Bold))
        sub.setStyleSheet('color: #0F172A;')
        sub_row.addWidget(sub)

        sub_row.addStretch()
        cl.addLayout(sub_row)

        # ========== 模式卡片网格（双列垂直卡 + 通栏横向卡，疏密协调） ==========
        grid = QGridLayout()
        grid.setHorizontalSpacing(12)
        grid.setVerticalSpacing(10)

        self.card_fullscreen = AnimatedModeCard('fullscreen', tr('全屏翻译'), tr('翻译整个屏幕内容'), layout_style='vertical')
        self.card_window = AnimatedModeCard('window', tr('应用窗口翻译'), tr('翻译指定窗口内容'), layout_style='vertical')
        self.card_region = AnimatedModeCard('region', tr('选取翻译'), tr('框选区域进行翻译'), layout_style='horizontal')

        self.card_fullscreen.clicked.connect(self._on_mode_selected)
        self.card_window.clicked.connect(self._on_mode_selected)
        self.card_region.clicked.connect(self._on_mode_selected)

        grid.addWidget(self.card_fullscreen, 0, 0)
        grid.addWidget(self.card_window, 0, 1)
        grid.addWidget(self.card_region, 1, 0, 1, 2)

        cl.addLayout(grid)

        # ========== 选取翻译 底部操作栏 ==========
        self._action_bar_wrap = QWidget()
        self._action_bar_wrap.setFixedHeight(30)
        action_bar = QHBoxLayout(self._action_bar_wrap)
        action_bar.setContentsMargins(2, 0, 4, 0)
        action_bar.setSpacing(8)

        # 一句话模式开关
        self.sentence_cb = AnimatedToggleSwitch(checked=config.get('sentence_mode', False))
        self.sentence_cb.setFixedSize(36, 20)
        self.sentence_cb.toggled.connect(lambda v: (
            config.__setitem__('sentence_mode', v),
            save_config(config),
        ))
        action_bar.addWidget(self.sentence_cb)

        self.sentence_lbl = QLabel(tr('一句话模式'))
        self.sentence_lbl.setFont(ui_font(10.0, QFont.Medium))
        self.sentence_lbl.setStyleSheet('color: #44403C; background: transparent;')
        action_bar.addWidget(self.sentence_lbl)

        self.sentence_hint = QLabel(tr('框内所有文本合并为一句翻译'))
        self.sentence_hint.setFont(ui_font(9.5, QFont.Medium))
        self.sentence_hint.setStyleSheet('color: #78716C; background: transparent;')
        action_bar.addWidget(self.sentence_hint)

        action_bar.addStretch(1)

        # 重新选框 / 重新选窗按钮（60fps 线框胶囊）
        self._reselect_slot = QWidget()
        slot_lay = QHBoxLayout(self._reselect_slot)
        slot_lay.setContentsMargins(0, 0, 0, 0)
        slot_lay.setSpacing(0)

        self.btn_reselect_region = AnimatedSecondaryButton(tr('重新选框'), variant='outline', radius=13)
        self.btn_reselect_region.setFont(ui_font(9.2, QFont.Bold))
        self.btn_reselect_region.setFixedHeight(28)
        self.btn_reselect_region.clicked.connect(self.pick_region)
        slot_lay.addWidget(self.btn_reselect_region)

        self.btn_reselect_window = AnimatedSecondaryButton(tr('重新选择窗口'), variant='outline', radius=13)
        self.btn_reselect_window.setFont(ui_font(9.2, QFont.Bold))
        self.btn_reselect_window.setFixedHeight(28)
        self.btn_reselect_window.clicked.connect(self.pick_window)
        self.btn_reselect_window.hide()
        slot_lay.addWidget(self.btn_reselect_window)

        action_bar.addWidget(self._reselect_slot)
        cl.addWidget(self._action_bar_wrap)
        self._on_mode_selected('fullscreen', animate=False)

        # ========== 开始翻译按钮（60fps 柔狐橙渐变主 CTA） ==========
        self.btn_toggle = AnimatedPrimaryButton(tr('开始翻译'), variant='primary', radius=14)
        self.btn_toggle.setFont(ui_font(12.0, QFont.Bold))
        self.btn_toggle.setFixedHeight(50)
        self.btn_toggle.clicked.connect(self.toggle_translation)
        cl.addWidget(self.btn_toggle)

        # ========== 状态条（运行状态与快捷键） ==========
        status_frame = QFrame()
        status_frame.setObjectName('statusBar')
        status_frame.setStyleSheet('''
            QFrame#statusBar {
                background: #F8F6F3;
                border-radius: 12px;
                border: 1px solid #EAE6E1;
            }
        ''')

        sf_lay = QHBoxLayout(status_frame)
        sf_lay.setContentsMargins(12, 7, 14, 7)
        sf_lay.setSpacing(6)

        self.status_dot = PulseStatusDot()
        sf_lay.addWidget(self.status_dot)

        self.status_label = QLabel(tr('已停止'))
        self.status_label.setFont(ui_font(9.5, QFont.Medium))
        self.status_label.setStyleSheet('color: #44403C; background: transparent;')
        self.status_label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        sf_lay.addWidget(self.status_label, 1)

        sf_hint = QLabel('F6 开关 · F7 隐身 · F8 刷新')
        sf_hint.setFont(ui_font(9.2, QFont.Medium))
        sf_hint.setStyleSheet('color: #78716C; background: transparent;')
        sf_hint.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        sf_lay.addWidget(sf_hint, 0)

        cl.addWidget(status_frame)

        # ========== 设置面板（叠加层，严丝合缝贴合容器内框保留外投影） ==========
        self.settings_panel = SettingsPanel(container, on_back=self._hide_settings, logo_icon=self.logo_icon_tight)
        self.settings_panel.target_changed.connect(tagline.setText)
        self.settings_panel.update_requested.connect(self._open_updates)
        self.settings_panel.setGeometry(self._panel_rect_for_size(self.width(), self.height()))
        self.settings_panel.hide()

    def _panel_rect_for_size(self, w, h):
        sm = _RoundedShadowFrame.SHADOW_MARGIN
        return QRect(sm, sm, max(100, w - 2 * sm), max(100, h - 2 * sm))

    def showEvent(self, event):
        super().showEvent(event)
        if not self._first_show_animated:
            self._first_show_animated = True
            animate_window_open(self, rise_px=12)

    def _show_settings(self):
        self._stop_anim()
        cur_geo = self.geometry()
        tw, th = self._settings_size
        # 以窗口中心对称平滑展开
        cx, cy = cur_geo.center().x(), cur_geo.center().y()
        target_geo = QRect(cx - tw // 2, cy - th // 2, tw, th)

        # 面板从右侧微滑入 + 柔和淡入
        final_panel_rect = self._panel_rect_for_size(tw, th)
        start_panel_rect = QRect(final_panel_rect.x() + 42, final_panel_rect.y(),
                                 final_panel_rect.width(), final_panel_rect.height())
        self.settings_panel.setGeometry(start_panel_rect)
        self.settings_panel.show()
        self.settings_panel.raise_()
        if self.settings_panel._nav_indicator is not None:
            self.settings_panel._nav_indicator.sync_immediate()

        eff = QGraphicsOpacityEffect(self.settings_panel)
        eff.setOpacity(0.0)
        self.settings_panel.setGraphicsEffect(eff)

        profile = current_motion_profile()
        dur = max(220, profile.tab_ms)
        ease = make_ease_out()

        group = QParallelAnimationGroup(self)

        win_anim = QPropertyAnimation(self, b'geometry', group)
        win_anim.setDuration(dur)
        win_anim.setStartValue(cur_geo)
        win_anim.setEndValue(target_geo)
        win_anim.setEasingCurve(ease)

        slide_anim = QPropertyAnimation(self.settings_panel, b'geometry', group)
        slide_anim.setDuration(dur)
        slide_anim.setStartValue(start_panel_rect)
        slide_anim.setEndValue(final_panel_rect)
        slide_anim.setEasingCurve(ease)

        fade_anim = QPropertyAnimation(eff, b'opacity', group)
        fade_anim.setDuration(max(170, dur - 40))
        fade_anim.setStartValue(0.0)
        fade_anim.setEndValue(1.0)
        fade_anim.setEasingCurve(ease)

        group.addAnimation(win_anim)
        group.addAnimation(slide_anim)
        group.addAnimation(fade_anim)

        def _done():
            self.settings_panel.setGraphicsEffect(None)
            self.settings_panel.setGeometry(self._panel_rect_for_size(self.width(), self.height()))
            if self.settings_panel._nav_indicator is not None:
                self.settings_panel._nav_indicator.sync_immediate()
            self.settings_panel.setFocus()

        group.finished.connect(_done)
        self._setting_anim = group
        group.start()

    def _hide_settings(self):
        self._stop_anim()
        cur_geo = self.geometry()
        tw, th = self._main_size
        cx, cy = cur_geo.center().x(), cur_geo.center().y()
        target_geo = QRect(cx - tw // 2, cy - th // 2, tw, th)

        cur_panel_rect = self.settings_panel.geometry()
        end_panel_rect = QRect(cur_panel_rect.x() + 36, cur_panel_rect.y(),
                               cur_panel_rect.width(), cur_panel_rect.height())

        eff = QGraphicsOpacityEffect(self.settings_panel)
        eff.setOpacity(1.0)
        self.settings_panel.setGraphicsEffect(eff)

        profile = current_motion_profile()
        dur = max(180, profile.tab_ms - 50)
        ease = make_ease_out()

        group = QParallelAnimationGroup(self)

        win_anim = QPropertyAnimation(self, b'geometry', group)
        win_anim.setDuration(dur + 15)
        win_anim.setStartValue(cur_geo)
        win_anim.setEndValue(target_geo)
        win_anim.setEasingCurve(ease)

        slide_anim = QPropertyAnimation(self.settings_panel, b'geometry', group)
        slide_anim.setDuration(max(150, dur - 20))
        slide_anim.setStartValue(cur_panel_rect)
        slide_anim.setEndValue(end_panel_rect)
        slide_anim.setEasingCurve(QEasingCurve.InCubic)

        fade_anim = QPropertyAnimation(eff, b'opacity', group)
        fade_anim.setDuration(max(140, dur - 35))
        fade_anim.setStartValue(1.0)
        fade_anim.setEndValue(0.0)
        fade_anim.setEasingCurve(ease)

        group.addAnimation(win_anim)
        group.addAnimation(slide_anim)
        group.addAnimation(fade_anim)

        def _done():
            self.settings_panel.setGraphicsEffect(None)
            self.settings_panel.hide()

        group.finished.connect(_done)
        self._setting_anim = group
        group.start()

    def _stop_anim(self):
        """停止当前动画并清理"""
        if hasattr(self, '_setting_anim') and self._setting_anim is not None:
            try:
                self._setting_anim.stop()
            except Exception:
                pass
            try:
                self._setting_anim.finished.disconnect()
            except (TypeError, RuntimeError):
                pass
            self._setting_anim = None

    def _on_mode_selected(self, mode_key, animate=True):
        prev_mode = getattr(self, 'mode', None)
        self.mode = mode_key
        self.card_fullscreen.set_selected(mode_key == 'fullscreen', animate=animate)
        self.card_window.set_selected(mode_key == 'window', animate=animate)
        self.card_region.set_selected(mode_key == 'region', animate=animate)

        if mode_key == 'region':
            self.btn_reselect_region.show()
            self.btn_reselect_window.hide()
            self.sentence_cb.show()
            self.sentence_lbl.show()
            self.sentence_hint.show()
            if animate and self.isVisible() and prev_mode != 'region':
                for w in (self.btn_reselect_region, self.sentence_cb, self.sentence_lbl, self.sentence_hint):
                    animate_widget_fade_in(w, 170)
        elif mode_key == 'window':
            self.btn_reselect_region.hide()
            self.btn_reselect_window.show()
            self.sentence_cb.hide()
            self.sentence_lbl.hide()
            self.sentence_hint.hide()
            if animate and self.isVisible() and prev_mode != 'window':
                animate_widget_fade_in(self.btn_reselect_window, 170)
        else:
            self.btn_reselect_region.hide()
            self.btn_reselect_window.hide()
            self.sentence_cb.hide()
            self.sentence_lbl.hide()
            self.sentence_hint.hide()
        # 选取翻译：未选过时立即弹出；已选过时再次点卡片也允许重选
        if mode_key == 'region':
            if not self.region:
                self.pick_region()
        # 应用窗口翻译：未选过时立即弹出
        elif mode_key == 'window' and not self._has_bound_window():
            self.pick_window()

    def pick_region(self):
        self.hide()
        self.region_selector = RegionSelector()
        self.region_selector.region_selected.connect(self.on_region_selected)
        self.region_selector.show()

    def on_region_selected(self, x, y, w, h):
        self.region = (x, y, w, h)
        self.show()
        self.activateWindow()
        self.raise_()
        self.status_label.setText(tr('已选区域: {w}×{h}  点击「开始翻译」', w=w, h=h))

    def _has_bound_window(self):
        return bool(self.target_pid and get_window_process_id(self.target_hwnd) == self.target_pid)

    def pick_window(self):
        from PySide6.QtWidgets import QListWidget, QListWidgetItem
        windows = [(hwnd, title, get_window_process_id(hwnd)) for hwnd, title in enum_visible_windows()]
        if not windows:
            _show_message_box(self, QMessageBox.Information, tr('提示'), tr('未找到可用窗口'))
            return

        dlg = _WindowPickerDialog(parent=None, logo_icon=self.logo_icon)
        if self.testAttribute(Qt.WA_DontShowOnScreen):
            dlg.setAttribute(Qt.WA_DontShowOnScreen, True)
        dlg.setStyleSheet(FOXO_INPUT_QSS + '\n' + FOXO_TABLE_QSS)

        frame = FoxoRoundedWindowFrame(shadow_margin=18, border_radius=20)
        outer = QVBoxLayout(dlg)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        outer.addWidget(frame)

        sm = frame.SHADOW_MARGIN
        lay = QVBoxLayout(frame)
        lay.setContentsMargins(sm + 20, sm + 16, sm + 20, sm + 18)
        lay.setSpacing(10)

        header = build_foxo_title_bar(
            tr('选择应用窗口'),
            subtitle=tr('双击或选中要翻译的游戏窗口'),
            logo_icon=self.logo_icon_tight,
            on_close=dlg.reject,
            close_tooltip=tr('关闭'),
        )
        lay.addWidget(header)

        sep = QFrame()
        sep.setFixedHeight(1)
        sep.setStyleSheet('background: #EAE6E1;')
        lay.addWidget(sep)

        search = QLineEdit()
        search.setPlaceholderText(tr('输入关键词筛选窗口...'))
        lay.addWidget(search)

        lst = QListWidget()
        lst.setFont(ui_font(10.0, QFont.Medium))
        attach_smooth_scroll(lst)
        lst_frame = RoundedTableFrame(lst)

        def _populate(keyword=''):
            lst.clear()
            kw = keyword.strip().lower()
            for hwnd, title, pid in windows:
                if not kw or kw in title.lower():
                    item = QListWidgetItem(title)
                    item.setData(Qt.UserRole, (hwnd, pid))
                    lst.addItem(item)
            if lst.count() > 0:
                lst.setCurrentRow(0)

        _populate()
        search.textChanged.connect(_populate)
        lay.addWidget(lst_frame, 1)

        btn_row = QHBoxLayout()
        btn_row.setSpacing(8)
        btn_cancel = AnimatedSecondaryButton(tr('取消'), variant='outline', radius=9)
        btn_cancel.setFont(ui_font(9.8, QFont.Medium))
        btn_cancel.setFixedHeight(36)
        btn_cancel.clicked.connect(dlg.reject)

        btn_ok = AnimatedPrimaryButton(tr('确定绑定'), variant='primary', radius=9)
        btn_ok.setFont(ui_font(10.0, QFont.Bold))
        btn_ok.setFixedHeight(36)
        btn_ok.clicked.connect(dlg.accept)
        lst.itemDoubleClicked.connect(lambda _it: dlg.accept())

        btn_row.addStretch()
        btn_row.addWidget(btn_cancel)
        btn_row.addWidget(btn_ok)
        lay.addLayout(btn_row)

        _center_dialog_on_parent(dlg, self)
        if dlg.exec() == QDialog.Accepted:
            cur = lst.currentItem()
            if cur is not None:
                self.target_hwnd, self.target_pid = cur.data(Qt.UserRole)
                if not self._has_bound_window():
                    self.target_hwnd = self.target_pid = None
                    self.status_label.setText(tr('目标窗口已关闭，请重新选择窗口'))
                    return
                self.status_label.setText(tr('已绑定: {title}', title=cur.text()))

    def _is_in_drag_area(self, pos):
        """判断点击位置是否在可拖动区域（标题栏）

        可拖动区域：从窗口顶部到标题栏底部（不含设置按钮区域）。
        通过排除可交互控件（按钮、卡片、输入框）来避免误拖动。
        """
        # 获取点击位置的子控件
        child = self.childAt(pos)
        if child is None:
            # 点击在透明区域或 container 边距区，允许拖动
            return True
        # 排除交互控件：按钮、卡片、输入框、复选框、滑块
        from PySide6.QtWidgets import (
            QPushButton, QComboBox, QCheckBox, QSlider, QLineEdit,
            QRadioButton, QScrollArea, QScrollBar
        )
        # 向上查找：可能是嵌套在 QLabel 里的图标等，需要检查父控件
        current = child
        while current is not None and current is not self:
            if isinstance(current, (QPushButton, QComboBox, QCheckBox, QSlider,
                                    QLineEdit, QRadioButton, QScrollArea, QScrollBar,
                                    AnimatedModeCard, AnimatedPresetCard,
                                    AnimatedSegmentedControl, AnimatedToggleSwitch)):
                return False
            current = current.parentWidget() if hasattr(current, 'parentWidget') else None
        # 标题栏区域：logo + 标题 + 副标题（QLabel/QFrame）
        # 检查是否在标题栏 Y 范围内（顶部 ~80px 以内，含阴影边距）
        sm = 24  # SHADOW_MARGIN
        title_area_bottom = sm + 14 + 48 + 14  # 阴影 + 上边距 + logo高度 + 下间距
        if pos.y() <= title_area_bottom:
            return True
        # 其他非交互区域（如装饰分隔线、空白区）也允许拖动
        # 排除 ModeCard（可点击卡片）
        if isinstance(child, (ModeCard, AnimatedModeCard)):
            return False
        # QLabel 默认允许拖动（标题、副标题、装饰文字）
        from PySide6.QtWidgets import QLabel, QFrame
        if isinstance(child, (QLabel, QFrame)):
            return True
        return False

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self._is_in_drag_area(event.position().toPoint()):
            anim = getattr(self, '_win_motion_anim', None)
            if anim is not None:
                try:
                    anim.stop()
                except Exception:
                    pass
                self._win_motion_anim = None
                self.setWindowOpacity(1.0)
            self._drag_pos = event.globalPosition() - self.frameGeometry().topLeft()
            event.accept()

    def mouseMoveEvent(self, event):
        if event.buttons() & Qt.LeftButton and self._drag_pos is not None:
            self.move((event.globalPosition() - self._drag_pos).toPoint())
            event.accept()

    def mouseReleaseEvent(self, event):
        self._drag_pos = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.settings_panel.isVisible() and not (
            hasattr(self, '_setting_anim') and self._setting_anim is not None
            and self._setting_anim.state() == QParallelAnimationGroup.Running
        ):
            self.settings_panel.setGeometry(self._panel_rect_for_size(self.width(), self.height()))

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F6:
            self.toggle_translation()
        elif event.key() == Qt.Key_Escape:
            if self.settings_panel.isVisible():
                self._hide_settings()
            elif self.running:
                self.stop_translation()
        super().keyPressEvent(event)

    def check_updates_on_start(self):
        if not config.get('check_updates_on_start', True):
            return
        from pathlib import Path
        from foxo.config import APP_DIR
        from foxo.updates import check
        kinds = [k for k in ('client', 'glossary') if config.get('update_catalog_url')
                 or (config.get(k + '_mirror') or {}).get('rid')]
        if not kinds:
            return
        def check_versions():
            for kind in kinds:
                try:
                    if check(Path(APP_DIR), kind, config):
                        self.update_hint.emit(tr('有可用更新'))
                        return
                except Exception:
                    continue
        threading.Thread(target=check_versions, daemon=True).start()

    def _open_updates(self):
        from pathlib import Path
        from foxo.config import APP_DIR
        from foxo.ui.update_window import UpdateWindow
        dialog = UpdateWindow(Path(APP_DIR), config, self, self.settings_panel.update_cdk)
        dialog.exec()
        if dialog.restart:
            self.close()

    def init_tray(self):
        self.tray = QSystemTrayIcon(self.logo_icon, self)
        self.tray.setToolTip(tr('Foxo - 实时游戏原地翻译'))
        menu = FoxoTrayMenu(logo_icon=self.logo_icon_tight)
        self._tray_act_show = menu.add_item(
            'window', tr('显示主窗口'), self.restore_from_tray, tone='normal',
        )
        self._tray_act_toggle = menu.add_item(
            'play', tr('开始翻译'), self.toggle_translation, shortcut='F6', tone='accent',
        )
        self._tray_act_overlay = menu.add_item(
            'eye_off', tr('隐藏覆盖层'), self.toggle_overlay_visibility, shortcut='F7', tone='normal',
        )
        self._tray_act_refresh = menu.add_item(
            'refresh', tr('强制刷新画面'), self.force_refresh_translation, shortcut='F8', tone='normal',
        )
        menu.add_divider()
        self._tray_act_quit = menu.add_item(
            'quit', tr('退出'), self.close, tone='danger',
        )
        menu.aboutToShow.connect(self._sync_tray_menu_state)
        self._tray_menu = menu
        self._sync_tray_menu_state()
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(self.restore_from_tray)
        self.tray.show()

    def _sync_tray_menu_state(self):
        if not hasattr(self, '_tray_menu') or self._tray_menu is None:
            return
        running = bool(getattr(self, 'running', False))
        ov = getattr(self, 'overlay', None)
        hidden = bool(running and ov is not None and ov.is_user_hidden())

        if not running:
            self._tray_menu.set_status('idle', tr('已停止'))
            self._tray_act_toggle.configure(
                icon_kind='play', text=tr('开始翻译'), tone='accent',
            )
        elif hidden:
            self._tray_menu.set_status('hidden', tr('已隐身'))
            self._tray_act_toggle.configure(
                icon_kind='stop', text=tr('停止翻译'), tone='danger_active',
            )
        else:
            self._tray_menu.set_status('running', tr('翻译中'))
            self._tray_act_toggle.configure(
                icon_kind='stop', text=tr('停止翻译'), tone='danger_active',
            )

        if hidden:
            self._tray_act_overlay.configure(
                icon_kind='eye', text=tr('显示覆盖层'), enabled=running,
            )
        else:
            self._tray_act_overlay.configure(
                icon_kind='eye_off', text=tr('隐藏覆盖层'), enabled=running,
            )
        self._tray_act_refresh.configure(enabled=running)

    def toggle_overlay_visibility(self):
        """F7 全局一键显示/隐藏覆盖层"""
        if not self.running:
            return
        new_hidden = not self.overlay.is_user_hidden()
        self.overlay.set_user_hidden(new_hidden)
        if not new_hidden:
            # 恢复显示后立刻刷新一次当前画面
            self.force_refresh_translation(allow_cloud=False)

    def force_refresh_translation(self, *, allow_cloud=True):
        """F8 立即强制刷新当前画面翻译（运行中抢占打断旧任务）"""
        if not self.running:
            return
        cloud_key = None
        if allow_cloud and config.get('cloud_ocr_on_refresh', False):
            if self.worker and self.worker.isRunning() and self.worker.cloud_ocr_key:
                return
            if config.get('cloud_ocr_provider') == 'baidu':
                token = self.settings_panel.baidu_relay_token or os.environ.get('FOXO_BAIDU_RELAY_TOKEN', '').strip()
                if not token:
                    self.on_error(tr('请填写百度云中转访问令牌'))
                    return
                try:
                    cloud_key = BaiduRelay(os.environ.get('FOXO_BAIDU_RELAY_URL', '').strip(), token)
                except ValueError as exc:
                    self.on_error(str(exc))
                    return
            else:
                cloud_key = self.settings_panel.cloud_ocr_key or os.environ.get('GOOGLE_VISION_API_KEY', '').strip()
                if not cloud_key:
                    self.on_error(tr('请在性能设置中填写 Google Vision API Key'))
                    return
        if self.overlay.is_user_hidden():
            self.overlay.set_user_hidden(False)
        self._last_frame_hash = None
        self._pending_change_frames = 0
        self._last_dispatch_ts = 0.0
        if self.worker and self.worker.isRunning():
            self._abort_active_worker()
        self.dispatch_worker(force_refresh=True, cloud_ocr_key=cloud_key)

    def toggle_translation(self):
        config['src_lang'] = 'ja'
        config['translation_source'] = self.settings_panel.current_provider
        save_config(config)

        if self.running:
            self.stop_translation()
            return
        if self.mode == 'window' and not self._has_bound_window():
            self.target_hwnd = self.target_pid = None
            self.status_label.setText(tr('请选择要翻译的窗口'))
            self.pick_window()
            if not self._has_bound_window():
                return
        if self.mode == 'region' and not self.region:
            self.pick_region()
            if not self.region:
                return

        self.start_translation()

    def start_translation(self):
        if not get_v5_rec_path():
            self.status_label.setText(model_unavailable_message(selected_v5_variant()))
            if not self.isVisible():
                self.restore_from_tray()
            return
        if (hasattr(self, 'settings_panel') and self.settings_panel.current_provider == 'ai'
                and not config.get('glossary_miss_api', {}).get('enabled')):
            ai_cfg = config.get('ai') or {}
            warmup_ai_connection(ai_cfg.get('base_url', ''), ai_cfg.get('api_key', ''))
        self.running = True
        self.settings_panel.translation_running = True
        if self.settings_panel._current_tab == 'provider':
            self.settings_panel._target_combo.setEnabled(False)
        self.btn_toggle.setText(tr('停止翻译'))
        self.btn_toggle.set_variant('danger', animate=True)
        self.status_dot.set_state(True, '#10B981')
        self.status_label.setText(tr('准备中...'))
        if self.mode == 'fullscreen':
            self.overlay.set_fullscreen()
        self.hide()
        self._last_frame_hash = None
        self._pending_change_frames = 0  # 连续变化帧计数
        self._recheck_pending = False
        self._last_dispatch_ts = 0.0
        self._dispatch_started_at = None
        self._last_process_ms = 500  # 上次处理耗时估计，用于动态间隔

        self._obscured_frames = 0
        self._base_interval = self._compute_base_interval()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.check_and_dispatch)
        self.timer.start(self._base_interval)
        self.check_and_dispatch()

    def _compute_base_interval(self):
        if not config.get('dyn_interval', True):
            return 1000
        if self.mode in ('region', 'window'):
            raw = int(config.get('subtitle_interval_ms', 100))
        else:
            raw = int(config.get('fullscreen_interval_ms', 150))
        return max(60, min(400, raw))

    def _abort_active_worker(self):
        """安全断开并中止当前活动翻译线程，并交由 retiring 集合等待其自然退出"""
        w = self.worker
        if w is None:
            return
        self.worker = None
        for sig in (
            w.result_ready, w.batch_start, w.prune_stale,
            w.batch_done, w.finished_status, w.finished_error,
            w.overlay_geometry, w.progress, w.recheck_needed,
        ):
            try:
                sig.disconnect()
            except Exception:
                pass
        try:
            w.finished.disconnect(self._on_worker_finished)
        except Exception:
            pass
        w.abort()
        if w.isRunning():
            self._retiring_workers.add(w)
        else:
            w.deleteLater()

    def stop_translation(self):
        if self.mode == 'window' or config.get('capture_engine') == 'wgc':
            from foxo.wgc_capture import release_wgc_capture
            release_wgc_capture()
        self.running = False
        self.settings_panel.translation_running = False
        if self.settings_panel._current_tab == 'provider':
            self.settings_panel._target_combo.setEnabled(True)
        self.btn_toggle.setText(tr('开始翻译'))
        self.btn_toggle.set_variant('primary', animate=True)
        self.status_dot.set_state(False)
        self.status_label.setText(tr('已停止'))
        if hasattr(self, 'timer'):
            self.timer.stop()
        self._abort_active_worker()
        # 重置去重状态，避免下次启动时误判为"内容无变化"
        reset_dedup_state()
        self.overlay.hide_overlay()
        self.show()
        self.activateWindow()
        self.raise_()

    def _cleanup_worker(self, w):
        self._retiring_workers.discard(w)
        if self.worker is w:
            self.worker = None
        try:
            w.deleteLater()
        except Exception:
            pass

    def dispatch_worker(self, force_refresh=False, initial_frame=None, cloud_ocr_key=None):
        if self.worker and self.worker.isRunning():
            return
        self._recheck_pending = False
        provider = self.settings_panel.current_provider
        worker = TranslationWorker(
            'ja', config.get('dest_lang', 'zh-CN'), mode=self.mode,
            target_hwnd=self.target_hwnd, target_pid=self.target_pid, cloud_ocr_key=cloud_ocr_key,
            region=self.region, provider=provider,
            force_refresh=force_refresh,
            initial_frame=initial_frame,
        )
        worker.require_window_capture = (self.mode == 'window' and self.overlay.isVisible()
                                         and not self.overlay.capture_excluded)
        self.worker = worker
        worker.result_ready.connect(self.on_result_ready)
        worker.batch_start.connect(self.on_batch_start)
        worker.prune_stale.connect(self.on_prune_stale)
        worker.batch_done.connect(self.on_batch_done)
        worker.finished_status.connect(self.on_status)
        worker.finished_error.connect(self.on_error)
        worker.overlay_geometry.connect(self.on_overlay_geometry)
        worker.progress.connect(self.on_progress)
        worker.recheck_needed.connect(self.on_recheck_needed)
        worker.finished.connect(self._on_worker_finished)
        worker.finished.connect(lambda w=worker: self._cleanup_worker(w))
        worker.start()

    def on_overlay_geometry(self, x, y, w, h):
        self.overlay.set_geometry(x, y, w, h)

    def on_batch_start(self, count):
        self.overlay.begin_batch(count)

    def on_prune_stale(self, keep_boxes=None):
        self.overlay.prune_stale(keep_boxes)

    def on_recheck_needed(self):
        self._last_frame_hash = None
        self._pending_change_frames = 0
        self._last_dispatch_ts = 0.0
        self._recheck_pending = True

    def _on_worker_finished(self):
        if self.worker is not None and self.worker.isRunning():
            return
        if self._recheck_pending and self.running and not self.overlay.is_user_hidden():
            self._recheck_pending = False
            self._last_dispatch_ts = 0.0
            if hasattr(self, 'timer') and self.timer is not None:
                try:
                    self.timer.setInterval(self._base_interval)
                except Exception:
                    pass
            QTimer.singleShot(15, self.check_and_dispatch)
        elif (self.running and config.get('dyn_interval', True)
              and hasattr(self, 'timer') and self.timer is not None
              and get_stable_text_frames() >= 3):
            try:
                stable_ms = max(300, min(1000, int(config.get('stable_interval_ms', 550))))
                if self.mode in ('region', 'window'):
                    self.timer.setInterval(min(stable_ms, 220))
                else:
                    # 全屏保持高频帧哈希检测以便切页零延迟响应，仅小幅波动走稳定期冷却限频
                    self.timer.setInterval(self._base_interval)
            except Exception:
                pass

    def on_result_ready(self, box, translated, style_info=None):
        self.overlay.add_result(box, translated, style_info=style_info)

    def check_and_dispatch(self):
        if not self.running:
            return
        if self.mode == 'window' and not self._has_bound_window():
            self.target_hwnd = self.target_pid = None
            self.stop_translation()
            self.status_label.setText(tr('目标窗口已关闭，请重新选择窗口'))
            return
        if self.overlay.is_user_hidden():
            return
        if self.mode == 'window':
            valid = is_window_valid(self.target_hwnd, self.target_pid)
            if not valid or window_obscured(self.target_hwnd):
                if self.worker and self.worker.isRunning():
                    self._abort_active_worker()
                # A single transient popup must not tear down all labels.
                if valid and not getattr(self, '_obscured_frames', 0):
                    self._obscured_frames = 1
                    return
                if getattr(self, '_obscured_frames', 0) != 2:
                    self.overlay.clear_labels()
                    invalidate_visible_menu()
                    self._last_frame_hash = None
                    self._obscured_frames = 2
                return
            if getattr(self, '_obscured_frames', 0) == 1:
                invalidate_visible_menu()
            self._obscured_frames = 0
        if self.worker and self.worker.isRunning():
            return

        if self.mode in ('window', 'fullscreen') and (reconcile_menu_overlay(self.overlay) or menu_retry_due()):
            self._last_frame_hash = None
            self._pending_change_frames = 0

        import time
        initial_frame = None
        is_subtitle_mode = self.mode in ('region', 'window')

        if not is_subtitle_mode and config.get('frame_hash', True):
            img = None
            if (_DXGI_AVAILABLE and _capture_fullscreen_dxgi is not None
                    and config.get('capture_engine', 'dxgi') == 'dxgi'):
                try:
                    img = _capture_fullscreen_dxgi()
                except Exception:
                    img = None
            if img is None:
                try:
                    img = capture_fullscreen()
                except Exception:
                    return
            cur_hash = frame_hash(img)
            if self._last_frame_hash is not None:
                dist = frame_hash_distance(cur_hash, self._last_frame_hash)
                local_dist = frame_hash_local_distance(cur_hash, self._last_frame_hash)
                frame_thresh = int(config.get('frame_hash_threshold', 4))
                local_thresh = max(frame_thresh + 2, 6)
                text_changed = (dist < frame_thresh and local_dist < local_thresh
                                and menu_text_changed(img))
                if dist < frame_thresh and local_dist < local_thresh and not text_changed:
                    self._pending_change_frames = 0
                    return
                # 页面关闭/切页/局部面板切换直接跳过确认帧与稳定期冷却，零延迟响应
                scene_change_thresh = max(frame_thresh * 3, 12)
                local_scene_thresh = max(frame_thresh * 4, 18)
                if text_changed or dist >= scene_change_thresh or local_dist >= local_scene_thresh:
                    self._pending_change_frames = 0
                else:
                    if config.get('dyn_interval', True) and get_stable_text_frames() >= 3:
                        stable_ms = max(300, min(1000, int(config.get('stable_interval_ms', 550))))
                        if (time.monotonic() - getattr(self, '_last_dispatch_ts', 0.0)) * 1000.0 < stable_ms:
                            return
                    confirm_frames = int(config.get('frame_confirm_frames', 1))
                    self._pending_change_frames += 1
                    if self._pending_change_frames < confirm_frames:
                        # 保持 _last_frame_hash 指向“上次已派发翻译的帧”，禁止在此覆盖导致单帧切页被吞掉
                        return
            self._last_frame_hash = cur_hash
            self._pending_change_frames = 0
            initial_frame = img

        # 记录开始时间，用于动态间隔与稳定期冷却调整
        self._last_dispatch_ts = time.monotonic()
        self._dispatch_started_at = time.time()
        self.dispatch_worker(initial_frame=initial_frame)

    def _update_interval(self, process_ms):
        """根据基础检测间隔与单次处理耗时动态调整轮询频率"""
        if not config.get('dyn_interval', True):
            return
        if self.mode in ('region', 'window'):
            base = int(config.get('subtitle_interval_ms', 100))
        else:
            base = int(config.get('fullscreen_interval_ms', 150))
        min_int = max(60, int(round(base * 0.75)))
        max_int = min(420, int(round(base * 1.5)))
        target = max(min_int, min(max_int, int(process_ms * 0.08 + min_int)))
        if hasattr(self, 'timer') and self.timer is not None:
            try:
                self.timer.setInterval(target)
            except Exception:
                pass

    def on_batch_done(self):
        self.overlay.finish_batch()
        # 计算本次处理耗时，更新动态间隔
        import time
        if getattr(self, '_dispatch_started_at', None) is not None:
            process_ms = (time.time() - self._dispatch_started_at) * 1000
            self._last_process_ms = process_ms
            self._update_interval(process_ms)

    def on_progress(self, done, total):
        if self.running and total > 0:
            pct = int(done * 100 / total)
            self.status_label.setText(tr('翻译进度 {done}/{total} ({pct}%)', done=done, total=total, pct=pct))

    def on_status(self, msg):
        self.status_label.setText(msg)

    def on_error(self, err):
        import time
        msg = str(err or '')
        self.status_label.setText(tr('错误: {err}', err=msg))
        if (self.running and not self.isVisible()
                and hasattr(self, 'tray') and self.tray is not None):
            last_msg, last_ts = getattr(self, '_last_error_toast', ('', 0.0))
            now = time.monotonic()
            if msg != last_msg or (now - last_ts) >= 15.0:
                self._last_error_toast = (msg, now)
                self.tray.showMessage(
                    tr('Foxo 翻译失败'), msg[:160],
                    QSystemTrayIcon.Warning, 5000,
                )

    def minimize_to_tray(self):
        def _after():
            self.tray.showMessage(tr('Foxo'), tr('已最小化到托盘'),
                                  QSystemTrayIcon.Information, 2000)
        animate_window_hide(self, drop_px=10, on_finished=_after)

    def restore_from_tray(self, reason=None):
        if reason == QSystemTrayIcon.Context:
            return
        self.showNormal()
        self.activateWindow()
        self.raise_()
        animate_window_open(self, rise_px=10)

    def closeEvent(self, event):
        from PySide6.QtWidgets import QApplication
        self._clip_closed = True
        from foxo.clipboard_translate import clear_clipboard_echo
        clear_clipboard_echo()
        if hasattr(self, '_hotkey_mgr') and self._hotkey_mgr is not None:
            self._hotkey_mgr.unregister_all(QApplication.instance())
        self.stop_translation()
        for w in list(self._retiring_workers):
            try:
                if w.isRunning():
                    w.abort()
                    w.wait(2000)
            except Exception:
                pass
        self._retiring_workers.clear()
        if hasattr(self, 'settings_panel') and self.settings_panel is not None:
            self.settings_panel.wait_threads(2000)
        try:
            from foxo.dxgi_capture import release_camera
            release_camera()
        except Exception:
            pass
        save_config(config)
        if hasattr(self, '_tray_menu') and self._tray_menu is not None:
            self._tray_menu.close()
        self.tray.hide()
        self.overlay.close()
        translate_pool.shutdown(wait=False)
        event.accept()
