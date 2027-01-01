#!/bin/bash
# Everything amneziawg-gui does as root, run through pkexec. The caller is a normal user,
# so every argument is checked here.
#   read NAME                 print the config
#   save NEW [OLD] <config    create a tunnel, or change OLD (and rename it if NEW differs)
#   remove NAME
#   boot NAME on|off          connect at boot, one tunnel at most
#   set NAME cap MBIT         limit downloads, 0 for no limit
#   set NAME webrtc 0|1       block WebRTC's address probes outside the tunnel
# cap and webrtc live in a world-readable systemd drop-in, so the GUI can show them without a password.
set -euo pipefail
export LC_ALL=C PATH=/usr/sbin:/usr/bin
umask 077
confs=/etc/amnezia/amneziawg

fail() { echo "$1" >&2; exit "${2:-1}"; }
check() { [[ $1 =~ ^[A-Za-z0-9_][A-Za-z0-9_.-]{0,14}$ ]] || fail "'$1' isn't a valid tunnel name"; }
unit() { echo "awg-quick@$1.service"; }
dropin() { echo "/etc/systemd/system/$(unit "$1").d/amneziawg-gui.conf"; }

# STUN is how WebRTC asks "what is my address?". Its packets carry a fixed cookie, so they can be told apart
# on any port. Root's packets are left alone: the tunnel's own traffic may imitate STUN on purpose.
# shortcut: UDP only, as in today's browsers; add TCP if one starts to send STUN probes over it.
webrtc='add table inet amneziawg_gui; delete table inet amneziawg_gui; table inet amneziawg_gui { chain out { type filter hook output priority 0; oifname != { "lo", "%i" } meta skuid != 0 udp length > 27 @th,96,32 0x2112a442 drop; }; }'
# Downloads are shaped on the way in, through a helper interface, so the queue builds here and not on the path.
uncap='tc qdisc del dev %i ingress 2>/dev/null; ip link del ifbawg 2>/dev/null'
cap="$uncap; ip link add ifbawg type ifb && ip link set ifbawg up && tc qdisc add dev %i handle ffff: ingress && tc filter add dev %i parent ffff: matchall action mirred egress redirect dev ifbawg && tc qdisc add dev ifbawg root cake bandwidth MBITmbit besteffort"

write_dropin() { # NAME MBIT WEBRTC
    local file; file=$(dropin "$1")
    if [[ $2 == 0 && $3 == 0 ]]; then
        rm -f -- "$file"
        rmdir -- "${file%/*}" 2>/dev/null || true
    else
        mkdir -p -m 755 -- "${file%/*}"
        {
            echo "# cap=$2 webrtc=$3 (written by amneziawg-gui)"
            echo "[Service]"
            if [[ $3 == 1 ]]; then # no "-" before nft: a tunnel that can't block leaks must not start
                echo "ExecStartPre=nft '$webrtc'"
                echo "ExecStopPost=-nft delete table inet amneziawg_gui"
            fi
            if [[ $2 != 0 ]]; then
                echo "ExecStartPost=-sh -c '${cap/MBIT/$2}'"
                echo "ExecStopPost=-sh -c '$uncap'"
            fi
        } > "$file"
        chmod 644 -- "$file"
    fi
    systemctl daemon-reload
}

command=${1:-} name=${2:-}
check "$name"
conf=$confs/$name.conf
case $command in
read)
    cat -- "$conf" ;;
save)
    old=${3:-}
    [[ -z $old ]] || check "$old"
    [[ $name == "$old" || ! -e $conf ]] || fail "There is already a tunnel called '$name'" 3
    mkdir -p -m 700 "$confs"
    tmp=$(mktemp "$confs/.new.XXXXXX")
    trap 'rm -f -- "$tmp"' EXIT
    cat > "$tmp"
    grep -qi '^\s*\[Interface\]' "$tmp" || fail "The config is empty" # never replace a good one with nothing
    if [[ -n $old && $old != "$name" ]]; then
        systemctl stop "$(unit "$old")" # needs the old config to take the tunnel down
        boot=$(systemctl is-enabled "$(unit "$old")" 2>/dev/null || true)
        systemctl disable -q "$(unit "$old")"
        mv -- "$tmp" "$conf"
        rm -f -- "$confs/$old.conf"
        if [[ -e $(dropin "$old") ]]; then
            from=$(dropin "$old") to=$(dropin "$name")
            rm -rf -- "${to%/*}"
            mv -- "${from%/*}" "${to%/*}"
        fi
        systemctl daemon-reload
        [[ $boot != enabled ]] || systemctl enable -q "$(unit "$name")"
    else
        mv -- "$tmp" "$conf"
        [[ -n $old ]] || write_dropin "$name" 0 1 # new tunnels start with the WebRTC block on
    fi ;;
remove)
    systemctl stop "$(unit "$name")"
    systemctl disable -q "$(unit "$name")"
    rm -f -- "$conf"
    write_dropin "$name" 0 0 ;;
boot)
    [[ ${3:-} == on || ${3:-} == off ]] || fail "boot needs on or off"
    for link in /etc/systemd/system/multi-user.target.wants/awg-quick@*.service; do
        [[ ! -L $link ]] || [[ $3 == off && ${link##*/} != "$(unit "$name")" ]] || systemctl disable -q "${link##*/}"
    done
    [[ $3 == off ]] || systemctl enable -q "$(unit "$name")" ;;
set)
    mbit=0 block=0 file=$(dropin "$name") value=${4:-}
    if [[ -e $file && $(head -1 -- "$file") =~ cap=([0-9]+)\ webrtc=([01]) ]]; then
        mbit=${BASH_REMATCH[1]} block=${BASH_REMATCH[2]}
    fi
    live=$(systemctl is-active "$(unit "$name")" || true)
    case ${3:-} in
    cap)
        [[ $value =~ ^(0|[1-9][0-9]{0,3})$ ]] || fail "'$value' isn't a speed in Mbit/s"
        mbit=$value
        [[ ! -e $conf ]] || sed -i '/ifbawg/d' "$conf" # the hand-written cap from older READMEs: this one replaces it
        write_dropin "$name" "$mbit" "$block"
        hook=$uncap
        [[ $mbit == 0 ]] || hook=${cap/MBIT/$mbit}
        [[ $live != active ]] || sh -c "${hook//%i/$name}" || [[ $mbit == 0 ]] || fail "The cap could not be applied" ;;
    webrtc)
        [[ $value == [01] ]] || fail "webrtc needs 0 or 1"
        block=$value
        write_dropin "$name" "$mbit" "$block"
        if [[ $live == active && $block == 1 ]]; then
            nft "${webrtc//%i/$name}"
        elif [[ $live == active ]]; then
            nft delete table inet amneziawg_gui 2>/dev/null || true
        fi ;;
    *) fail "set needs cap or webrtc" ;;
    esac ;;
*) fail "unknown command '$command'" ;;
esac
