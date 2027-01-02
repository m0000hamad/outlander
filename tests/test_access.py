import json
import unittest
from unittest.mock import patch

from console import access


class AccessTests(unittest.TestCase):
    def setUp(self):
        self.row = dict(name="<test>", port=39860, kind="socks5", user="u", secret="pass", id="a"*20)

    @patch.object(access.ops, "_gateway", return_value=("172.28.60.10", 10810))
    def test_only_tunnel(self, _):
        cfg = json.loads(access.config(self.row, "127.0.0.1"))
        self.assertEqual(cfg["inbounds"][0]["settings"]["auth"], "password")
        self.assertEqual(cfg["outbounds"], [{"protocol": "socks", "settings": {"address":"172.28.60.10","port":10810}}])
        self.assertEqual(len(access.links(self.row, "example.org")), 2)
        self.row["kind"] = "mtproto"
        self.assertIn("socks5://172.28.60.10:10810", access.config(self.row, "127.0.0.1"))
        self.assertIn("t.me/proxy?", access.links(self.row, "example.org")[0])

    def test_no_outbound(self):
        with patch.object(access.ops, "inventory", return_value={"channels": []}):
            with self.assertRaises(ValueError):
                access.create("mtproto", 39860, "test")

    def test_page(self):
        with patch.object(access, "records", return_value=[self.row]), patch.object(access, "details", return_value=None):
            for lang in ("fa", "en"):
                html = access.page(dict(lang=lang, csrf="token", channels=[], proxy_host="example.org", flash=""))
                self.assertIn("&lt;test&gt;", html)
                self.assertIn("t.me/socks?", html)
                self.assertIn('name="_csrf"', html)
