#!/usr/bin/env python3
"""AmneziaWG GUI: one switch per awg-quick@ tunnel. The window itself is awg_gui.qml.

Tunnels run as systemd services (awg-quick@NAME), so closing this window keeps the VPN up.
Configs stay root-only in /etc/amnezia/amneziawg; setup.sh's polkit rule lets this user
start/stop them without a password. Everything else that needs root goes through root.sh (pkexec).
Self-check: python3 awg_gui.py --selftest
"""
import base64
import filecmp
import ipaddress
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import zlib
from collections import deque
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtCore import (Property, QLocale, QObject, QPointF, QProcess, QProcessEnvironment, QRectF, Qt, QTimer,
                            QUrl, Signal, Slot)
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap
from PySide6.QtNetwork import QLocalServer, QLocalSocket, QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon

HERE = Path(__file__).resolve().parent
CONFIG_DIR = Path.home() / ".config/amneziawg-gui"
LIST_FILE = CONFIG_DIR / "tunnels"  # names only: the configs' folder is root-only, we can't list it
STORE_FILE = CONFIG_DIR / "state.json"  # data used, and which tunnels reconnect by themselves
ROOT_INSTALLED = Path("/usr/local/libexec/amneziawg-gui-root")  # setup.sh's copy of root.sh
NAME_RE = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}")  # awg-quick's rule minus = and +, which systemd rejects
HISTORY = 60  # seconds of traffic in the graph
CAPS = [0, 2, 4, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 75, 100, 150, 200]  # the cap knob's stops, Mbit/s
STALL = 25  # seconds without an answer before a tunnel is restarted
INSTANCE = f"amneziawg-gui-{os.getuid()}"  # local socket name that keeps the app single-instance
IP_CHECK = "https://1.1.1.1/cdn-cgi/trace"  # no rate limit (ipinfo.io 429s shared VPN exits), no DNS needed
SPEED_CHECK = "https://speed.cloudflare.com/__down?bytes=25000000"
LIVE = ("active", "activating", "deactivating")
VPN_NAMES = {"tun420": "Windscribe", "utun420": "Windscribe", "throne-tun": "Throne"}
LAMPS = {"on": "#5b82ff", "busy": "#ffb547", "off": "#8f979f", "bad": "#ff5d6c"}  # tray icon colours


def unit(name):
    return f"awg-quick@{name}.service"


def systemctl(*args):
    return subprocess.run(["systemctl", *args], capture_output=True, text=True, timeout=20)


def unit_states(names):
    """systemd ActiveState per tunnel: active / activating / deactivating / failed / inactive."""
    if not names:
        return {}
    return dict(zip(names, systemctl("is-active", *map(unit, names)).stdout.split()))


def known_tunnels():
    names = set()
    if LIST_FILE.exists():
        names |= {n for n in LIST_FILE.read_text().split() if NAME_RE.fullmatch(n)}
    # also show tunnels started outside the GUI (e.g. `systemctl start awg-quick@x`)
    out = systemctl("list-units", "--plain", "--no-legend", "--state=active,activating", "awg-quick@*").stdout
    names |= {n for n in re.findall(r"awg-quick@(\S+)\.service", out) if NAME_RE.fullmatch(n)}
    return sorted(names)


def active_since(name):
    """When the tunnel came up, in CLOCK_MONOTONIC microseconds (the clock of time.monotonic)."""
    out = systemctl("show", "-p", "ActiveEnterTimestampMonotonic", "--value", unit(name)).stdout.strip()
    return int(out) if out.isdigit() and int(out) else int(time.monotonic() * 1e6)


def iface_bytes(name):
    stats = Path("/sys/class/net", name, "statistics")
    try:
        return int((stats / "rx_bytes").read_text()), int((stats / "tx_bytes").read_text())
    except OSError:
        return None


def other_vpns(own, net=Path("/sys/class/net")):
    """Tunnel interfaces that aren't ours: they fight over routes, or firewall everything else off."""
    found = []
    for dev in sorted(net.iterdir()):
        try:
            if (dev / "type").read_text().strip() == "65534" and (dev / "operstate").read_text().strip() != "down":
                found.append(dev.name)
        except OSError:  # went away while we looked
            pass
    return [VPN_NAMES.get(n, n) for n in found if n not in own]


def extras(name):
    """(cap in Mbit/s, WebRTC block) from the drop-in root.sh writes."""
    try:
        text = Path(f"/etc/systemd/system/{unit(name)}.d/amneziawg-gui.conf").read_text()
    except OSError:
        return 0, False
    m = re.match(r"# cap=(\d+) webrtc=([01])", text)
    return (int(m[1]), m[2] == "1") if m else (0, False)


