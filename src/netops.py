#!/usr/bin/env python3
"""Nirvana NetOps Toolkit — first-response network checks for support engineers.

Dependency-free (Python 3.9+ standard library only).
Commands: dns, port, http, subnet, sweep, report.
Add --json for machine-readable output.
"""

import argparse
import datetime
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


def _md_escape(value):
    """Escape a value for safe use inside a Markdown table cell."""
    return str(value).replace("\\", "\\\\").replace("|", "\\|").replace(
        "\r\n", " ").replace("\n", " ").replace("\r", " ")


def _check_status(name, result):
    """Return PASS / FAIL / INFO for one check result."""
    if name == "dns":
        return "PASS" if result.get("ok") else "FAIL"
    if name == "port":
        return "PASS" if result.get("open") else "FAIL"
    if name == "http":
        return "PASS" if result.get("ok") else "FAIL"
    if name == "sweep":
        return "PASS" if result.get("alive_count") else "FAIL"
    return "INFO"  # subnet and anything else is informational


def _check_detail(name, result):
    if name == "dns":
        if result.get("ok"):
            return ", ".join(result.get("addresses", []))
        return result.get("error") or "did not resolve"
    if name == "port":
        state = "OPEN" if result.get("open") else "CLOSED/unreachable"
        detail = f"{result.get('host')}:{result.get('port')} {state} ({result.get('ms')} ms)"
        return detail + (f" — {result['error']}" if result.get("error") else "")
    if name == "http":
        detail = f"{result.get('url')} -> HTTP {result.get('status')} ({result.get('ms')} ms)"
        return detail + (f" — {result['error']}" if result.get("error") else "")
    if name == "sweep":
        alive = ", ".join(result.get("alive", [])) or "none"
        return (f"{result.get('alive_count')} of {result.get('scanned')} hosts "
                f"alive in {result.get('network')}: {alive}")
    if name == "subnet":
        return (f"{result.get('network')}, netmask {result.get('netmask')}, "
                f"broadcast {result.get('broadcast')}, usable "
                f"{result.get('first_usable')} - {result.get('last_usable')} "
                f"({result.get('usable_hosts')} hosts)")
    return json.dumps(result, sort_keys=True)


_CHECK_TITLES = {
    "dns": "DNS check",
    "port": "TCP port check",
    "http": "HTTP check",
    "sweep": "Ping sweep",
    "subnet": "Subnet calculation",
}


def build_report(checks, title="Network diagnostics report", ticket=None,
                 generated_at=None):
    """Build a ticket-ready Markdown report from (name, result) check pairs.

    `checks` is an iterable of (name, result-dict) pairs as returned by
    dns_check / port_check / http_check / sweep / subnet_info.
    """
    checks = list(checks)
    if generated_at is None:
        generated_at = datetime.datetime.now(
            datetime.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    statuses = [_check_status(name, result) for name, result in checks]
    passed = statuses.count("PASS")
    failed = statuses.count("FAIL")
    info = statuses.count("INFO")

    lines = [f"# {_md_escape(title)}", ""]
    if ticket:
        lines.append(f"**Ticket:** {_md_escape(ticket)}  ")
    lines += [f"**Generated:** {generated_at}  ",
              f"**Summary:** {passed} passed, {failed} failed, {info} info",
              "",
              "| Check | Status | Detail |",
              "| --- | --- | --- |"]
    for (name, result), status in zip(checks, statuses):
        lines.append(
            f"| {_md_escape(_CHECK_TITLES.get(name, name))} | {status} | "
            f"{_md_escape(_check_detail(name, result))} |")
    lines += ["", "## Raw results", "", "```json",
              json.dumps({name: result for name, result in checks}, indent=2),
              "```", ""]
    return "\n".join(lines)


def collect_report(host=None, port=None, url=None, subnet=None, sweep_cidr=None,
                   timeout=3.0):
    """Run the requested checks and return [(name, result), ...]."""
    checks = []
    if host:
        checks.append(("dns", dns_check(host)))
        if port is not None:
            checks.append(("port", port_check(host, port, timeout)))
    if url:
        checks.append(("http", http_check(url)))
    if subnet:
        checks.append(("subnet", subnet_info(subnet)))
    if sweep_cidr:
        checks.append(("sweep", sweep(sweep_cidr)))
    return checks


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

    p = sub.add_parser("report", parents=[common],
                       help="Ticket-ready Markdown report from several checks")
    p.add_argument("--host", help="Hostname for the DNS (and port) check")
    p.add_argument("--port", type=int, help="TCP port to check on --host")
    p.add_argument("--url", help="URL for the HTTP check")
    p.add_argument("--subnet", help="CIDR for the subnet calculation")
    p.add_argument("--sweep", dest="sweep_cidr",
                   help="CIDR to ping-sweep (max /24)")
    p.add_argument("--ticket", help="Ticket ID to include, e.g. INC0012345")
    p.add_argument("--title", default="Network diagnostics report")
    p.add_argument("--timeout", type=float, default=3.0)
    p.add_argument("--output", help="Write the report to this file "
                                    "instead of stdout")

    args = parser.parse_args(argv)

    if args.command == "report":
        if args.port is not None and not args.host:
            parser.error("report --port needs --host")
        if not any((args.host, args.url, args.subnet, args.sweep_cidr)):
            parser.error("report needs at least one of "
                         "--host, --url, --subnet, --sweep")
        try:
            checks = collect_report(host=args.host, port=args.port,
                                    url=args.url, subnet=args.subnet,
                                    sweep_cidr=args.sweep_cidr,
                                    timeout=args.timeout)
        except ValueError as exc:
            print(f"Error: {exc}", file=sys.stderr)
            return 2
        if args.json:
            print(json.dumps({name: result for name, result in checks},
                             indent=2))
            return 0
        report = build_report(checks, title=args.title, ticket=args.ticket)
        if args.output:
            with open(args.output, "w", encoding="utf-8") as fh:
                fh.write(report)
            print(f"Report written to {args.output}")
        else:
            print(report, end="")
        return 0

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
