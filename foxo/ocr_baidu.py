"""Manual Japanese OCR via the operator's authenticated Baidu relay."""

from dataclasses import dataclass, field
from io import BytesIO
from urllib.parse import urlsplit

from PIL import Image
import requests


@dataclass(frozen=True)
class BaiduRelay:
    url: str
    token: str = field(repr=False)

    def __post_init__(self):
        url = urlsplit(self.url)
        if (url.scheme != "https" or not url.hostname or url.username is not None
                or url.password is not None or url.query or url.fragment):
            raise ValueError("请设置 FOXO_BAIDU_RELAY_URL 为自有中转服务的完整 HTTPS 地址。")

    def recognize(self, img, src_lang):
        if src_lang != "ja":
            raise ValueError("百度云复核目前仅支持日语。")
        image = Image.fromarray(img).convert("RGB")
        width, height = image.size
        if min(image.size) < 15 or max(image.size) > 4096:
            raise ValueError("百度云截图边长需在 15–4096 像素之间，请调整选区。")
        buf = BytesIO()
        image.save(buf, format="JPEG", quality=92)
        try:
            response = requests.post(self.url, data=buf.getvalue(), headers={
                "Content-Type": "image/jpeg", "Authorization": "Bearer " + self.token},
                timeout=(4, 40), allow_redirects=False)
            if response.status_code != 200:
                code = None
                if response.status_code == 502:
                    try:
                        code = response.json().get("error_code")
                    except (ValueError, AttributeError):
                        pass
                detail = f"，百度错误码 {code}" if type(code) is int else ""
                raise RuntimeError(f"百度云复核失败（HTTP {response.status_code}{detail}）")
            rows = response.json()["words_result"]
            if not isinstance(rows, list):
                raise ValueError()
            lines = []
            for row in rows:
                box = row["location"]
                x, y, w, h = (int(box[k]) for k in ("left", "top", "width", "height"))
                right, bottom = min(width, x + w), min(height, y + h)
                x, y = max(0, x), max(0, y)
                text = row["words"].strip()
                if text and x < right and y < bottom:
                    score = float(row.get("probability", {}).get("average", 1.0))
                    lines.append(([[x, y], [right, y], [right, bottom], [x, bottom]],
                                  text, max(0.0, min(score, 1.0))))
            return lines
        except requests.RequestException:
            raise RuntimeError("百度云复核请求失败，请检查中转服务连接。") from None
        except (KeyError, ValueError, TypeError, AttributeError):
            raise RuntimeError("百度云复核返回了无效的识别结果。") from None