def human(n, suffix=""):
    units = ("B", "KB", "MB", "GB", "TB")
    i = 0
    while n >= 1024 and i < len(units) - 1:
        n /= 1024
        i += 1
    return f"{n:.0f} {units[i]}{suffix}" if i == 0 else f"{n:.1f} {units[i]}{suffix}"


def duration(seconds):
    s = int(seconds)
    if s < 60:
        return f"{s} s"
    return f"{s // 60} min" if s < 3600 else f"{s // 3600} h {s // 60 % 60:02d} min"


def country(code):
    land = QLocale.codeToTerritory(code)
    return code if land == QLocale.Country.AnyCountry else QLocale.territoryToString(land)


def suggest_name(title):
    return re.sub(r"[^A-Za-z0-9_.-]", "", title).lstrip(".-")[:15] or "awg0"


def unused_name(name, taken):
    base, n = name, 2
    while name in taken:
        name = f"{base[:14 - len(str(n))]}-{n}"
        n += 1
    return name


def is_config(text):
    return bool(re.search(r"(?mi)^\s*\[Interface\]", text) and re.search(r"(?mi)^\s*\[Peer\]", text))


def find_config(node):
    """The first WireGuard/AmneziaWG config anywhere in an Amnezia link: it nests JSON inside JSON strings."""
    if isinstance(node, dict):
        node = list(node.values())
    if isinstance(node, list):
        return next(filter(None, map(find_config, node)), None)
    if isinstance(node, str):
        if node.lstrip().startswith("{"):
            try:
                return find_config(json.loads(node))
            except ValueError:
                return None
        if is_config(node):
            return node
    return None


def read_link(link):
    """(title, config) from an Amnezia vpn:// link: base64url of Qt-compressed JSON (4 size bytes, then zlib)."""
    try:
        code = "".join(link.strip().removeprefix("vpn://").split())
        data = base64.urlsafe_b64decode(code + "=" * (-len(code) % 4))
        if not data.lstrip().startswith(b"{"):
            data = zlib.decompressobj().decompress(data[4:], 4_000_000)  # bounded: links come from strangers
        server = json.loads(data)
        config = find_config(server)
    except (ValueError, zlib.error, RecursionError):
        raise ValueError("That vpn:// link is damaged or incomplete") from None
    if not config:
        raise ValueError("That vpn:// link has no AmneziaWG config in it")
    for placeholder, key, default in (("$PRIMARY_DNS", "dns1", "1.1.1.1"), ("$SECONDARY_DNS", "dns2", "1.0.0.1")):
        config = config.replace(placeholder, str(server.get(key) or default))
    return str(server.get("description") or ""), config


PIN_NOTE = "# added by AmneziaWG GUI: route the server itself outside the tunnel"


def pin_endpoint(text):
    """Keep traffic to the server itself out of the tunnel, like the Amnezia apps do.

    awg-quick only does that for AllowedIPs with a /0. With a split list that covers the server,
    the tunnel's own packets loop back into it: one handshake, then nothing. The hook resolves the
    endpoint (IP or hostname) at every connect and pins each address via the current route; that's
    harmless when the server isn't covered, so every split config gets it.
    shortcut: IPv4 only (getent ahostsv4); add an AAAA pass if an IPv6-only endpoint ever shows up.
    """
    # start clean, so that editing the endpoint of a pinned config moves the pin along
    text = "".join(line for line in text.splitlines(keepends=True) if "awg-pin-" not in line and PIN_NOTE not in line)
    # the name lands in a root shell hook, so only plain hostname/IPv4 characters are accepted
    m = re.search(r"(?mi)^\s*Endpoint\s*=\s*([A-Za-z0-9.-]+):\d+\s*$", text)
    nets = [ipaddress.ip_network(a.strip(), strict=False)
            for line in re.findall(r"(?mi)^\s*AllowedIPs\s*=\s*([^#\n]+)", text) for a in line.split(",") if a.strip()]
    if not m or any(n.version == 4 and n.prefixlen == 0 for n in nets):
        return text
    pins = "/run/awg-pin-%i"  # the IPs pinned at connect, so disconnect removes exactly those
    hook = (f"{PIN_NOTE}\n"
            f"PreUp = for ip in $(getent ahostsv4 {m[1]} | cut -d' ' -f1 | sort -u); do ip -4 route replace $ip/32 "
            f"$(ip -4 route get $ip | grep -oE '(via [0-9.]+ )?dev [^ ]+' | head -1) && echo $ip; done > {pins} || true\n"
            f"PostDown = for ip in $(cat {pins} 2>/dev/null); do ip -4 route del $ip/32 || true; done; rm -f {pins}\n")
    return re.sub(r"(?mi)^\s*\[Interface\][^\n]*\n", lambda h: h[0] + hook, text, count=1)


def root_hooks(text):
    """The commands a config would run as root on connect."""
    return re.findall(r"(?mi)^\s*(?:Pre|Post)(?:Up|Down)\s*=\s*(.+?)\s*$", text)


