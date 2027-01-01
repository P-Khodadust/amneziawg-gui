<div align="center">

<img src="assets/banner.svg" alt="amneziawg-gui: a small VPN switch for Linux desktops" width="100%">

### A native Linux desktop app for AmneziaWG: drop in a `.conf`, flip its switch, you're through.

<a href="https://github.com/P-Khodadust/amneziawg-gui/actions/workflows/selftest.yml"><img alt="Selftest" src="https://github.com/P-Khodadust/amneziawg-gui/actions/workflows/selftest.yml/badge.svg"></a>
<a href="https://github.com/P-Khodadust/amneziawg-gui/releases/latest"><img alt="Latest release" src="https://img.shields.io/github/v/release/P-Khodadust/amneziawg-gui?style=flat-square&color=1f4fe0&label=release"></a>
<img alt="Linux" src="https://img.shields.io/badge/Linux-Fedora%20%C2%B7%20KDE%20Plasma-294172?style=flat-square&logo=fedora&logoColor=white">
<img alt="Python 3.12+" src="https://img.shields.io/badge/Python-3.12+-3776AB?style=flat-square&logo=python&logoColor=white">
<img alt="PySide6" src="https://img.shields.io/badge/Qt%206-PySide6-41CD52?style=flat-square&logo=qt&logoColor=white">
<img alt="AmneziaWG 3.x" src="https://img.shields.io/badge/AmneziaWG-3.x-1f4fe0?style=flat-square">
<img alt="No root GUI" src="https://img.shields.io/badge/GUI%20runs%20as-your%20user-3fb950?style=flat-square">
<a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/license-MIT-blue?style=flat-square"></a>

