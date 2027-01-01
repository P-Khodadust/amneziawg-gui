#!/bin/bash
# Root setup for AmneziaWG and awg_gui.py. Run it once, and again after an update that changes root.sh.
#  - AmneziaWG tools + DKMS kernel module from the tigro/amneziawg Copr
#    (its source tarballs were byte-identical to the official amnezia-vpn GitHub tags on 2026-10-28)
#  - PySide6 for the GUI, and the tools behind the download cap, the WebRTC block and the speed test
#  - a polkit rule so <user> can start/stop awg-quick@ tunnels without a password
#  - root.sh, the only part that runs as root, with a polkit action that asks for the password once in a while
# Usage: sudo bash setup.sh "$USER"   (or: pkexec bash setup.sh "$USER")
set -euo pipefail
user=${1:?usage: setup.sh <user>}
id "$user" >/dev/null
cd "$(dirname "$(readlink -f "$0")")"

packages=(amneziawg-tools amneziawg-dkms python3-pyside6 iproute-tc nftables curl iputils)
if ! rpm -q "${packages[@]}" >/dev/null || ! modinfo amneziawg >/dev/null 2>&1; then
    dnf -y copr enable tigro/amneziawg
    dnf -y install "${packages[@]}" "kernel-devel-$(uname -r)"
    # the RPM scriptlet can run before this kernel's headers land in the same transaction (and hides the failure)
    dkms autoinstall -k "$(uname -r)"
fi
modprobe amneziawg
echo "amneziawg kernel module loaded: $(modinfo -F version amneziawg)"

cat > /etc/polkit-1/rules.d/50-amneziawg-gui.rules <<EOF
// Written by amneziawg-gui/setup.sh: lets $user start/stop AmneziaWG tunnels without a password.
// Configs stay root-only in /etc/amnezia/amneziawg, so this can't be used to run their PostUp hooks.
polkit.addRule(function (action, subject) {
    if (action.id == "org.freedesktop.systemd1.manage-units" &&
        subject.user == "$user" && subject.local && subject.active &&
        /^awg-quick@[A-Za-z0-9_.-]{1,15}\.service\$/.test(action.lookup("unit")) &&
        ["start", "stop", "restart"].indexOf(action.lookup("verb")) >= 0) {
        return polkit.Result.YES;
    }
});
EOF
chmod 644 /etc/polkit-1/rules.d/50-amneziawg-gui.rules
install -D -m 755 root.sh /usr/local/libexec/amneziawg-gui-root
install -m 644 amneziawg-gui.policy /usr/share/polkit-1/actions/io.github.p-khodadust.amneziawg-gui.policy
echo "setup done"
