# Test bench: Pico 2 W generator, Wireshark and USBSnifferPIO_RP2040

Measures how many packets the sniffer decodes, against Wireshark as the reference. A Raspberry Pi Pico 2 W generates numbered Full-Speed traffic, Wireshark (`usbmon`) on the Linux host records what the host received, and a Raspberry Pi Pico running the library taps the same cable. The results so far are in [docs/VERIFICATION.md](../../docs/VERIFICATION.md); [AGENTS.md](../../AGENTS.md), "Measuring without being fooled", says what this bench can and cannot show.

## Files

| File | Purpose |
| :--- | :--- |
| `pico2w_usb_generator/pico2w_usb_generator.ino` | Generator firmware for the Pico 2 W: numbered binary packets (`0xA5 0x5A` and a sequence number) at a set rate, length and payload |
| `sniffer_bench_dut/sniffer_bench_dut.ino` | Firmware for the sniffer under test (a Pico running `USBSnifferPIO_RP2040`), driven over serial, with no per-packet printing |
| `stress_8h.py` | Runs rounds of profiles for a number of rounds or hours and writes `REPORT.md`, `results.csv` and `results.jsonl` |
| `setup_wireshark.sh` | Installs `wireshark` and `tshark`, loads `usbmon` and gives the `wireshark` group access to it |
| `capture_wireshark.sh` | One `usbmon` capture with `dumpcap`, analyzed with `tshark` |
| `usb_bench.py` | Sends single commands to the generator from a terminal |
| `run_clock_sweep.sh` | One round at 240 and 250 MHz, from the v1.1.0 single-core work |
| `OPTIMIZATION_LOG.md` | The optimization steps that led to v1.1.0 (dated record, in Portuguese) |

## 1. Prepare Wireshark (once)

```bash
./extras/test_bench/setup_wireshark.sh
```

Log out and back in (or run `newgrp wireshark`) so the new group applies.

## 2. Flash the generator (Pico 2 W)

```bash
arduino-cli compile --fqbn rp2040:rp2040:rpipico2w extras/test_bench/pico2w_usb_generator
arduino-cli upload  --fqbn rp2040:rp2040:rpipico2w -p /dev/serial/by-id/usb-Raspberry_Pi_Pico_2W_<serial>-if00 extras/test_bench/pico2w_usb_generator
```

## 3. Flash the sniffer under test (Pico)

Pass `--library` with the repository path, so that an older copy in `~/Arduino/libraries` does not take its place:

```bash
arduino-cli compile --fqbn rp2040:rp2040:rpipico --library . extras/test_bench/sniffer_bench_dut
arduino-cli upload  --fqbn rp2040:rp2040:rpipico -p /dev/serial/by-id/usb-Raspberry_Pi_Pico_<serial>-if00 extras/test_bench/sniffer_bench_dut
```

Use the `/dev/serial/by-id/` paths: `/dev/ttyACM*` numbers change between plugs.

## 4. Tap the generator's cable

```text
Pico 2 W USB cable          Sniffer (Pico)
──────────────────          ──────────────
D+ (green)  ──[100 Ω]─────► GP2
D- (white)  ──[100 Ω]─────► GP3
GND (black) ──────────────► GND
(VBUS not connected)
```

## 5. Run

One round (about 45 s) to check the setup:

```bash
python3 extras/test_bench/stress_8h.py --rounds 1 --sniffer /dev/serial/by-id/usb-Raspberry_Pi_Pico_<serial>-if00
```

More rounds, or a time limit (run it under `tmux` or `nohup` if you will disconnect):

```bash
python3 extras/test_bench/stress_8h.py --rounds 5 --sniffer <sniffer port>
python3 extras/test_bench/stress_8h.py --hours 8 --sniffer <sniffer port>
```

Without `--sniffer`, it measures the generator against Wireshark alone. The generator's port is looked up in `/dev/serial/by-id/`; pass `--gen <port>` to choose it.

## Profiles

| Id | Rate | Packet |
|---|---|---|
| `P1_10Hz_16B_INC` | 10 pkt/s | 16 bytes, counting payload |
| `P2_100Hz_16B_INC` | 100 pkt/s | 16 bytes, counting |
| `P3_500Hz_16B_INC` | 500 pkt/s | 16 bytes, counting |
| `P4_1kHz_16B_INC` | 1,000 pkt/s | 16 bytes, counting |
| `P5_5kHz_16B_INC` | 5,000 pkt/s | 16 bytes, counting |
| `P6_1kHz_64B_FF` | 1,000 pkt/s | 64 bytes of `0xFF`, the most bit stuffing |
| `P7_1kHz_64B_00` | 1,000 pkt/s | 64 bytes of `0x00`, the most transitions |
| `P8_MAX_64B_INC` | as fast as the generator goes, about 9,870 pkt/s | 64 bytes, counting |

To run other profiles without editing the script, import `stress_8h` with `sys.dont_write_bytecode = True`, replace `TEST_PROFILES` and call `main()`.

## Reading the results

After every round the script updates `extras/test_bench/results/stress_<date_time>/` (git ignores the folder):

- `REPORT.md`: a summary by profile.
- `results.csv`: one row per run, for charts.
- `results.jsonl`: the same runs as JSON Lines, with every counter.
- `fail_pcaps/`: up to 20 `.pcapng` captures kept when the host or Wireshark saw an anomaly.

The capture rate in `REPORT.md` divides by the count the host program read, and at the top rate the host misses about 5 or 6 packets per round that Wireshark sees. To score the sniffer, add up `snif_gen_seen` against `ws_pkts` in `results.jsonl`.
