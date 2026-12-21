"""Japanese recognizers supported by the local OCR pipeline."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Recognizer:
    label: str
    filename: str
    sha256: str
    download_series: str = ''
    download_mb: str = ''
    archive: str = ''
    archive_sha256: str = ''


RECOGNIZERS = {
    'ja_ui': Recognizer(
        'PP-OCRv6 medium 日文专项', 'PP-OCRv6_medium_rec_ja_ui.onnx',
        'abbb15537320a055c2779fda9a71b7ec2def2bc968afbc8957ef77e1023ec61a', download_mb='67.4',
        archive='Foxo-OCR-JA-PP-OCRv6-medium-v1.zip',
        archive_sha256='6714c93ccf81a298b3c58157d4623f73ec681f88f68e516f83f90d6679cae70e',
    ),
    'cpu_fast': Recognizer(
        'PP-OCRv6 small（CPU 快速）', 'PP-OCRv6_rec_small.onnx',
        '6f327246b50388f3c176ae304bd95767ea6dc0c9ae92153ef8cbe210b3c14884', 'PP-OCRv6', '21.2',
    ),
    'mobile': Recognizer(
        'PP-OCRv5 mobile（日文轻量）', 'ch_PP-OCRv5_rec_mobile.onnx',
        '5825fc7ebf84ae7a412be049820b4d86d77620f204a041697b0494669b1742c5', 'PP-OCRv5', '16.6',
    ),
    'server': Recognizer(
        'PP-OCRv5 server', 'ch_PP-OCRv5_rec_server.onnx',
        'e09385400eaaaef34ceff54aeb7c4f0f1fe014c27fa8b9905d4709b65746562a', 'PP-OCRv5', '84.6',
    ),
    'ja_server': Recognizer(
        'PP-OCRv5 server 日文专项', 'PP-OCRv5_server_rec_ja_ui.onnx',
        '5b8509e33c25553641f416fe94baf6918d0ffe05bc5e73152b5209a8344e11dc', download_mb='76.2',
        archive='Foxo-OCR-JA-PP-OCRv5-server-v1.zip',
        archive_sha256='b9b107f30db9bb2d7f54f338daf84297b516a5c538abb2c6931eb0e143b2f5e0',
    ),
}
