import os
import sys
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


if __name__ == "__main__":
    unittest.main()
