# Outlander

Chained, multi-protocol proxy infrastructure for a single Ubuntu box.

- **Console**: a small bilingual (Persian/English) web UI (:8099) to paste outbound links, add port/IP forwards and apply them instantly.
- **Panel**: 3x-ui (the Sanaei panel) on host networking, so REALITY and per-client stats see real client IPs.
- **Gateway**: a separate Xray instance that owns *egress*. It turns any share link (`vless://`, `vmess://`, `trojan://`, `ss://`, `hysteria2://`, `tuic://`) into a health-checked upstream, balances across all of them with `leastPing`, and falls back to direct.
- **Extra protocols**: Hysteria2 (salamander obfs + port hopping) and TUIC via sing-box, bridged into the gateway over authenticated SOCKS5.
- **Forwarding**: nftables DNAT for ports/IPs and a UDP range for port hopping, plus an optional HAProxy SNI router.

Everything is generated from `config/inventory.json` by a zero-dependency Python CLI, so no upstream credentials ever land in the repository.

Persian guide: [README.fa.md](README.fa.md)

## Install

The installer tries Amazon ECR and Docker Hub for Python. If both builds fail on Ubuntu 22.04 or 24.04, it uses debootstrap and signed Ubuntu packages from https://mirror.arvancloud.ir/ubuntu. Override the mirror with `sudo env OUTLANDER_UBUNTU_MIRROR=https://archive.ubuntu.com/ubuntu bash scripts/install.sh`. This fallback needs extra disk space and working DNS. Other uncached services still require GHCR. To retry just the console, run `sudo bash scripts/build-console.sh && sudo docker compose up -d --no-build console`.

```bash
(set -e; if [ -d "$HOME/outlander/.git" ]; then git -C "$HOME/outlander" pull --ff-only; else git clone https://github.com/m0000hamad/outlander.git "$HOME/outlander"; fi; cd "$HOME/outlander"; sudo bash scripts/install.sh; make doctor)
```

This command can be rerun from any directory. It updates an existing checkout in `~/outlander`, preserves local data, and stops if an update or installation fails. An unrelated non-empty directory is never overwritten.


Then open the console at `http://<server>:8099`, log in with the printed credentials and paste your
CDN link(s) into **outbounds**.

The installer provisions Docker, BBR/fq, the `.env` secrets, renders configs, starts the stack, sets panel credentials and wires the panel's outbound to the gateway.

## Daily commands

```bash
python3 -m outlander add '<link>' --tag cdn3 [--group cdn] [--resolve 1.2.3.4] [--via cdn2]
python3 -m outlander list
python3 -m outlander rm cdn3
python3 -m outlander render && docker compose restart gateway
python3 -m outlander forward add --proto tcp --listen 3389 --target 10.0.0.5:3389
python3 -m outlander forward render
make test | make doctor | make backup | make panel
```

For server migration, use **Backup / Restore** in the web console to export/import outbound settings,

## Ports

| Purpose | Port |
|---|---|
| Console | `CONSOLE_PORT` (8099) |
| Panel | `PANEL_PORT` (2050) |
| REALITY | 443/tcp |
| VLESS+WS behind CDN | 8080/tcp |
| VLESS+WS+TLS | 8443/tcp |
| Trojan | 2087/tcp |
| Shadowsocks-2022 | 8388/tcp+udp |
| Hysteria2 | 8443/udp (+ 20000-40000/udp hop) |
| TUIC | 8444/udp |
| Gateway SOCKS (localhost only) | 10808 |

## Removing

Run this from any directory on the Ubuntu host. It locates the installed checkout and performs a full removal, including data and peer tunnels:

```bash
SCRIPT="$(sudo grep -rl --include='uninstall.sh' -- '--purge-peers' /opt /srv /root /home 2>/dev/null | head -n1)"; [ -n "$SCRIPT" ] && sudo bash "$SCRIPT" --purge-data --purge-peers --remove-dir --yes || echo "Outlander uninstall script not found"
```

Runtime state is always removed; `.env`, `config/`, `data/`, `certs/` and `backups/` are kept
unless you pass `--purge-data`. Docker itself is never touched. Peer tunnel services left by other
installations are reported and kept unless you pass `--purge-peers`, which removes every
`ol-peer-*` container and `/etc/outlander-peers`.

## Docs

- [docs/CONSOLE.md](docs/CONSOLE.md) - the web UI
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) - how the pieces fit and why
- [docs/PANEL.md](docs/PANEL.md) - creating inbounds in 3x-ui
- [docs/CDN.md](docs/CDN.md) - CDN fronting, origin lockdown, parameters
- [docs/PROTOCOLS.md](docs/PROTOCOLS.md) - which protocol to use when
- [docs/FORWARDING.md](docs/FORWARDING.md) - ports, IPs, SNI routing
- [docs/PEERS.md](docs/PEERS.md) - manage peer servers and isolated SSH/REALITY/XHTTP port tunnels
- [docs/OPERATIONS.md](docs/OPERATIONS.md) - day-2 operations

Use it in line with local law and your provider's terms.
panel user data and TLS certificates are not included.
