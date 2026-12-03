#!/usr/bin/env bash
# Captures USB traffic from the Pico 2 W with tshark (usbmon), saves a .pcapng to open in Wireshark
# and validates the continuity of the binary packets (header 0xA5 0x5A + seq).
set -euo pipefail

DURATION="${1:-10}"
OUT_DIR="$(cd "$(dirname "$0")" && pwd)/captures"
mkdir -p "$OUT_DIR"
STAMP="$(date +%Y%m%d_%H%M%S)"
PCAP_FILE="$OUT_DIR/pico2w_${STAMP}.pcapng"

# Check tshark and usbmon
if ! command -v tshark >/dev/null 2>&1; then
    echo "ERROR: tshark not found. Run ./extras/test_bench/setup_wireshark.sh first."
    exit 1
fi
if [ ! -e /dev/usbmon0 ]; then
    echo "Loading usbmon module..."
    sudo modprobe usbmon
fi

# Allow setting BUS and DEV manually via env: BUS=3 DEV=11 ./capture_wireshark.sh 10
if [ -z "${BUS:-}" ] || [ -z "${DEV:-}" ]; then
    echo "Raspberry Pi devices found via lsusb:"
    lsusb | grep -i "2e8a" || true
    echo ""
    # Prefer the Pico 2W (2e8a:f00f), then any other 2e8a
    LINE="$(lsusb | grep -i "2e8a:f00f" | head -n 1 || true)"
    if [ -z "$LINE" ]; then
        LINE="$(lsusb | grep -i "2e8a" | tail -n 1 || true)"
    fi
    if [ -z "$LINE" ]; then
        echo "ERROR: No Raspberry Pi device (VID 2e8a) found."
        exit 1
    fi
    BUS="$(echo "$LINE" | awk '{print $2}' | sed 's/^0*//')"
    DEV="$(echo "$LINE" | awk '{print $4}' | tr -d ':' | sed 's/^0*//')"
    echo "Selected automatically: Bus $BUS, Device $DEV ($LINE)"
    echo "(To choose another device, run: BUS=3 DEV=XX $0 $DURATION)"
fi

IFACE="usbmon${BUS}"
PICO2W_PORT="$(readlink -f /dev/serial/by-id/usb-Raspberry_Pi_Pico_2W_* 2>/dev/null | head -n 1 || echo /dev/ttyACM2)"
echo ""
echo "=== Capturing on interface ${IFACE} (Dev ${DEV}) for ${DURATION}s ==="
echo ".pcapng file: ${PCAP_FILE}"
echo ">> Now trigger the burst or stream on the Pico 2 W:"
echo "   python3 extras/test_bench/usb_bench.py ${PICO2W_PORT} --reset-seq --rate 2 --burst 100"
echo ""

# libpcap/dumpcap needs read+write access (0660) on /dev/usbmon*
if [ -r "/dev/${IFACE}" ] && [ -w "/dev/${IFACE}" ]; then
    dumpcap -i "$IFACE" -a "duration:${DURATION}" -w "$PCAP_FILE"
elif id -nG "$USER" | grep -qw wireshark; then
    # The user already belongs to the wireshark group, but this session has not reloaded groups yet
    sg wireshark -c "dumpcap -i '$IFACE' -a 'duration:${DURATION}' -w '$PCAP_FILE'"
else
    echo "ERROR: No rw permission on /dev/${IFACE}. Run: sudo chmod 660 /dev/usbmon* && newgrp wireshark"
    exit 1
fi

chmod 644 "$PCAP_FILE" 2>/dev/null || true

echo ""
echo "=== Analyzing capture (${PCAP_FILE}) ==="
python3 - "$PCAP_FILE" "$DEV" <<'PYEOF'
import subprocess, sys, struct

pcap_file = sys.argv[1]
dev_addr = sys.argv[2]

cmd = [
    "tshark", "-r", "-",
    "-Y", f"usb.device_address == {dev_addr} && usb.endpoint_address.direction == 1 && usb.data_len > 0",
    "-T", "fields",
    "-e", "frame.time_relative",
    "-e", "usbcom.data.in_payload",
    "-e", "usb.capdata",
]
with open(pcap_file, "rb") as f:
    res = subprocess.run(cmd, stdin=f, capture_output=True, text=True)

if res.returncode != 0:
    print("Error running tshark:", res.stderr)
    sys.exit(1)

seqs = []
lengths = set()
total_urbs = 0

for line in res.stdout.splitlines():
    parts = line.split("\t")
    if len(parts) < 2:
        continue
    hex_payload = (parts[1] if len(parts) > 1 and parts[1] else
                   (parts[2] if len(parts) > 2 else "")).strip()
    if not hex_payload:
        continue
    total_urbs += 1
    raw = bytes.fromhex(hex_payload.replace(":", ""))
    # There can be 1 or more binary packets 0xA5 0x5A in the same URB
    i = 0
    while i + 8 <= len(raw):
        if raw[i] == 0xA5 and raw[i + 1] == 0x5A:
            seq = struct.unpack_from("<I", raw, i + 2)[0]
            plen = raw[i + 6]
            if plen in (8, 16, 32, 64) and i + plen <= len(raw):
                seqs.append(seq)
                lengths.add(plen)
                i += plen
                continue
        i += 1

print(f"Bulk IN URBs with payload (Dev {dev_addr}): {total_urbs}")
print(f"Generator packets (0xA5 0x5A) decoded: {len(seqs)}")
if seqs:
    expected = seqs[-1] - seqs[0] + 1
    gaps = 0
    for a, b in zip(seqs, seqs[1:]):
        if b != a + 1:
            gaps += (b - a - 1) if b > a else 1
    print(f"First seq: {seqs[0]} | Last seq: {seqs[-1]} | Expected: {expected}")
    print(f"Observed sizes: {sorted(lengths)} bytes")
    print(f"Gaps/losses detected in Wireshark: {gaps}")
else:
    print("No 0xA5 0x5A packet found. Check that the burst was triggered during the capture.")
PYEOF

echo ""
echo "To open it in the Wireshark GUI:"
echo "  wireshark -Y \"usb.device_address == ${DEV} && usb.data_len > 0\" \"${PCAP_FILE}\""