def add_usage(store, name, since, total, day):
    """Count what a tunnel moved since we last looked. Its counter restarts from 0 with every connection."""
    started, counted = store["seen"].get(name, (None, 0))
    new = total - counted if started == since and total >= counted else total
    store["seen"][name] = [since, total]
    if new:
        days = store["usage"].setdefault(name, {})
        days[day] = days.get(day, 0) + new
        for old in sorted(days)[:-62]:
            del days[old]


def last_error(log):
    """awg-quick echoes its commands as "[#] ...", and its clean-up comes after the error."""
    return next((line for line in reversed(log.splitlines()) if line.strip() and not line.startswith("[#]")), "")


def went_quiet(quiet, received, answered):
    """Has the server stopped answering? Silence alone proves nothing on an idle tunnel, so it takes
    either no byte since connecting, or pings that used to be answered."""
    return quiet >= (STALL if received else 10) and (answered or not received)


def draw_power(p, c, r, color, width):
    """Power glyph: an open ring with a bar through the gap."""
    p.setPen(QPen(QColor(color), width, Qt.SolidLine, Qt.RoundCap))
    p.setBrush(Qt.NoBrush)
    p.drawArc(QRectF(c.x() - r, c.y() - r, 2 * r, 2 * r), 120 * 16, 300 * 16)
    p.drawLine(QPointF(c.x(), c.y() - r * 1.25), QPointF(c.x(), c.y() - r * 0.2))


def tray_icon(color):
    pix = QPixmap(64, 64)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawEllipse(2, 2, 60, 60)
    draw_power(p, QPointF(32, 34), 15, "#14171b", 7)
    p.end()
    return QIcon(pix)


