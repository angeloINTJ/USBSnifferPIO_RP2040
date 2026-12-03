#!/usr/bin/env bash
# compile_all.sh — compile every sketch this repository ships, as CI does, and
# fail on any compiler warning in this repository's own files.
#
#   extras/tools/compile_all.sh                  # the checkout this script is in
#   extras/tools/compile_all.sh --repo DIR       # another checkout, e.g. an older tag
#   extras/tools/compile_all.sh --out DIR        # where builds go (default: a temp dir);
#                                                # each image's folder in it is emptied first
#   extras/tools/compile_all.sh --allow-warnings # report warnings but still hash the
#                                                # image: for an A/B against v1.2.1 or
#                                                # older, whose hand-written PIO header
#                                                # warns in every sketch
#
# Needs arduino-cli with the arduino-pico core (rp2040:rp2040) installed. It
# compiles against whatever core arduino-cli has; CI runs it on 4.0.0, the
# oldest core the library supports, and on the latest.
#
# One line per image: "ok <name> <bytes> <sha256 of the .bin>". Two checkouts
# whose lines match built the same firmware, which is how a change that should
# not touch the firmware (a comment, a regenerated header) is proved not to.
#
# What it builds, and why each one:
#   - every example for the Pico (RP2040), the board the bench runs on;
#   - every example for the Pico 2 (RP2350), which the README says compiles;
#   - two build-flag variants the README documents: 1024-word buffers with
#     DMA_IRQ_0, and a two-buffer ring;
#   - the bench sketches: the sniffer under test (Pico) and the traffic
#     generator (Pico 2 W). Cores older than the Pico 2 W's board definition
#     do not have it, and that image is skipped with a line that says so.
#
# Warnings: the library compiles with no warning on 4.0.0 and 6.3.1
# (2026-12-03, `--warnings all`), and any warning in src/, examples/ or
# extras/ fails the run. Warnings from the core itself are not ours and are
# not counted.
set -u

here="$(cd "$(dirname "$0")" && pwd)"
repo="$(cd "$here/../.." && pwd)"
out=""
allow_warnings=0
while [ $# -gt 0 ]; do
    case "$1" in
        --repo) repo="$(cd "$2" && pwd)"; shift 2 ;;
        --out)  out="$2"; shift 2 ;;
        --allow-warnings) allow_warnings=1; shift ;;
        -h|--help) sed -n '2,34p' "$0"; exit 0 ;;
        *) echo "compile_all.sh: unknown option $1 (see --help)" >&2; exit 2 ;;
    esac
done
if [ -z "$out" ]; then
    out="$(mktemp -d "${TMPDIR:-/tmp}/compile_all.XXXXXX")"
fi
mkdir -p "$out"

if ! command -v arduino-cli >/dev/null 2>&1; then
    echo "compile_all.sh: arduino-cli is not on PATH; install it and the rp2040:rp2040 core first" >&2
    exit 2
fi

failures=0
built=0
skipped=0

# name | sketch folder (relative to the repo) | board | extra C++ flags
images=()
for ex in "$repo"/examples/*/; do
    n="$(basename "$ex")"
    images+=("$n|examples/$n|rpipico|")
done
for ex in "$repo"/examples/*/; do
    n="$(basename "$ex")"
    images+=("${n}_pico2|examples/$n|rpipico2|")
done
images+=("dual_core_sniffer_1024w_irq0|examples/dual_core_sniffer|rpipico|-DSNIFFER_DMA_BUF_WORDS=1024 -DSNIFFER_DMA_IRQ_INDEX=0")
images+=("basic_sniffer_2buf|examples/basic_sniffer|rpipico|-DSNIFFER_DMA_BUF_COUNT=2")
images+=("bench_sniffer_dut|extras/test_bench/sniffer_bench_dut|rpipico|")
images+=("bench_generator|extras/test_bench/pico2w_usb_generator|rpipico2w|")

for entry in "${images[@]}"; do
    IFS='|' read -r name sketch board flags <<<"$entry"
    fqbn="rp2040:rp2040:$board"
    if ! arduino-cli board details -b "$fqbn" >/dev/null 2>&1; then
        # Only the Pico 2 W may be missing: cores before its board definition
        # (4.0.0 among them) cannot build the generator. Any other missing
        # board means no core, or the wrong one, and must not pass as a skip:
        # with no core installed every image was skipped and the run exited 0.
        if [ "$board" = rpipico2w ]; then
            echo "SKIP $name: the installed core has no board $board"
            skipped=$((skipped + 1))
        else
            echo "FAIL $name: the installed core has no board $board (is rp2040:rp2040 installed?)"
            failures=$((failures + 1))
        fi
        continue
    fi
    # A build folder from an earlier run keeps its objects, and an object that
    # is not recompiled prints no warning: a rerun with the same --out passed a
    # header that warns in every sketch (seen 2026-12-03). Each image starts empty.
    rm -rf "${out:?}/$name"
    args=(compile --warnings all --fqbn "$fqbn" --library "$repo" --build-path "$out/$name")
    if [ -n "$flags" ]; then
        args+=(--build-property "compiler.cpp.extra_flags=$flags")
    fi
    log="$out/$name.log"
    if ! arduino-cli "${args[@]}" "$repo/$sketch" >"$log" 2>&1; then
        echo "FAIL $name: arduino-cli failed (last lines of $log):"
        tail -n 20 "$log" | sed 's/^/    /'
        failures=$((failures + 1))
        continue
    fi
    # The repository's path is matched as a literal prefix: put into a regular
    # expression, a path with "+" or "(" would match nothing and let warnings by.
    ours="$(awk -v p="$repo/" 'index($0, p) == 1 && substr($0, length(p) + 1) ~ /^(src|examples|extras)\/[^:]+:[0-9]+:[0-9]+: warning:/' "$log")"
    if [ -n "$ours" ]; then
        if [ "$allow_warnings" -eq 1 ]; then
            echo "WARN $name: $(printf '%s\n' "$ours" | wc -l) compiler warning(s) in this repository's files (allowed)"
        else
            echo "FAIL $name: compiler warnings in this repository's files:"
            printf '%s\n' "$ours" | sed 's/^/    /'
            failures=$((failures + 1))
            continue
        fi
    fi
    bin="$(find "$out/$name" -maxdepth 1 -name '*.ino.bin' -print -quit)"
    if [ -z "$bin" ]; then
        echo "FAIL $name: no .bin in $out/$name"
        failures=$((failures + 1))
        continue
    fi
    echo "ok $name $(stat -c %s "$bin") $(sha256sum "$bin" | cut -d' ' -f1)"
    built=$((built + 1))
done

core="$(arduino-cli core list 2>/dev/null | awk '$1 == "rp2040:rp2040" {print $2}')"
echo "compile_all: $built built, $skipped skipped, $failures failed (arduino-pico ${core:-unknown}; builds in $out)"
[ "$failures" -eq 0 ] && [ "$built" -gt 0 ]
