#!/usr/bin/env python3
"""Nirvana NetOps Toolkit — first-response network checks for support engineers.

Dependency-free (Python 3.9+ standard library only).
Commands: dns, port, http, subnet, sweep. Add --json for machine-readable output.
"""

import argparse
import ipaddress
import json
import platform
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request


def dns_check(host):
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror as exc:
        return {"host": host, "ok": False, "error": str(exc), "addresses": []}
    addresses = sorted({info[4][0] for info in infos})
    return {"host": host, "ok": bool(addresses), "addresses": addresses}


def port_check(host, port, timeout=3.0):
    start = time.monotonic()
    try:
        with socket.create_connection((host, port), timeout=timeout):
            elapsed = round((time.monotonic() - start) * 1000)
            return {"host": host, "port": port, "open": True, "ms": elapsed}
    except OSError as exc:
        elapsed = round((time.monotonic() - start) * 1000)
        return {"host": host, "port": port, "open": False, "ms": elapsed,
                "error": str(exc)}


def http_check(url, timeout=10.0):
    if not url.startswith(("http://", "https://")):
        url = "https://" + url
    req = urllib.request.Request(url, headers={"User-Agent": "netops-toolkit/0.1"})
    start = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            elapsed = round((time.monotonic() - start) * 1000)
            return {"url": url, "status": resp.status, "ms": elapsed, "ok": True}
    except urllib.error.HTTPError as exc:
        elapsed = round((time.monotonic() - start) * 1000)
        return {"url": url, "status": exc.code, "ms": elapsed, "ok": False}
    except (urllib.error.URLError, OSError) as exc:
        elapsed = round((time.monotonic() - start) * 1000)
        return {"url": url, "status": None, "ms": elapsed, "ok": False,
                "error": str(exc)}


def _ping_once(host, timeout=1.0):
    system = platform.system().lower()
    if system == "windows":
        cmd = ["ping", "-n", "1", "-w", str(int(timeout * 1000)), host]
    else:
        cmd = ["ping", "-c", "1", "-W", str(max(1, int(timeout))), host]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout + 2)
        if proc.returncode == 0:
            return True
    except (OSError, subprocess.TimeoutExpired):
        pass
    # Fallback: TCP probe. A refused connection still proves the host is up
    # (it answered with RST); only silence means down/filtered.
    for port in (443, 80, 22):
        sock = socket.socket()
        sock.settimeout(timeout)
        try:
            err = sock.connect_ex((host, port))
            if err in (0, 111, 61, 10061):  # open or refused = host alive
                return True
        except OSError:
            pass
        finally:
            sock.close()
    return False


def sweep(cidr, timeout=1.0, max_hosts=254):
    net = ipaddress.ip_network(cidr, strict=False)
    hosts = list(net.hosts())
    if len(hosts) > max_hosts:
        raise ValueError(
            f"Range too large: {len(hosts)} hosts (max {max_hosts}). "
            "Use a /24 or smaller.")
    alive = [str(h) for h in hosts if _ping_once(str(h), timeout)]
    return {"network": str(net), "scanned": len(hosts),
            "alive_count": len(alive), "alive": alive}


def subnet_info(cidr):
    net = ipaddress.ip_network(cidr, strict=False)
    hosts = list(net.hosts())
    return {
        "network": str(net),
        "netmask": str(net.netmask),
        "broadcast": str(net.broadcast_address),
        "first_usable": str(hosts[0]) if hosts else None,
        "last_usable": str(hosts[-1]) if hosts else None,
        "usable_hosts": len(hosts),
        "total_addresses": net.num_addresses,
    }


def render(command, result):
    if command == "dns":
        if result["ok"]:
            print(f"{result['host']} resolves to:")
            for addr in result["addresses"]:
                print(f"  {addr}")
        else:
            print(f"{result['host']} did not resolve: {result.get('error', '')}")
    elif command == "port":
        state = "OPEN" if result["open"] else "CLOSED/unreachable"
        print(f"{result['host']}:{result['port']} is {state} ({result['ms']} ms)")
        if not result["open"] and result.get("error"):
            print(f"  {result['error']}")
    elif command == "http":
        print(f"{result['url']} -> HTTP {result['status']} ({result['ms']} ms)")
        if result.get("error"):
            print(f"  {result['error']}")
    elif command == "sweep":
        print(f"Scanned {result['scanned']} hosts in {result['network']}: "
              f"{result['alive_count']} alive")
        for addr in result["alive"]:
            print(f"  {addr}")
    elif command == "subnet":
        print(f"Network:        {result['network']}")
        print(f"Netmask:        {result['netmask']}")
        print(f"Broadcast:      {result['broadcast']}")
        print(f"Usable range:   {result['first_usable']} - {result['last_usable']}")
        print(f"Usable hosts:   {result['usable_hosts']}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--json", action="store_true", help="JSON output")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("dns", parents=[common], help="Resolve a hostname")
    p.add_argument("host")

    p = sub.add_parser("port", parents=[common], help="Check a TCP port")
    p.add_argument("host")
    p.add_argument("port", type=int)
    p.add_argument("--timeout", type=float, default=3.0)

    p = sub.add_parser("http", parents=[common], help="Check an HTTP(S) URL")
    p.add_argument("url")
    p.add_argument("--timeout", type=float, default=10.0)

    p = sub.add_parser("sweep", parents=[common], help="Ping sweep a subnet")
    p.add_argument("cidr", help="e.g. 192.168.1.0/24 (max /24)")
    p.add_argument("--timeout", type=float, default=1.0)

    p = sub.add_parser("subnet", parents=[common], help="IPv4 subnet calculator")
    p.add_argument("cidr", help="e.g. 192.168.1.10/24")

    args = parser.parse_args(argv)

    try:
        if args.command == "dns":
            result = dns_check(args.host)
        elif args.command == "port":
            result = port_check(args.host, args.port, args.timeout)
        elif args.command == "http":
            result = http_check(args.url, args.timeout)
        elif args.command == "sweep":
            result = sweep(args.cidr, args.timeout)
        else:
            result = subnet_info(args.cidr)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(result, indent=2))
    else:
        render(args.command, result)
    return 0


if __name__ == "__main__":
    sys.exit(main())
