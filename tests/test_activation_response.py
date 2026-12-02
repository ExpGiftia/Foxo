import unittest
from unittest.mock import Mock,patch
import requests
from foxo import activation

class ActivationResponseTests(unittest.TestCase):
    def test_invalid_success_json_gives_service_error(self):
        reply=Mock(status_code=200)
        reply.json.side_effect=requests.exceptions.JSONDecodeError("bad", "x", 0)
        with patch.object(activation.requests,"post",return_value=reply):
            with self.assertRaisesRegex(ValueError,"服务"):
                activation.redeem("123456")

    def test_denied_and_limited_messages_are_preserved(self):
        for status,expected in ((403,"验证码"),(429,"次数")):
            with self.subTest(status=status),patch.object(activation.requests,"post",return_value=Mock(status_code=status)):
                with self.assertRaisesRegex(ValueError,expected):
                    activation.redeem("123456")