class Backend(QObject):
    changed = Signal()  # every second
    namesChanged = Signal()
    tunnelChanged = Signal()
    logChanged = Signal()
    drafted = Signal(str, str, str, str)  # old name or "", name, config, warning: open the editor with this
    saved = Signal()
    removed = Signal()
    toast = Signal(str)
    wanted = Signal()  # bring the window up

    def __init__(self):
        super().__init__()
        self._names, self.states = known_tunnels(), {}
        self.cur = self.shown = None  # the tunnel on the screen, and (name, state) as last drawn
        self.want = None  # the tunnel that should be up: if it stops by itself, that's news
        self.stopping = None
        self.failure = ""
        self.since = self.up_at = self.quiet_since = 0
        self.last = None  # (time, received, sent)
        self.delay, self.delay_at, self.answered, self.unroutable = "", 0.0, False, False
        self.silent = self.warned = self.was_up = False
        self.tries, self.retry_at = 0, 0.0
        self.rx, self.tx = deque(maxlen=HISTORY), deque(maxlen=HISTORY)
        self.ip = self.land = ""
        self.net, self.ip_reply = QNetworkAccessManager(self), None
        self.ping = None
        self._tunnel, self._log, self._state = {}, "", {}
        self.store = {"usage": {}, "seen": {}, "reconnect": {}}
        try:
            self.store.update(json.loads(STORE_FILE.read_text()))
        except (OSError, ValueError):
            pass
        self.saved_at = time.monotonic()
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(tray_icon(LAMPS["off"]), self)
            self.tray.activated.connect(lambda why: why == QSystemTrayIcon.Trigger and self.wanted.emit())
            self.tray.messageClicked.connect(self.wanted)
            self.build_menu()
            self.tray.show()
        self.poll()
        self.timer = QTimer(self, interval=1000, timeout=self.poll)
        self.timer.start()

    names = Property("QStringList", lambda self: self._names, notify=namesChanged)
    state = Property("QVariantMap", lambda self: self._state, notify=changed)
    tunnel = Property("QVariantMap", lambda self: self._tunnel, notify=tunnelChanged)
    log = Property(str, lambda self: self._log, notify=logChanged)
    caps = Property("QVariantList", lambda self: CAPS, constant=True)
    inTray = Property(bool, lambda self: self.tray is not None, constant=True)

    # --- running things -------------------------------------------------------------------------------

    def run(self, command, done, stdin=None):
        """Run a command without freezing the window, then call done(exit code, output, errors)."""
        proc = QProcess(self)

        def finished(code=-1, _status=None):
            errors = bytes(proc.readAllStandardError()).decode(errors="replace").strip()
            done(code, bytes(proc.readAllStandardOutput()).decode(errors="replace"),
                 proc.errorString() if code == -1 else errors or (f"{command[0]} failed (exit {code})" if code else ""))
            proc.deleteLater()

        proc.finished.connect(finished)
        proc.errorOccurred.connect(lambda e: finished() if e == QProcess.ProcessError.FailedToStart else None)
        proc.start(command[0], command[1:])
        if stdin is not None:
            proc.write(stdin.encode())
        proc.closeWriteChannel()

    def as_root(self, args, done, stdin=None, failed=lambda code: None):
        """Run root.sh. setup.sh's copy has its own polkit action, which remembers the password for a while."""
        ours = HERE / "root.sh"
        try:
            installed = filecmp.cmp(ROOT_INSTALLED, ours, shallow=False)  # an older copy may not know every command
        except OSError:
            installed = False

        def finished(code, out, err):
            if code == 0:
                done(out)
            else:
                if code != 126:  # 126: the password dialog was dismissed
                    self.toast.emit(err)
                failed(code)

        self.run(["pkexec", *([str(ROOT_INSTALLED)] if installed else ["/bin/bash", str(ours)]), *args], finished, stdin)

    def ctl(self, *args):
        self.run(["systemctl", *args], lambda code, _out, err: (code and self.toast.emit(err), self.poll()))

    def notify(self, text):
        if self.tray:
            self.tray.showMessage("AmneziaWG", text, tray_icon(LAMPS["busy"]))

    def save_store(self):
        self.saved_at = time.monotonic()
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        new = STORE_FILE.with_suffix(".new")
        new.write_text(json.dumps(self.store))
        os.replace(new, STORE_FILE)

    def save_names(self, names):
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        LIST_FILE.write_text("".join(f"{n}\n" for n in sorted(names)))
        self._names = known_tunnels()
        self.build_menu()
        self.poll()  # before the signal: the rows read the new states
        self.namesChanged.emit()

    def build_menu(self):
        if not self.tray:
            return
        menu = QMenu()
        self.actions = {}
        for name in self._names:
            self.actions[name] = menu.addAction(name)
            self.actions[name].setCheckable(True)
            self.actions[name].triggered.connect(lambda _on, n=name: self.toggle(n))
        menu.addSeparator()
        menu.addAction("Open AmneziaWG", self.wanted.emit)
        menu.addAction("Quit", QApplication.quit)
        self.tray.setContextMenu(menu)
        self.menu = menu  # the tray doesn't keep it alive

    # --- the once-a-second look at the tunnels -----------------------------------------------------------

    def poll(self):
        now = time.monotonic()
        self.states = unit_states(self._names)
        live = [n for n in self._names if self.states.get(n) in LIVE]
        if self.stopping not in live:
            self.stopping = None
        if self.want is None and not self.stopping and live:
            self.want = live[0]  # started before us, or outside the GUI
        wanted_state = self.states.get(self.want)
        self.cur = self.want if wanted_state in (*LIVE, "failed") else live[0] if live else None
        state = self.states.get(self.cur, "off")
        if (self.cur, state) != self.shown:
            self.shown = (self.cur, state)
            self.moved(state)
        if self.want and wanted_state == "inactive" and self.was_up:
            self.notify(f"{self.want} was disconnected")
            self.want = None
        if state == "active":
            self.sample(now)
        if self.want and state in ("active", "failed"):
            self.watch(now, state)
        if now - self.saved_at > 30:
            self.save_store()
        self.publish(now, state)

    def moved(self, state):
        """The shown tunnel changed state."""
        self.stop_ping()
        self.rx.clear()
        self.tx.clear()
        self.last, self.delay, self.answered, self.unroutable, self.silent = None, "", False, False, False
        self.ip = self.land = ""
        if state == "active":
            self.since = active_since(self.cur)
            self.up_at = self.quiet_since = self.since / 1e6
            self.was_up = True
            self.failure = ""
            self.start_ping()
        elif state == "failed":
            self.run(["journalctl", f"_SYSTEMD_UNIT={unit(self.cur)}", "-n", "20", "-o", "cat", "--no-pager", "-q"],
                     lambda _code, out, _err: setattr(self, "failure", last_error(out)))
            if not self.was_up:
                self.notify(f"{self.cur} could not connect")
        QTimer.singleShot(1500, self.fetch_ip)  # let routes and DNS settle first

    def sample(self, now):
        totals = iface_bytes(self.cur)
        if not totals:
            return
        if self.last:
            dt = max(now - self.last[0], 0.1)
            self.rx.append(max(totals[0] - self.last[1], 0) / dt)
            self.tx.append(max(totals[1] - self.last[2], 0) / dt)
            if totals[0] != self.last[1]:
                self.quiet_since = now
        self.last = (now, *totals)
        add_usage(self.store, self.cur, self.since, sum(totals), date.today().isoformat())
        if self.ping is None or self.ping.state() == QProcess.ProcessState.NotRunning:
            self.start_ping()

    def watch(self, now, state):
        """Notice a dead tunnel, and restart it if the user asked for that."""
        quiet = now - self.quiet_since
        if state == "active":
            self.silent = (self.last is not None and not self.unroutable
                           and went_quiet(quiet, self.last[1], self.answered))
            if not self.silent:
                if now - self.up_at > 60:
                    self.tries, self.warned = 0, False
                return
        elif not self.was_up:
            return  # it never worked, so trying again won't help
        again = self.store["reconnect"].get(self.want, True)
        if not self.warned:
            self.warned = True
            self.notify(f"{self.want} stopped answering." + (" Reconnecting." if again else ""))
        if again and now >= self.retry_at and (state == "failed" or quiet >= STALL):
            self.retry_at = now + min(STALL * 2 ** self.tries, 300)
            self.tries += 1
            self.ctl("restart", "--no-block", unit(self.want))

    def start_ping(self):
        """One ping process for the whole connection: it measures the delay and proves the server is there."""
        self.stop_ping()
        ping = self.ping = QProcess(self)
        env = QProcessEnvironment.systemEnvironment()
        env.insert("LC_ALL", "C")
        ping.setProcessEnvironment(env)

        def read():
            out = bytes(ping.readAllStandardOutput()).decode(errors="replace")
            times = re.findall(r"time=([\d.]+) ms", out)
            if times and ping is self.ping:
                self.delay, self.delay_at, self.answered = f"{float(times[-1]):.0f} ms", time.monotonic(), True
            if "Required key not available" in bytes(ping.readAllStandardError()).decode(errors="replace"):
                self.unroutable = True  # a split tunnel that doesn't carry 1.1.1.1: no answer means nothing then

        ping.readyReadStandardOutput.connect(read)
        ping.readyReadStandardError.connect(read)
        ping.start("ping", ["-n", "-i", "2", "-I", self.cur, "1.1.1.1"])

    def stop_ping(self):
        if self.ping:
            ping, self.ping = self.ping, None
            ping.finished.connect(ping.deleteLater)
            ping.kill()

    def publish(self, now, state):
        """Everything the window shows, in its own words."""
        where = country(self.land) if self.land else ""
        lamp, status, title, detail = {
            "active": ("on", "Connected", where or "Connected",
                       ", ".join(filter(None, [self.ip, f"for {duration(now - self.up_at)}"]))),
            "activating": ("busy", "Connecting", "Connecting", self.cur),
            "deactivating": ("busy", "Disconnecting", "Disconnecting", self.cur),
            "failed": ("bad", "Failed", "Could not connect", self.failure or "The log says why"),
        }.get(state, ("off", "Off", "Not connected", f"{self.ip}, {where}" if self.ip else ""))
        if not self._names:
            title, detail = "No tunnels yet", "Add a .conf file or a vpn:// link"
        warning = ""
        if self.cur and (others := other_vpns(self._names)):
            warning = f"{' and '.join(others)} is also on and may block this tunnel."
        if self.silent:
            lamp, status, title = "bad", "No reply", "No reply from server"
            detail = f"{self.cur}, silent for {duration(now - self.quiet_since)}"
            warning = warning or "Another VPN's firewall can cause this too."
        month = date.today().isoformat()[:7]
        used = {n: sum(b for d, b in self.store["usage"].get(n, {}).items() if d.startswith(month)) for n in self._names}
        fresh = state == "active" and now - self.delay_at < 7
        self._state = {
            "lamp": lamp, "status": status, "title": title, "detail": detail, "warning": warning,
            "live": state == "active", "cur": self.cur or "",
            "down": human(self.rx[-1], "/s") if self.rx else "—", "up": human(self.tx[-1], "/s") if self.tx else "—",
            "delay": self.delay if fresh and self.delay else "—", "rx": list(self.rx), "tx": list(self.tx),
            "rows": {n: {"on": self.states.get(n) in ("active", "activating"),
                         "used": f"{human(used[n])} this month" if used[n] else "Not used this month"}
                     for n in self._names},
        }
        self.changed.emit()
        if self.tray and (lamp, status, self.cur) != getattr(self, "tray_shown", None):
            self.tray_shown = (lamp, status, self.cur)
            self.tray.setIcon(tray_icon(LAMPS[lamp]))
            self.tray.setToolTip(f"AmneziaWG · {self.cur}: {status}" if self.cur else "AmneziaWG")
        if self.tray:
            for name, action in self.actions.items():
                action.setChecked(self._state["rows"][name]["on"])

    def fetch_ip(self):
        req = QNetworkRequest(QUrl(IP_CHECK))
        req.setTransferTimeout(8000)
        self.net.clearConnectionCache()  # a kept-alive connection still uses the route from before (dis)connecting
        reply = self.ip_reply = self.net.get(req)
        reply.finished.connect(lambda: self.got_ip(reply))

    def got_ip(self, reply):
        reply.deleteLater()
        if reply is not self.ip_reply:  # a newer check is already running
            return
        body = bytes(reply.readAll()).decode(errors="replace") if reply.error() == QNetworkReply.NoError else ""
        trace = dict(line.split("=", 1) for line in body.splitlines() if "=" in line)  # "ip=…\nloc=NL\n…"
        if "ip" in trace:
            self.ip, self.land = trace["ip"], trace.get("loc", "")
        else:
            QTimer.singleShot(30000, lambda: self.ip_reply is reply and self.fetch_ip())

    # --- what the window asks for --------------------------------------------------------------------------

    @Slot(str)
    def toggle(self, name):
        if self.states.get(name) in ("active", "activating"):
            self.want, self.stopping = None, name
            return self.ctl("stop", "--no-block", unit(name))
        self.want, self.was_up, self.tries, self.retry_at, self.warned = name, False, 0, 0.0, False
        self.failure = ""
        others = [unit(n) for n, state in self.states.items() if n != name and state in LIVE]
        if others:  # one tunnel at a time: two default routes would fight
            self.run(["systemctl", "stop", *others],
                     lambda code, _out, err: self.toast.emit(err) if code else self.ctl("start", "--no-block", unit(name)))
        else:
            self.ctl("start", "--no-block", unit(name))

    @Slot(str)
    def open_tunnel(self, name, speed=""):
        """Read one tunnel's settings for the settings screen."""
        cap, webrtc = extras(name)
        if not cap and self.states.get(name) == "active" and Path("/sys/class/net/ifbawg").exists():  # capped by hand
            live = subprocess.run(["tc", "qdisc", "show", "dev", "ifbawg"], capture_output=True, text=True).stdout
            if m := re.search(r"bandwidth (\d+)Mbit", live):
                cap = int(m[1])
        days = [date.today() - timedelta(n) for n in range(6, -1, -1)]
        used = [self.store["usage"].get(name, {}).get(d.isoformat(), 0) for d in days]
        size, label = (1024 ** 3, "GB") if max(used) >= 1024 ** 3 / 10 else (1024 ** 2, "MB")
        self._tunnel = {
            "name": name, "cap": min(CAPS, key=lambda c: abs(c - cap)), "webrtc": webrtc, "reconnect": self.store["reconnect"].get(name, True),
            "boot": systemctl("is-enabled", unit(name)).stdout.strip() == "enabled", "speed": speed, "unit": label,
            "days": [{"day": "Today" if d == days[-1] else d.strftime("%a"), "amount": f"{b / size:.1f}",
                      "level": round(12 * b / max(max(used), 1))} for d, b in zip(days, used)],
        }
        self.tunnelChanged.emit()

    def change(self, *args):
        name = args[1]
        self.as_root(args, lambda _out: self.open_tunnel(name), failed=lambda _code: self.open_tunnel(name))

    @Slot(str, bool)
    def set_boot(self, name, on):
        self.change("boot", name, "on" if on else "off")

    @Slot(str, bool)
    def set_webrtc(self, name, on):
        self.change("set", name, "webrtc", "1" if on else "0")

    @Slot(str, int)
    def set_cap(self, name, mbit):
        self.change("set", name, "cap", str(mbit))

    @Slot(str, bool)
    def set_reconnect(self, name, on):
        self.store["reconnect"][name] = on
        self.save_store()
        self.open_tunnel(name)

    @Slot(str)
    def speed_test(self, name):
        if self.states.get(name) != "active":
            return self.toast.emit(f"Connect {name} first")
        self.open_tunnel(name, "Testing")

        def done(_code, out, err):
            speed, size = (out.split() + ["0", "0"])[:2]  # exit 28 is our own 10-second limit, and a valid result
            if int(size) > 100_000:
                self.open_tunnel(name, f"{float(speed) * 8 / 1e6:.1f} Mbit/s")
            else:
                self.open_tunnel(name)
                self.toast.emit("The speed test got no data through this tunnel")

        # bound to the tunnel, so a split tunnel can't report the speed of the direct line
        self.run(["curl", "-s", "-o", "/dev/null", "-m", "10", "--interface", f"if!{name}",
                  "-w", "%{speed_download} %{size_download}", SPEED_CHECK], done)

    @Slot(str)
    def load_log(self, name):
        def done(_code, out, _err):
            self._log = re.sub(r"(?m)^(\w+ +\d+ [\d:]+) \S+ [^:]+:", r"\1", out).strip() or "Nothing logged yet"
            self.logChanged.emit()

        self.run(["journalctl", "-u", unit(name), "-n", "200", "-o", "short", "--no-pager", "-q"], done)

    @Slot(str)
    def copy(self, text):
        QApplication.clipboard().setText(text)
        self.toast.emit("Copied")

    def draft(self, title, text):
        """Show an incoming config in the editor, where the user names and saves it."""
        text = text.strip()
        try:
            if text.startswith("vpn://"):
                found, text = read_link(text)
                title = found or title
            elif not is_config(text):
                raise ValueError("That isn't an AmneziaWG config or a vpn:// link")
        except ValueError as e:
            return self.toast.emit(str(e))
        hooks = root_hooks(text)
        self.drafted.emit("", unused_name(suggest_name(title), self._names), text.strip() + "\n",
                          f"Runs these commands as root, so save it only if you trust it: {'; '.join(hooks)}" if hooks else "")

    @Slot()
    def open_file(self):
        path, _ = QFileDialog.getOpenFileName(None, "Add a tunnel", str(Path.home()),
                                              "AmneziaWG config (*.conf *.vpn *.txt);;All files (*)")
        if path:
            self.load_file(path)

    def load_file(self, path):
        try:
            with open(path, errors="replace") as f:
                self.draft(Path(path).stem, f.read(1_000_000))
        except OSError as e:
            self.toast.emit(f"Could not read that file: {e.strerror}")

    @Slot()
    def paste(self):
        self.draft("", QApplication.clipboard().text())

    @Slot(list, str)
    def drop(self, urls, text):
        url = QUrl(urls[0]) if urls else QUrl()
        self.load_file(url.toLocalFile()) if url.isLocalFile() else self.draft("", text)

    @Slot(str)
    def edit(self, name):
        self.as_root(["read", name], lambda text: self.drafted.emit(name, name, text, ""))

    @Slot(str, str, str)
    def save(self, old, name, text):
        name = name.strip()
        if not NAME_RE.fullmatch(name):
            return self.toast.emit("Use up to 15 letters, digits, _ . or - for the name")
        if name != old and name in self._names:
            return self.toast.emit(f"There is already a tunnel called {name}")
        if not is_config(text):
            return self.toast.emit("The config needs an [Interface] and a [Peer] part")
        try:
            text = pin_endpoint(text.strip() + "\n")
        except ValueError as e:
            return self.toast.emit(f"Check AllowedIPs: {e}")
        running = self.states.get(old) == "active"

        def done(_out):
            if old and old != name:
                for part in self.store.values():
                    if old in part:
                        part[name] = part.pop(old)
                self.want = None if self.want == old else self.want
                self.save_store()
            self.save_names({*self._names, name} - {old if old != name else None})
            self.saved.emit()
            if running:
                self.toast.emit("Turn the tunnel off and on to use the new config")

        def failed(code):
            if code == 3 and name not in self._names:  # made outside the GUI
                self.save_names({*self._names, name})

        self.as_root(["save", name, *([old] if old else [])], done, text, failed)

    @Slot(str)
    def export(self, name):
        path, _ = QFileDialog.getSaveFileName(None, "Export", str(Path.home() / f"{name}.conf"), "Config (*.conf)")
        if not path:
            return

        def done(text):
            try:
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)  # it holds the private key
                with open(fd, "w") as f:
                    os.fchmod(fd, 0o600)
                    f.write(text)
            except OSError as e:
                return self.toast.emit(f"Could not write that file: {e.strerror}")
            self.toast.emit(f"Saved {Path(path).name}. It contains your private key.")

        self.as_root(["read", name], done)

    @Slot(str)
    def remove(self, name):
        def done(_out):
            self.want = None if self.want == name else self.want
            for part in self.store.values():
                part.pop(name, None)
            self.save_store()
            self.save_names(set(self._names) - {name})
            self.removed.emit()

        self.as_root(["remove", name], done)

    def quit(self):
        self.stop_ping()
        self.save_store()


