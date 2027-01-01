
import json
import unittest
from unittest.mock import patch

from console import ops
from outlander import render


class OutboundDiagnosticsTests(unittest.TestCase):
    def setUp(self):
        self.inventory = render.default_inventory()
        self.channel = render.add_channel(self.inventory, "trojan://pass@example.com:443#one")
        self.tag = render.outbound_tag(self.channel)

    def test_real_probe_is_pinned_before_normal_routing(self):
        config = render.gateway_config(self.inventory)
        inbound_tag = f"probe-{self.tag}"
        inbound = next(item for item in config["inbounds"] if item["tag"] == inbound_tag)
        self.assertEqual(inbound["settings"]["auth"], "password")
        self.assertEqual(config["routing"]["rules"][0]["inboundTag"], [inbound_tag])
        self.assertEqual(config["routing"]["rules"][0]["outboundTag"], self.tag)
        self.assertTrue(config["policy"]["system"]["statsOutboundDownlink"])

    def test_reset_filters_to_the_selected_outbound(self):
        stats = {"stat": [{"name": f"outbound>>>{self.tag}>>>traffic>>>uplink", "value": "23"}]}
        with patch.object(ops, "_docker", side_effect=[(201, b'{"Id":"exec"}'), (200, json.dumps(stats).encode())]) as docker:
            self.assertEqual(ops.outbound_stats(self.tag, reset=True), {self.tag: {"uplink": 23}})
        command = docker.call_args_list[0].args[2]["Cmd"]
        self.assertIn(f"--pattern=outbound>>>{self.tag}>>>", command)
        self.assertIn("--reset", command)

