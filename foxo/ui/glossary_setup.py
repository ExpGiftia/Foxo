"""First-run glossary installation. Existing installations never open this view."""

from concurrent.futures import Future
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event, Thread

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QProgressBar,
    QPushButton, QVBoxLayout,
)

from foxo.glossary_resources import ResourceError, install, nearby_pack
from foxo.glossary_update import install_update
from foxo.updates import check, download as fetch_release, version


class GlossarySetup(QDialog):
    def __init__(self, data_dir, direct_url, mirror):
        super().__init__()
        self.data_dir = data_dir
        self.direct_url = direct_url
        self.mirror = mirror
        self.local = nearby_pack(data_dir.parent)
        self.cancel = Event()
        self.setWindowTitle('Foxo · 安装日中词库')
        self.setMinimumWidth(410)
        layout = QVBoxLayout(self)
        self.status = QLabel('选择词库 ZIP，或将资源包放在 Foxo.exe 旁再启动。')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = QProgressBar()
        self.progress.hide()
        layout.addWidget(self.progress)
        self.cdk = QLineEdit()
        self.cdk.setPlaceholderText('Mirror 酱 CDK（可留空，仅本次使用）')
        self.cdk.setEchoMode(QLineEdit.Password)
        self.cdk.setVisible(bool(mirror.get('rid')))
        layout.addWidget(self.cdk)
        if mirror.get('rid'):
            link = QLabel('<a href="https://mirrorchyan.com">Mirror 酱</a>')
            link.setOpenExternalLinks(True)
            layout.addWidget(link)
        buttons = QHBoxLayout()
        layout.addLayout(buttons)
        self.sources = []
        for label, enabled, action in (
            ('选择 ZIP', True, self.choose),
            ('镜像下载', bool(mirror.get('rid')), lambda: self.start('mirror')),
            ('直接下载', bool(direct_url), lambda: self.start('direct')),
        ):
            if enabled:
                button = QPushButton(label)
                button.clicked.connect(action)
                buttons.addWidget(button)
                self.sources.append(button)
        skip = QPushButton('暂不安装，进入 Foxo')
        skip.clicked.connect(self.accept)
        buttons.addWidget(skip)
        self.timer = QTimer(self)
        self.timer.setInterval(120)
        self.timer.timeout.connect(self.check_result)
        if self.local:
            QTimer.singleShot(0, lambda: self.start(self.local))
        elif mirror.get('rid') or direct_url:
            QTimer.singleShot(0, lambda: self.start('mirror' if mirror.get('rid') else 'direct'))

    def choose(self):
        name, _ = QFileDialog.getOpenFileName(self, '选择日中词库', '', 'ZIP (*.zip)')
        if name:
            self.start(Path(name))

    def start(self, source):
        if self.timer.isActive() or self.cancel.is_set():
            return
        self.status.setText('正在准备日中词库…')
        self.progress.setRange(0, 0)
        self.progress.show()
        self.cdk.setEnabled(False)
        for button in self.sources:
            button.setEnabled(False)
        cdk = self.cdk.text().strip()
        self.received = 0
        self.download_result = Future()

        def progress(size):
            if self.cancel.is_set():
                raise InterruptedError
            self.received = size

        def work():
            try:
                download = source
                digest = None
                if source == 'mirror':
                    resource = check(self.data_dir.parent, 'glossary', {'glossary_mirror': self.mirror},
                                     cdk, full=True)
                    if resource and resource.source and version(resource.version) > version('v1'):
                        with TemporaryDirectory() as folder:
                            path = Path(folder) / 'glossary.zip'
                            fetch_release(resource, path, progress)
                            progress(0)
                            install_update(self.data_dir.parent, path, resource)
                        self.download_result.set_result('')
                        return
                    if resource and resource.source:
                        download, digest = resource.source, resource.digest.lower()
                    elif self.direct_url:
                        download = self.direct_url
                    else:
                        raise ResourceError('镜像已返回版本。请输入有效 CDK 下载，或选择本地 ZIP。')
                elif source == 'direct':
                    download = self.direct_url
                progress(0)
                install(self.data_dir, download, progress, mirror_digest=digest)
            except ResourceError as exc:
                self.download_result.set_result(str(exc))
            except Exception:
                self.download_result.set_result('词库安装失败，请检查网络、文件和目录写入权限，再重试。')
            else:
                self.download_result.set_result('')

        Thread(target=work, daemon=True).start()
        self.timer.start()

    def check_result(self):
        if not self.download_result.done():
            if self.received:
                self.status.setText(f'正在下载日中词库 · {self.received / 1048576:.1f} MiB')
            return
        self.timer.stop()
        message = self.download_result.result()
        if not message:
            self.accept()
            return
        self.status.setText(message)
        self.progress.hide()
        self.cdk.setEnabled(True)
        for button in self.sources:
            button.setEnabled(True)

    def done(self, result):
        self.cancel.set()
        self.timer.stop()
        self.cdk.clear()
        super().done(result)