def selftest():
    assert human(0) == "0 B" and human(1536) == "1.5 KB" and human(5 * 1024**3) == "5.0 GB"
    assert human(2048, "/s") == "2.0 KB/s"
    assert [duration(s) for s in (5, 300, 3725)] == ["5 s", "5 min", "1 h 02 min"]
    assert country("NL") == "Netherlands" and country("??") == "??"
    for good in ("home-vpn.1", "_a", "x" * 15):
        assert NAME_RE.fullmatch(good)
    for bad in ("a/b", "a+b", "x" * 16, "", "..", "-rf", "a b", "a\n"):
        assert not NAME_RE.fullmatch(bad)
    assert suggest_name("My VPN (1)") == "MyVPN1" and suggest_name("((()") == "awg0" and suggest_name("..a") == "a"
    assert NAME_RE.fullmatch(suggest_name("a-very-long-config-name-here"))
    assert unused_name("a", []) == "a" and unused_name("a", ["a", "a-2"]) == "a-3"
    assert unused_name("x" * 15, ["x" * 15]) == "x" * 13 + "-2"

    conf = "[Interface]\nPrivateKey = x\n\n[Peer]\nEndpoint = 198.51.100.7:51820\nAllowedIPs = 1.0.0.0/8, 128.0.0.0/1, ::/0\n"
    pinned = pin_endpoint(conf)
    assert pinned.startswith("[Interface]\n# added by") and "getent ahostsv4 198.51.100.7 " in pinned
    assert pinned.index("PreUp") < pinned.index("PrivateKey") and pin_endpoint(pinned) == pinned  # once only
    moved = pin_endpoint(pinned.replace("= 198.51.100.7:", "= vpn.example.com:"))
    assert "getent ahostsv4 vpn.example.com " in moved and "198.51.100.7" not in moved
    full = conf.replace("128.0.0.0/1", "0.0.0.0/0")
    assert pin_endpoint(full) == full and pin_endpoint(pinned.replace("128.0.0.0/1", "0.0.0.0/0")) == full
    evil = conf.replace("198.51.100.7", "x;reboot")
    assert pin_endpoint(evil) == evil  # never splices shell syntax into a root hook
    assert root_hooks(conf) == [] and root_hooks(conf + "PostUp = touch /x\n") == ["touch /x"]

    inner = json.dumps({"config": conf + "DNS = $PRIMARY_DNS, $SECONDARY_DNS\n", "port": "1"})
    server = {"containers": [{"container": "amnezia-awg", "awg": {"last_config": inner}}], "description": "My box",
              "dns1": "9.9.9.9"}
    raw = json.dumps(server).encode()
    for data in (len(raw).to_bytes(4, "big") + zlib.compress(raw), raw):  # the apps accept both forms
        link = "vpn://" + base64.urlsafe_b64encode(data).decode().rstrip("=")
        assert read_link(link) == ("My box", conf + "DNS = 9.9.9.9, 1.0.0.1\n")
    for broken in ("vpn://", "vpn://abc", link[:-40], "vpn://" + base64.urlsafe_b64encode(b'{"a": 1}').decode()):
        try:
            read_link(broken)
        except ValueError:
            pass
        else:
            raise AssertionError(f"accepted {broken}")

    store = {"usage": {}, "seen": {}}
    for since, total, day in ((1, 100, "d1"), (1, 150, "d1"), (1, 180, "d2"), (2, 40, "d2"), (2, 40, "d2")):
        add_usage(store, "a", since, total, day)
    assert store["usage"]["a"] == {"d1": 150, "d2": 70}
    assert not went_quiet(9, 0, False) and went_quiet(10, 0, False)  # never answered
    assert not went_quiet(3600, 500, False) and not went_quiet(24, 500, True) and went_quiet(25, 500, True)

    assert last_error("[#] ip link add x\nName or service not known\n[#] ip link delete dev x\n") == "Name or service not known"

    with tempfile.TemporaryDirectory() as tmp:
        for name, kind, oper in (("lo", 772, "unknown"), ("home", 65534, "unknown"), ("tun420", 65534, "up"),
                                 ("tun1", 65534, "down"), ("wlan0", 1, "up")):
            Path(tmp, name).mkdir()
            Path(tmp, name, "type").write_text(f"{kind}\n")
            Path(tmp, name, "operstate").write_text(f"{oper}\n")
        assert other_vpns(["home"], Path(tmp)) == ["Windscribe"]

    os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
    _app = QApplication(sys.argv)
    backend, engine, warnings = Backend(), QQmlApplicationEngine(), []
    engine.warnings.connect(warnings.extend)
    engine.setInitialProperties({"backend": backend})
    engine.load(HERE / "awg_gui.qml")
    assert engine.rootObjects() and not warnings, [w.toString() for w in warnings]
    backend.stop_ping()
    del engine
    print("selftest ok")


