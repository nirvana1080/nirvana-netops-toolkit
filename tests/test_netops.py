import contextlib
import io
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
import netops  # noqa: E402


class TestSubnet(unittest.TestCase):
    def test_slash24(self):
        info = netops.subnet_info("192.168.1.10/24")
        self.assertEqual(info["network"], "192.168.1.0/24")
        self.assertEqual(info["netmask"], "255.255.255.0")
        self.assertEqual(info["broadcast"], "192.168.1.255")
        self.assertEqual(info["usable_hosts"], 254)

    def test_slash30(self):
        info = netops.subnet_info("10.0.0.1/30")
        self.assertEqual(info["usable_hosts"], 2)
        self.assertEqual(info["first_usable"], "10.0.0.1")
        self.assertEqual(info["last_usable"], "10.0.0.2")


class TestSweep(unittest.TestCase):
    def test_rejects_large_range(self):
        with self.assertRaises(ValueError):
            netops.sweep("10.0.0.0/16")

    def test_localhost_range(self):
        result = netops.sweep("127.0.0.0/30", timeout=1.0)
        self.assertEqual(result["scanned"], 2)
        self.assertIn("127.0.0.1", result["alive"])


class TestDns(unittest.TestCase):
    def test_localhost_resolves(self):
        result = netops.dns_check("localhost")
        self.assertTrue(result["ok"])
        self.assertTrue(result["addresses"])


class TestPort(unittest.TestCase):
    def test_closed_port(self):
        result = netops.port_check("127.0.0.1", 59999, timeout=1.0)
        self.assertFalse(result["open"])


class TestReport(unittest.TestCase):
    def test_build_report_summary_and_table(self):
        checks = [
            ("dns", {"host": "example.com", "ok": True,
                     "addresses": ["93.184.216.34"]}),
            ("port", {"host": "example.com", "port": 443, "open": False,
                      "ms": 12, "error": "timed out"}),
            ("subnet", netops.subnet_info("192.168.1.10/24")),
        ]
        report = netops.build_report(checks, ticket="INC0012345",
                                     generated_at="2026-12-29 00:00 UTC")
        self.assertIn("# Network diagnostics report", report)
        self.assertIn("**Ticket:** INC0012345", report)
        self.assertIn("1 passed, 1 failed, 1 info", report)
        self.assertIn("| DNS check | PASS | 93.184.216.34 |", report)
        self.assertIn("| TCP port check | FAIL |", report)
        self.assertIn("```json", report)

    def test_build_report_escapes_table_cells(self):
        checks = [("dns", {"host": "x", "ok": False,
                           "error": "bad|name\nsecond line", "addresses": []})]
        report = netops.build_report(checks)
        self.assertIn("bad\\|name second line", report)

    def test_collect_report_subnet_only(self):
        checks = netops.collect_report(subnet="10.0.0.1/30")
        self.assertEqual([name for name, _ in checks], ["subnet"])
        self.assertEqual(checks[0][1]["usable_hosts"], 2)

    def test_report_cli_writes_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.md")
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = netops.main(["report", "--subnet", "192.168.1.0/24",
                                  "--ticket", "INC0000001",
                                  "--output", path])
            self.assertEqual(rc, 0)
            with open(path, encoding="utf-8") as fh:
                content = fh.read()
            self.assertIn("INC0000001", content)
            self.assertIn("192.168.1.0/24", content)

    def test_report_cli_needs_a_check(self):
        with contextlib.redirect_stderr(io.StringIO()):
            with self.assertRaises(SystemExit):
                netops.main(["report"])


if __name__ == "__main__":
    unittest.main()
