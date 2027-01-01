# Nirvana NetOps Toolkit

A small, dependency-free command-line toolkit for L1/L2 remote support and
network operations engineers. It bundles the checks support engineers run
every day — DNS resolution, TCP port reachability, HTTP status, and subnet
math — into one readable Python tool that works on Windows, macOS, and Linux
with nothing to install beyond Python 3.9+.

Built from real service-desk experience: when a user says "internet is not
working" or "the application is down", you need facts in seconds, not guesses.

## Features

- **DNS check** — resolve a hostname and list its addresses
- **Port check** — test whether a TCP port is reachable, with timeout control
- **HTTP check** — fetch status code and response time for a URL
- **Ping sweep** — find alive hosts in a subnet (up to /24)
- **Subnet calculator** — network address, broadcast, usable host range and
  count for any IPv4 CIDR
- **Ticket-ready report** — run several checks at once and get one Markdown
  report (summary table + raw JSON) to paste into a ticket or save to a file
- **JSON output** — every command can emit JSON for tickets, scripts, and
  automation

## Quick start

```bash
git clone https://github.com/nirvana1080/nirvana-netops-toolkit.git
cd nirvana-netops-toolkit
python3 src/netops.py dns example.com
python3 src/netops.py port example.com 443
python3 src/netops.py http https://example.com
python3 src/netops.py subnet 192.168.1.10/24
python3 src/netops.py sweep 192.168.1.0/24
python3 src/netops.py report --host vpn.company.com --port 443 --ticket INC0012345
```

Add `--json` to any command for machine-readable output:

```bash
python3 src/netops.py port vpn.company.com 443 --json
```

## Example output

```text
$ python3 src/netops.py subnet 192.168.1.10/24
Network:        192.168.1.0/24
Netmask:        255.255.255.0
Broadcast:      192.168.1.255
Usable range:   192.168.1.1 - 192.168.1.254
Usable hosts:   254
```

### Ticket-ready report

Combine checks into one Markdown report you can paste into a ticket
(add `--output report.md` to save it to a file instead):

```bash
python3 src/netops.py report --host vpn.company.com --port 443 \
    --subnet 192.168.1.10/24 --ticket INC0012345
```

```markdown
# Network diagnostics report

**Ticket:** INC0012345
**Generated:** 2026-12-29 16:23 UTC
**Summary:** 2 passed, 0 failed, 1 info

| Check | Status | Detail |
| --- | --- | --- |
| DNS check | PASS | 203.0.113.10 |
| TCP port check | PASS | vpn.company.com:443 OPEN (38 ms) |
| Subnet calculation | INFO | 192.168.1.0/24, ... |
```

The full report also includes the raw JSON results for evidence.

## Why this exists

Remote support engineers repeat the same first-response checks on every
ticket: Is DNS resolving? Is the port open? Is the service actually down or
is it the user's network? This toolkit turns those checks into one command
whose output can be pasted straight into a ticket as evidence.

## Roadmap

- [x] Ping sweep for a subnet range
- [x] Ticket-ready Markdown report generator
- [ ] Windows diagnostics collector (ipconfig, route table, DNS cache)
- [ ] VPN/Zscaler connectivity checklist mode

## Contributing

Issues and pull requests are welcome. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT — see [LICENSE](LICENSE).
