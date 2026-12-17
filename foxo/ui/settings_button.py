"""Keep the standard settings action available without the optional extension."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QMessageBox

from foxo.ui.widgets import IconGhostButton

try:
    from foxo._controls import SettingsButton as _Button
except (ImportError, OSError):
    _Button = IconGhostButton


class SettingsButton(_Button):
    def mouseDoubleClickEvent(self, event):
        # Qt sends a double-click in place of the second press.
        if event.button() == Qt.RightButton:
            self.mousePressEvent(event)
            return
        super().mouseDoubleClickEvent(event)

    def mousePressEvent(self, event):
        if _Button is IconGhostButton and event.button() == Qt.RightButton:
            event.accept()
            QMessageBox.information(self, 'Foxo', '可选组件未加载。请检查 Windows x64 和 Python 3.12 环境。')
            return
        super().mousePressEvent(event)
