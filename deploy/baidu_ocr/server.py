"""Operator-owned bridge for Baidu's high-accuracy OCR with locations."""

import base64
import hmac
import json
import os
import threading
import time
from io import BytesIO
from urllib.parse import urlencode

import requests
from PIL import Image

MAX_FORM = 4 * 1024 * 1024
TOKEN_URL = "https://aip.baidubce.com/oauth/2.0/token"
OCR_URL = "https://aip.baidubce.com/rest/2.0/ocr/v1/accurate"


class Baidu:
    def __init__(self, app_key, secret):
        self.app_key = app_key
        self.secret = secret
        self.lock = threading.Lock()
        self.token = ""
        self.expiry = 0

    def access_token(self, rejected=None):
        with self.lock:
            if self.token and self.token != rejected and time.monotonic() < self.expiry:
                return self.token
            resp = requests.post(TOKEN_URL, data={"grant_type": "client_credentials",
                                 "client_id": self.app_key, "client_secret": self.secret},
                                 timeout=(3, 6), allow_redirects=False)
            resp.raise_for_status()
            data = resp.json()
            token = data.get("access_token")
            if resp.status_code != 200 or not isinstance(token, str) or not token:
                raise ValueError("Token acquisition failed")
            self.expiry = time.monotonic() + max(0, int(data["expires_in"]) - 60)
            self.token = token
            return token

    def recognize(self, form):
        rejected = None
        for _ in range(2):
            token = self.access_token(rejected)
            resp = requests.post(OCR_URL, params={"access_token": token}, data=form,
                                 headers={"Content-Type": "application/x-www-form-urlencoded"},
                                 timeout=(3, 12), allow_redirects=False)
            resp.raise_for_status()
            data = resp.json()
            if resp.status_code != 200 or not isinstance(data, dict):
                raise ValueError("Unexpected OCR response")
            if data.get("error_code") not in (110, 111):
                break
            rejected = token
        if "error_code" in data:
            code = data["error_code"]
            return "502 Bad Gateway", {"error_code": code if type(code) is int else -1}
        if not isinstance(data.get("words_result"), list):
            raise ValueError("Missing OCR rows")
        return "200 OK", {"words_result": data["words_result"]}


def application(provider, relay_token):
    expected = ("Bearer " + relay_token).encode("ascii")

    def handle(env):
        if env["PATH_INFO"] != "/ocr/baidu":
            return "404 Not Found", {}
        if env["REQUEST_METHOD"] != "POST":
            return "405 Method Not Allowed", {}
        try:
            supplied = env.get("HTTP_AUTHORIZATION", "").encode("latin1")
        except UnicodeEncodeError:
            return "401 Unauthorized", {}
        if not hmac.compare_digest(supplied, expected):
            return "401 Unauthorized", {}
        if env.get("CONTENT_TYPE") != "image/jpeg":
            return "415 Unsupported Media Type", {}
        try:
            size = int(env.get("CONTENT_LENGTH") or 0)
            if not 0 < size <= MAX_FORM:
                return "413 Payload Too Large", {}
            raw = env["wsgi.input"].read(size)
            with Image.open(BytesIO(raw)) as img:
                if img.format != "JPEG" or min(img.size) < 15 or max(img.size) > 4096:
                    return "400 Bad Request", {}
                img.verify()
            form = urlencode({"image": base64.b64encode(raw), "language_type": "JAP",
                              "probability": "true"})
        except (ValueError, OSError, Image.DecompressionBombError):
            return "400 Bad Request", {}
        if len(form) > MAX_FORM:
            return "413 Payload Too Large", {}
        try:
            return provider.recognize(form)
        except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError):
            return "502 Bad Gateway", {}

    def wsgi(env, start):
        status, data = handle(env)
        body = json.dumps(data).encode()
        start(status, [("Content-Type", "application/json"), ("Cache-Control", "no-store"),
                       ("Content-Length", str(len(body)))])
        return [body]
    return wsgi


if __name__ == "__main__":
    from waitress import serve
    credentials = [os.environ[name].strip() for name in
                   ("BAIDU_OCR_APP_KEY", "BAIDU_OCR_SECRET_KEY", "FOXO_BAIDU_RELAY_TOKEN")]
    if not all(credentials):
        raise SystemExit("Set the Baidu OCR credentials and relay token before starting.")
    serve(application(Baidu(*credentials[:2]), credentials[2]), host="127.0.0.1",
          port=8702, max_request_body_size=MAX_FORM)