[Install](#-install) · [How it works](#-how-it-works) · [Troubleshooting](#-troubleshooting) · [Known limits](#%EF%B8%8F-known-limits)

</div>

---

A small desktop client (Python + Qt Quick) for [AmneziaWG](https://github.com/amnezia-vpn), the
WireGuard fork with traffic obfuscation that keeps working where plain WireGuard gets blocked. It drives the
official `awg-quick` tooling through systemd, so tunnels are real system services: **closing the window never
drops your VPN**, and the GUI itself never runs as root.

> Unofficial community project, not affiliated with Amnezia. It uses their open-source tools as-is.

## 🤕 The problem

On Linux, AmneziaWG is a command-line affair: `sudo awg-quick up wg0`, a terminal left open, and no idea whether
the tunnel actually passes traffic. "Interface up" is not "connected": a firewall from another VPN, a split
tunnel that routes the server through itself, or an overloaded path can all leave you with a tunnel that
*looks* fine and loads nothing.

## 🪄 The fix

One small window, one switch per tunnel, and a status you can trust:

- each switch follows the **systemd** state of `awg-quick@NAME.service`, so it matches reality,
- **"Connected" means the server answers.** If nothing comes back, the screen says **"No reply from server"** and for
  how long, and the tunnel is restarted for you,
- the **exit country and IP** are checked again after every connect and disconnect, so you see where you appear from.

## ✨ Features

| | |
|:--|:--|
| 🎚️ **A switch per tunnel** | all your tunnels in one list; turning one on turns the other off |
| 📈 **Live screen** | exit country and IP, speeds, a one-minute graph, and the delay through the tunnel |
| 🔄 **Reconnects by itself** | when the server stops answering for 25 seconds, with longer pauses if it stays dead |
| 🕵️ **WebRTC leak block** | browsers can't ask a STUN server for your address outside the tunnel; on for new tunnels |
| 🐢 **Download cap** | a knob that keeps big downloads from freezing everything else (CAKE, 2 to 200 Mbit/s) |
| 🚀 **Start with the computer** | connects at boot, before you log in |
| 📊 **Data used** | per tunnel, for each of the last seven days and this month |
| 📥 **Easy import** | drop a `.conf`, or paste a config or an Amnezia `vpn://` link, and read it before it is saved |
| ✏️ **Edit, rename, export** | in the app; it warns you when a new config wants to run its own commands as root |
| ⚠️ **Warnings** | another VPN is on, the server went quiet, or the tunnel dropped |
| ⏱️ **Speed test and log** | measured through the tunnel itself; the log is the real systemd journal |
| 🔁 **Split-tunnel loop fix** | if your `AllowedIPs` would route the server into its own tunnel, a host route for it is added |
| 🧭 **Tray icon** | its colour shows the state, its menu has every tunnel; closing the window hides it there |
| 🛡️ **No root GUI** | switching needs no password; changes go through one short, checked root script |

## 📸 Screenshots

| | | |
|:-:|:-:|:-:|
| <img src="assets/screenshots/home.png" alt="Connected: exit country, speeds, traffic graph and a switch per tunnel" width="260"> | <img src="assets/screenshots/settings.png" alt="Settings of one tunnel, with the download cap knob and data used" width="260"> | <img src="assets/screenshots/no-reply.png" alt="The tunnel is up but the server does not answer" width="260"> |
| **Connected** | **Settings of a tunnel** | **Up, but no reply** |

<p align="center"><img src="assets/screenshots/tray.png" alt="Tray icon: off, connecting, connected, no reply or failed" width="560"></p>

## 📦 Install

Tested on **Fedora 44, KDE Plasma 6 (Wayland)**.

```bash
git clone https://github.com/P-Khodadust/amneziawg-gui.git ~/amneziawg-gui
cd ~/amneziawg-gui
sudo bash setup.sh "$USER"
sed "s|@APP@|$PWD/awg_gui.py|" amneziawg-gui.desktop > ~/.local/share/applications/amneziawg-gui.desktop
```

Prefer a download? Grab `amneziawg-gui-<version>.tar.gz` from the [latest release](https://github.com/P-Khodadust/amneziawg-gui/releases/latest),
extract it somewhere permanent (the launcher points at it), and run the same last two commands inside it.

**Updating from 1.x?** Run `sudo bash setup.sh "$USER"` once more. It skips the packages you already have and installs
the new root script. Without it the app still works, but asks for your password on every change.

`setup.sh` (as root) enables the [`tigro/amneziawg`](https://copr.fedorainfracloud.org/coprs/tigro/amneziawg/)
Copr, installs `amneziawg-tools`, the `amneziawg-dkms` kernel module and PySide6, builds the module for your
running kernel, and adds the polkit rule and the root script.

Then open **AmneziaWG** from your app menu, press **Add a tunnel**, and flip its switch. ✨

> The Copr is third-party. When this was written, its source tarballs were byte-identical to the official
> `amnezia-vpn` GitHub release tags. Check again before you trust it.

## 🔧 How it works

```mermaid
flowchart LR
    G["🖥️ awg_gui.py + awg_gui.qml<br/>(your user)"] -- "systemctl start / stop / restart<br/>no password (polkit)" --> U["⚙️ awg-quick@NAME.service"]
    U --> Q["awg-quick up<br/>/etc/amnezia/amneziawg/NAME.conf"]
    Q --> K["🧩 amneziawg<br/>kernel module"]
    G -- "add, edit, boot, cap, WebRTC<br/>pkexec (password)" --> R["🔑 root.sh"]
    R --> C[("🔒 root-only<br/>configs")]
    R --> D["systemd drop-in<br/>cap and WebRTC block"]
    D --> U
    G -. "reads" .-> S["/sys/class/net/NAME/statistics"]
```

| File | Role |
|:--|:--|
| `awg_gui.py` | the backend: polling, reconnecting, data used, import, tray icon, `--selftest` |
| `awg_gui.qml` | the window |
| `root.sh` | everything that runs as root, with every argument checked |
| `amneziawg-gui.policy` | the polkit action for it, so the password is asked once in a while and not for every click |
| `setup.sh` | root setup: packages, kernel module, polkit rule, `root.sh` |
| `amneziawg-gui.desktop` | app-menu launcher template (`@APP@` is filled in at install) |

**The WebRTC block** is one nftables rule that lives exactly as long as the tunnel. WebRTC asks STUN servers "what is my
address?", and STUN packets carry a fixed cookie, so the rule can drop them on any port when they leave through anything
but the tunnel. If the rule can't be loaded, the tunnel doesn't start.

## 🔒 Security model

- **Configs hold private keys**, so they live in `/etc/amnezia/amneziawg/` as `root:root 0600`. The GUI can't read them
  without your password. `~/.config/amneziawg-gui/` holds only tunnel *names*, data used and the reconnect switches.
- **The polkit rule is narrow:** one user, a local active session, the verbs `start`/`stop`/`restart`, and unit
  names matching `^awg-quick@[A-Za-z0-9_.-]{1,15}\.service$`. Because you can't write the configs, you can't use
  it to run their `PostUp` hooks as root.
- **Every other change** goes through `root.sh` with your password. With `setup.sh` done, polkit remembers it for about
  five minutes, for this app only.
- **A config can run commands as root** through its `PostUp` lines. The app shows them in red before you save a new one.

## 🩺 Troubleshooting

<details>
<summary><b>"No reply from server" / connected but nothing loads</b></summary>

Another VPN is usually in the way. Kill-switch firewalls (for example Windscribe's "Firewall") block every
tunnel except their own, and TUN-mode proxies fight over routes. Disconnect them **and** turn their firewall
off, then reconnect. The screen names the other VPN when it can see it.
</details>

<details>
<summary><b>Handshake works, then nothing, and the upload counter explodes</b></summary>

Your config's split `AllowedIPs` covers the server's own IP, so after the first handshake the tunnel's packets
loop back into it. `awg-quick` only protects the server route for `0.0.0.0/0`. The app fixes this on import by
adding a host route for the endpoint. To fix an existing config by hand, add under `[Interface]`:

```ini
PreUp = ip -4 route replace SERVER_IP/32 $(ip -4 route get SERVER_IP | grep -oE '(via [0-9.]+ )?dev [^ ]+' | head -1)
PostDown = ip -4 route del SERVER_IP/32 || true
```
</details>

<details>
<summary><b>Big downloads stall, app updates fail, ping jumps to seconds</b></summary>

That's bufferbloat on the path to your server: at full speed a queue fills up and everything waits behind it. Open the
tunnel's settings, run the speed test with the **Download cap** off, then set the knob to around 80% of the result.

Did you paste the `ifbawg` lines from an older README into your config? Turning the knob removes them and takes over.
</details>

<details>
<summary><b>WebRTC leaks?</b></summary>

Turn on **Block WebRTC leaks** in the tunnel's settings. It stops a browser from learning your real address over any
connection other than the tunnel, which matters most for split tunnels and for IPv6 the tunnel doesn't carry. It only
works while the tunnel is up. Calls to services you keep outside a split tunnel may connect more slowly.

Check it on a page such as [browserleaks.com/webrtc](https://browserleaks.com/webrtc). Your address on the local
network isn't covered, but current browsers hide that one themselves.
</details>

## ⚠️ Known limits

- **Fedora only** for `setup.sh` (dnf + Copr). The app itself runs anywhere with systemd, polkit, PySide6 and `awg-quick`.
- **The kernel module tracks your kernel:** each kernel update also pulls its `kernel-devel` (~60 MB) so DKMS can
  rebuild, and the first install may bring in the newest kernel.
- **One tunnel at a time:** connecting one stops the other, since two full tunnels would fight over routes.
- **No kill switch.** If the tunnel goes down, and for a moment while it reconnects, traffic goes out directly.
- **Reconnecting, notifications and data used need the app running.** Closing the window is fine, it stays in the tray.
- **The split-tunnel fix** covers IPv4 endpoints, by address or hostname.
- **The speed test** downloads up to 25 MB from Cloudflare.

## 🧪 Develop & test

```bash
python3 awg_gui.py --selftest   # names, links, the split-tunnel fix, data used, and that the window loads
```

CI runs the same self-test on every push. Screenshots in this README are the real UI rendered with
made-up tunnels (documentation IPs).

## 📄 License

[MIT](LICENSE) © 2026 Pouya Khodadust
