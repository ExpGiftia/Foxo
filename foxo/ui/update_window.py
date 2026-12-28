"""User-initiated updates. All network operations run off the GUI thread."""

import sys
import tempfile
from pathlib import Path
from queue import Empty, Queue
from threading import Event, Lock, Thread

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QVBoxLayout,
)

from foxo.i18n import tr
from foxo.glossary_resources import ResourceError
from foxo.glossary_update import install_update, safe_path, update_lock
from foxo.updates import check, download, local_version, prepare_client_helper, start_client_update, stage_client


class UpdateWindow(QDialog):
    def __init__(self, app_dir, config, parent, session_cdk=''):
        super().__init__(parent)
        self.app_dir = app_dir
        self.settings = config
        self.restart = False
        self.catalog = None
        self.offer = None
        self.cancel = Event()
        self.events = Queue()
        self.commit_lock = Lock()
        self.installing = False
        self.setWindowTitle('Foxo · ' + tr('检查更新'))
        self.setMinimumWidth(430)
        self.setStyleSheet('QDialog {background:#FCFBF9;color:#0F172A} '
                           'QLineEdit,QComboBox,QPushButton {background:white;color:#312D29;'
                           'border:1px solid #DDD7D0;border-radius:8px;padding:6px 10px} '
                           'QPushButton:hover {border-color:#DC7B45} QPushButton:disabled {color:#918B86}')
        layout = QVBoxLayout(self)
        self.kind = QComboBox()
        self.kind.addItem('Foxo.exe', 'client')
        self.kind.addItem(tr('日中词库'), 'glossary')
        layout.addWidget(self.kind)
        self.cdk = QLineEdit()
        self.cdk.setEchoMode(QLineEdit.Password)
        self.cdk.setText(session_cdk)
        self.cdk.setPlaceholderText(tr('下载需要个人 CDK，仅本次运行使用'))
        layout.addWidget(self.cdk)
        link = QLabel('<a href="https://mirrorchyan.com">Mirror 酱</a>')
        link.setOpenExternalLinks(True)
        self.link = link
        layout.addWidget(link)
        self.full = QCheckBox(tr('请求完整词库包'))
        layout.addWidget(self.full)
        automatic = QCheckBox(tr('已配置更新源时，在启动时检查版本'))
        automatic.setChecked(bool(config.get('check_updates_on_start', True)))
        def set_automatic(enabled):
            from foxo.config import save_config
            config['check_updates_on_start'] = enabled
            save_config(config)
        automatic.toggled.connect(set_automatic)
        layout.addWidget(automatic)
        self.info = QLabel()
        self.info.setWordWrap(True)
        self.info.setTextFormat(Qt.PlainText)
        layout.addWidget(self.info)
        self.controls = []
        row = QHBoxLayout()
        layout.addLayout(row)
        for title, call in [('检查版本', self.lookup), ('本地清单', self.choose),
                            ('直连源', self.direct), ('安装', self.apply)]:
            button = QPushButton(tr(title))
            button.clicked.connect(call)
            row.addWidget(button)
            self.controls.append(button)
        self.kind.currentIndexChanged.connect(self.reset)
        self.full.toggled.connect(self.reset)
        self.cdk.textChanged.connect(self.reset)
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.poll)
        self.reset()

    def reset(self, *_):
        self.offer = None
        self.controls[-1].setEnabled(False)
        self.controls[2].setVisible(bool(self.settings.get('update_catalog_url')))
        kind = self.kind.currentData()
        mirror = self.uses_client_mirror() or (kind == 'glossary' and bool(
            (self.settings.get('glossary_mirror') or {}).get('rid')))
        self.cdk.setVisible(mirror)
        self.link.setVisible(mirror)
        self.full.setVisible(kind == 'glossary')
        self.info.setText(tr('当前版本 {version}', version=local_version(self.app_dir, kind)))
        self.controls[-1].setText(tr('安装并重启') if kind == 'client' else tr('安装词库'))

    def uses_client_mirror(self):
        return self.kind.currentData() == 'client' and self.settings.get('client_update_source') == 'mirror'

    def choose(self):
        filename, _ = QFileDialog.getOpenFileName(self, tr('选择发行者提供的清单'), '', 'JSON (*.json)')
        if filename:
            self.lookup(catalog=Path(filename))

    def direct(self):
        self.lookup(catalog=self.settings.get('update_catalog_url'))

    def lookup(self, checked=False, *, catalog=None):
        self.catalog = catalog
        self.launch(False)

    def apply(self):
        if self.kind.currentData() == 'client' and not getattr(sys, 'frozen', False):
            self.info.setText(tr('请在便携版 Foxo.exe 中安装客户端更新。'))
            return
        self.launch(True)

    def launch(self, applying):
        kind = self.kind.currentData()
        key = self.cdk.text().strip()
        catalog = self.catalog
        full = self.full.isChecked()
        expected = self.offer
        mirror_client = self.uses_client_mirror() and catalog is None
        if mirror_client and not applying:
            key = ''
        if mirror_client and applying and not key:
            self.info.setText(tr('下载需要个人 CDK，仅本次运行使用'))
            return
        for control in [self.kind, self.cdk, self.full, *self.controls]:
            control.setEnabled(False)
        self.info.setText(tr('正在准备更新…') if applying else tr('正在检查版本…'))
        self.timer.start()

        def progress(size):
            if self.cancel.is_set():
                raise InterruptedError
            self.events.put(('progress', size))

        def work():
            try:
                release = check(self.app_dir, kind, self.settings, key, catalog, full)
                if self.cancel.is_set():
                    return
                if applying and release is not None and release.source is None:
                    raise ResourceError(tr('镜像未提供下载地址，请检查 CDK 或选择其他来源。'))
                if not applying or release is None or release.source is None:
                    self.events.put(('offer', release))
                    return
                if (expected is None or release.version != expected.version
                        or (expected.digest and release.digest.lower() != expected.digest.lower())):
                    raise ResourceError(tr('发布版本已变化，请重新检查后确认安装。'))
                with tempfile.TemporaryDirectory(dir=self.app_dir, ignore_cleanup_errors=True) as scratch:
                    payload = Path(scratch) / 'payload'
                    download(release, payload, progress)
                    with self.commit_lock:
                        if self.cancel.is_set():
                            raise InterruptedError
                        self.installing = True
                    if kind == 'glossary':
                        install_update(self.app_dir, payload, release)
                    else:
                        state = safe_path(self.app_dir, '.foxo-client-update')
                        with update_lock(state):
                            prepare_client_helper(self.app_dir, safe_path(state, 'FoxoUpdater.exe'))
                            dest = safe_path(state, 'next.exe')
                            digest = stage_client(payload, dest)
                            start_client_update(self.app_dir, dest, digest, release.version)
                self.events.put(('installed', kind))
            except ResourceError as exc:
                self.events.put(('error', tr(str(exc))))
            except Exception:
                self.events.put(('error', tr('更新未完成。请检查网络、发行清单和目录权限，可重选本地清单或直连源。')))
        Thread(target=work, daemon=True).start()

    def poll(self):
        while True:
            try:
                action, value = self.events.get_nowait()
            except Empty:
                return
            if action == 'progress':
                if value:
                    self.info.setText(tr('已下载 {size:.1f} MiB', size=value / 1048576))
                continue
            self.timer.stop()
            with self.commit_lock:
                self.installing = False
            for control in [self.kind, self.cdk, self.full, *self.controls]:
                control.setEnabled(True)
            self.reset()
            if action == 'offer':
                self.offer = value
                if value is None:
                    self.info.setText(tr('已是当前版本。'))
                else:
                    note = str(value.note or '')[:1000]
                    status = tr('可用版本 {version}', version=value.version) + '\n' + note
                    if value.source is None:
                        status += '\n' + tr('下载需要个人 CDK，仅本次运行使用')
                    elif value.kind == 'glossary':
                        status += '\n' + tr('更新涉及的现有词库会备份，重启后使用新版。')
                    self.info.setText(status)
                    self.controls[-1].setEnabled(value.source is not None or bool(self.uses_client_mirror() and self.cdk.text().strip() and self.catalog is None))
            elif action == 'installed':
                if value == 'client':
                    self.restart = True
                    self.accept()
                else:
                    self.info.setText(tr('词库已安装，下次启动使用新版。'))
            else:
                self.info.setText(value)
            return

    def done(self, result):
        # An installer that has been confirmed must finish its hand-off.
        with self.commit_lock:
            if self.installing:
                return
            self.cancel.set()
        self.timer.stop()
        super().done(result)
