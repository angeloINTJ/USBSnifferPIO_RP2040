#!/usr/bin/env bash
# Runs a sequential benchmark of 1 round at 240 MHz and 250 MHz (-O3) on the Pico RP2040.
# Must be run after the 8-hour test has finished.
set -euo pipefail

SNIF_PORT="${1:-/dev/ttyACM0}"
OUT_DIR="$(cd "$(dirname "$0")" && pwd)/results"
STAMP="$(date +%Y%m%d_%H%M%S)"
LOG_FILE="$OUT_DIR/clock_sweep_${STAMP}.log"

mkdir -p "$OUT_DIR"

echo "=== Sequential clock sweep (240 MHz -> 250 MHz) ===" | tee "$LOG_FILE"
echo "Sniffer port: $SNIF_PORT | Log: $LOG_FILE" | tee -a "$LOG_FILE"

for FREQ in 240 250; do
    FQBN="rp2040:rp2040:rpipico:freq=${FREQ},opt=Optimize3"
    echo "" | tee -a "$LOG_FILE"
    echo "============================================================" | tee -a "$LOG_FILE"
    echo ">>> Testing ${FREQ} MHz (-O3) — FQBN: ${FQBN}" | tee -a "$LOG_FILE"
    echo "============================================================" | tee -a "$LOG_FILE"

    arduino-cli compile --fqbn "$FQBN" --library . extras/test_bench/sniffer_bench_dut 2>&1 | tail -n 5 | tee -a "$LOG_FILE"
    arduino-cli upload  --fqbn "$FQBN" -p "$SNIF_PORT" extras/test_bench/sniffer_bench_dut 2>&1 | tee -a "$LOG_FILE"
    sleep 2
    python3 -u extras/test_bench/stress_8h.py --rounds 1 --sniffer "$SNIF_PORT" 2>&1 | tee -a "$LOG_FILE"
done

echo "" | tee -a "$LOG_FILE"
echo "=== Clock sweep done. Log saved to: $LOG_FILE ===" | tee -a "$LOG_FILE"