def main():
    if "--selftest" in sys.argv:
        return selftest()
    app = QApplication(sys.argv)
    app.setApplicationName("AmneziaWG")  # tray entry's Id/Title in Plasma (default: "PySideApp")
    ping = QLocalSocket()
    ping.connectToServer(INSTANCE)
    if ping.waitForConnected(500):  # already running: the connection itself makes it show its window
        return
    app.setDesktopFileName("amneziawg-gui")  # lets Plasma match the window to its .desktop icon
    app.setWindowIcon(QIcon.fromTheme("network-vpn"))
    backend = Backend()
    app.setQuitOnLastWindowClosed(not backend.inTray)
    app.aboutToQuit.connect(backend.quit)
    engine = QQmlApplicationEngine()
    engine.setInitialProperties({"backend": backend})
    engine.load(HERE / "awg_gui.qml")
    if not engine.rootObjects():
        sys.exit(1)

    def second_launch():
        server.nextPendingConnection().deleteLater()
        backend.wanted.emit()

    QLocalServer.removeServer(INSTANCE)  # stale socket left by a crash (no one answered above)
    server = QLocalServer(backend)
    server.newConnection.connect(second_launch)
    server.listen(INSTANCE)
    code = app.exec()
    del engine  # before the backend it is bound to
    sys.exit(code)


if __name__ == "__main__":
    main()
