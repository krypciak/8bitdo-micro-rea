#!/usr/bin/env bash
# Probe the 8BitDo vendor GATT characteristic FF13 (handle 0x000E) with
# btgatt-client, keeping stdin open long enough to receive notifications.
#
# Usage:
#   sudo -v                       # enter your password once
#   tools/probe_ff13.sh E4:17:D8:1D:2F:38            # subscribe only
#   tools/probe_ff13.sh E4:17:D8:1D:2F:38 01 02 03   # probe bytes
#
# Logs are written to /tmp/opencode/ff13-<byte>-<timestamp>.log
set -uo pipefail

MAC=${1:-E4:17:D8:1D:2F:38}
shift || true
BYTES=("$@")
HOLD=${HOLD:-10}
IFACE=${IFACE:-hci0}
ADDRTYPE=${ADDRTYPE:-public}

stamp=$(date +%Y%m%d-%H%M%S)
if [ "${#BYTES[@]}" -eq 0 ]; then
    BYTES=("none")
fi

for b in "${BYTES[@]}"; do
    log="/tmp/opencode/ff13-${b}-${stamp}.log"
    {
        printf 'services\n'
        # GATT discovery is asynchronous; give it time to finish before
        # issuing value/notify commands.
        sleep 2
        if [ -n "${SEC:-}" ]; then
            printf 'set-security-retry y\n'
            printf 'set-security %s\n' "$SEC"
            sleep 1
        fi
        printf 'read-value 0x0007\n'   # Device Name (readable)
        printf 'read-value 0x0009\n'   # Appearance (readable)
        printf 'register-notify 0x000e\n'
        sleep 1
        if [ "$b" != "none" ]; then
            # btgatt-client parses bytes with strtol(..., base 0), so hex
            # values containing a-f need an explicit 0x prefix.
            case "$b" in
                0x*) hexval="$b" ;;
                *)   hexval="0x$b" ;;
            esac
            printf 'write-value 0x000e %s\n' "$hexval"
        fi
        # Keep the link active so the controller does not drop it during idle.
        for ((i = 0; i < HOLD / 2; i++)); do
            sleep 2
            printf 'read-value 0x0007\n'
        done
    } | timeout $((HOLD + 18)) sudo -n btgatt-client -i "$IFACE" -d "$MAC" -t "$ADDRTYPE" > "$log" 2>&1
    echo "=== byte=$b log=$log"
    cat "$log"
done
