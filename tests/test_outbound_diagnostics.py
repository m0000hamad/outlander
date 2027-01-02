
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


    def test_latency_excludes_docker_and_handles_failure(self):
        network = (200, b'{"NetworkSettings":{"Networks":{"ol-core":{"IPAddress":"127.0.0.1"}}}}')
        with patch.object(ops, "_docker", return_value=network), \
                patch.object(ops.probe, "socks5_http_reachable", side_effect=[True, False]), \
                patch.object(ops.time, "monotonic", side_effect=[1.0, 1.427, 3.0]):
            self.assertEqual(ops.outbound_latency_ms(self.inventory, self.channel), 427)
            self.assertIsNone(ops.outbound_latency_ms(self.inventory, self.channel))

    def test_latency_output_per_row(self):
        from console import ui
        row = dict(tag="one", enabled=True, group="cdn", scheme="ss", endpoint="example.org", detail="")
        for lang in ("fa", "en"):
            page = ui.outbounds(dict(lang=lang, flash="", channels=[row, dict(row, tag="two")], csrf="test"))
            self.assertEqual(page.count('class="real-ping"'), 2)
            self.assertIn('event.submitter !== button', page)

    def test_real_json_uses_authenticated_form_and_returns_ms(self):
        from console import app
        from unittest.mock import Mock
        handler = Mock(path="/outbounds/diagnostics", headers={"Accept": "application/json"})
        handler._session.return_value = "test"
        handler._form.return_value = {"_csrf": app.csrf_for("test"), "mode": "real", "tag": "one"}
        with patch.object(ops, "inventory", return_value=self.inventory), \
                patch.object(ops, "outbound_latency_ms", return_value=427) as run:
            app.Handler.do_POST(handler)
            handler._send.assert_called_once_with(200, '{"ms": 427}', "application/json")
            handler._form.return_value["_csrf"] = "invalid"
            app.Handler.do_POST(handler)
            self.assertEqual(handler._send.call_args.args[0], 400)
            run.assert_called_once()
