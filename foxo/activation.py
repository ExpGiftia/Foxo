"""HTTPS client for first-use activation of the optional component."""

import re

import requests
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# Packaging obfuscation only. HTTPS and OS trust roots authenticate the server.
_ADDRESS = bytes.fromhex("d709da1dc7bff80ea0f2206ce4d027be3dc0fb9a8075ddd5b336962f6c408dff6617b6372fe8fd5ea2a593d687c958bee4bd0cf023da9079c54237d0599610eab6")
_ADDRESS_KEY = bytes.fromhex("80f8966b4319e10dc361b5038d6f72668f08f44c0c2bc73bb97008bbacea8c0b")


def _endpoint():
    return AESGCM(_ADDRESS_KEY).decrypt(_ADDRESS[:12], _ADDRESS[12:], None).decode("ascii")


def redeem(value):
    code = value.strip()
    if not re.fullmatch(r"[0-9]{6}", code):
        raise ValueError("请输入 6 位数字。")
    try:
        response = requests.post(_endpoint(), json={"code": code}, timeout=(5, 10),
                                 allow_redirects=False)
        if response.status_code == 429:
            raise ValueError("验证次数过多，请稍后使用新验证码重试。")
        if response.status_code == 403:
            raise ValueError("验证码无效、已使用或已过期。")
        if response.status_code == 200:
            try:
                key = response.json().get("key")
            except (ValueError, AttributeError):
                key = None
            if isinstance(key, str):
                return key
    except requests.RequestException:
        pass
    raise ValueError("无法连接授权服务或服务尚未就绪。")
