# Verification

What has been measured on the bench or checked by hand, newest first. Each entry says which version ran, how it was measured and what it does not cover. The README quotes the current numbers from here.

This document is **Living**: a new measurement gets a new entry at the top, and an entry that a later measurement contradicts keeps its numbers and gets a note pointing to the newer one.

## How the bench measures

- **Generator:** a Raspberry Pi Pico 2 W running `extras/test_bench/pico2w_usb_generator`, sending numbered Full-Speed bulk packets (`0xA5 0x5A` and a sequence number) at a set rate.
- **Reference:** Wireshark (`usbmon`) on the Linux host, which sees every packet the host receives.
- **Device under test:** a Raspberry Pi Pico (RP2040) running `extras/test_bench/sniffer_bench_dut`, tapping D+ and D- on GP2 and GP3 through 100 Ω.
- **Score:** packets the sniffer decoded over packets Wireshark saw. Runs before 2026-11-25 divided by the count the host program read instead, which misses 5 to 6 packets per round at the top rate, so their top-rate figures read slightly high.
- **Profiles:** P1 to P5 send 16-byte packets at 10, 100, 500, 1,000 and 5,000 per second; P6 and P7 send 64 bytes of `0xFF` (most bit stuffing) and of `0x00` (most transitions) at 1,000 per second; P8 sends 64-byte packets as fast as the generator can (about 9,870 per second). P9 does the same with `0xFF` (about 9,740 per second); it is a custom profile, run on 2026-11-25 and not in `stress_8h.py`'s default list (AGENTS.md says how to add one without editing the script).
- **Limits of the bench:** one device, Full-Speed only, and a host that polls the generator without pause, so the bus is never idle (about 71,000 packets per second counting tokens and NAKs). The generator's top rate is about half of what Full-Speed allows (19 bulk packets of 64 bytes per 1 ms frame).

## 2026-12-03: v1.2.2 candidate

**Same firmware as v1.2.1.** `extras/tools/compile_all.sh` built 18 images (every example for the Pico and the Pico 2, two build variants, both bench sketches) from v1.2.1 and from the v1.2.2 branch, arduino-pico 6.3.1. 16 are byte-identical. The two that differ are the `diagnostic` example, whose PASS/FAIL lines lost their check-mark symbols and whose two unused functions were removed. The v1.2.1 measurements below therefore hold for v1.2.2.

**Compiler warnings.** With `--warnings all`, the v1.2.2 branch builds the 18 images with no warning in this repository's files on arduino-pico 6.3.1, and 17 of them on 4.0.0, which has no Pico 2 W board for the generator. The Pico 2 (RP2350) examples compile on both cores. v1.2.1 warned in 17 of the 18 on 6.3.1: its hand-written `usb_sniffer.pio.h` left `pio_program::pio_version` (and, on RP2350, `used_gpio_ranges`) without an initializer, and `diagnostic` had three warnings of its own.

**Publication of v1.2.1.**
- Arduino Library Manager: the index lists 1.0.0, 1.1.0, 1.2.0 and 1.2.1. The 1.2.1 zip matches the index's SHA-256 and holds the files of `git archive v1.2.1` without the dotfiles, byte for byte. docs.arduino.cc lists the same four versions. arduinolibraries.info, a third-party mirror, still showed only 1.0.0: its footer said it was last rebuilt on 2026-11-19, before v1.1.0 (reported as njh/arduino-libraries#50).
- PlatformIO: the registry has 1.0.0, 1.2.0 and 1.2.1 under `angelointj`, the owner its crawler inferred from the GitHub handle; 1.2.1 appeared within a day of the tag. The 1.2.1 package, installed with `pio pkg install`, holds the files of `git archive v1.2.1` minus `library.json`'s `export.exclude`, byte for byte.

**PlatformIO builds.** `dual_core_sniffer` with the published 1.2.1 package:
- `platform = raspberrypi` (PlatformIO's own platform, whose only Arduino core is mbed): fails, `'gpio_function_t' was not declared` in `usb_sniffer.pio.h`, and the example's `Serial.printf` does not exist on that core.
- `platform = https://github.com/maxgerhardt/platform-raspberrypi.git` with `board_build.core = earlephilhower`: builds.
- The v1.2.2 branch, from a fresh PlatformIO install with the README's settings (the platform's 1.20.0 at `caa384a`, arduino-pico 6.4.0): all seven examples build with `pio ci`, about 3.5 minutes and 2 GB of downloads with the install.

## 2026-11-25: v1.2.1, dual-core boundary fix

**A/B against v1.2.0** (200 MHz, `-Os`, dual-core, P1 to P8, 5 rounds per buffer size, against Wireshark):

| Version / Mode / Clock | 10 pkt/s (16B) | 100–1,000 pkt/s (16B) | 5,000 pkt/s (16B) | 1,000 pkt/s (64B `0xFF`) | 1,000 pkt/s (64B `0x00`) | MAX (~9,860–10k/s, 64B) | CRC / FIFO (`P8_MAX`) |
|------------------------|---------------:|----------------------:|------------------:|-------------------------:|-------------------------:|------------------------:|----------------------:|
| `v1.2.0` **Dual-Core** (`200 MHz -Os`, 2026-11-25, 5 rounds) | **100.0%** | 99.96–99.98% | 99.98% | 99.98% | 99.96% | 99.978% *(152,069/152,102)* | 0 / 0 |
| `v1.2.1` **Dual-Core** (`200 MHz -Os`, 2026-11-25, 5 rounds) | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** *(153,413/153,413)* | **0 / 0** |
| `v1.2.0` **Dual-Core Low-RAM** (`200 MHz`, `1024w`, 2026-11-25, 3 rounds) | **100.0%** | 99.87–100.0% | 99.90% | 99.93% | **100.0%** | 99.952% *(91,329/91,373)* | 0 / 2 |
| `v1.2.1` **Dual-Core Low-RAM** (`200 MHz`, `1024w`, 2026-11-25, 5 rounds) | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** | **100.0%** *(152,230/152,230)* | 0 / 4 |
| `v1.2.1` Single-Core (`200 MHz -Os`, 2026-11-25, 3 rounds) | 79.7% | 78.8–79.6% | 75.0% | 76.6% | 77.3% | 59.2% | 3 / 4107 |

- v1.2.0 lost 41 of 182,602 packets with 2048-word buffers and 54 of 109,673 with 1024-word buffers, all at buffer boundaries. v1.2.1 lost none of 183,913 and 182,730.
- Those v1.2.1 rounds ran the code from before three fixes that do not change how valid traffic is decoded. A confirmation run with the released sources (3 rounds with 2048 words, 2 with 1024) lost none of 109,640 and 73,005 packets.
- With 1024 words, the few FIFO overruns happen while the bench firmware resets its counters between profiles, in both versions; no packet was lost to them.

**Clock sweep** (v1.2.1, dual-core, 2048 words, P1 to P9, 3 rounds per clock, against Wireshark):

| Clock | Packets | Lost | P1–P7 | P8 | P9 | Overruns (P8 / P9) |
|------:|--------:|-----:|------:|---:|---:|-------------------:|
| 200 MHz | 199,471 | 0 | 100.0% | 100.0% | 100.0% | 0 / 0 |
| 176 MHz | 199,396 | 3,663 | 100.0% | 100.0% | 95.9% | 467 / 4,363 |
| 150 MHz | 199,436 | 29,455 | 100.0% | 85.9% | 81.6% | 4,340 / 4,330 |
| 133 MHz | 199,448 | 46,980 | 94.6–100.6% | 76.0% | 72.3% | 4,301 / 4,672 |
| 128 MHz | 199,413 | 52,482 | 92.2–99.3% | 73.2% | 69.5% | 4,737 / 4,968 |
| 125 MHz | 199,437 | 55,913 | 92.0–97.3% | 71.5% | 67.9% | 4,898 / 4,881 |
| 120 MHz | 199,430 | 61,637 | 88.9–93.7% | 68.6% | 65.1% | 4,875 / 4,856 |
| 100 MHz | 199,472 | 85,006 | 70.3–77.5% | 57.0% | 54.1% | 4,741 / 4,722 |

The margin at 200 MHz is under 12%: 176 MHz already loses packets in P9. At 133 MHz, P1 and P2 counted 100.3% and 100.6%; the DUT counts every generator packet it decodes, duplicates included, so a count near 100% under heavy overrun does not rule out losses. From 128 MHz down, packets were lost even at 10 per second (P1: 98.3% at 128 MHz, 70.3% at 100 MHz). Figures above 100% are packets delivered twice while the ring overruns (README, "Known issues"). This sweep replaces the 2026-11-24 v1.2.0 rows below for 120 to 176 MHz, which were scored against the host count and had no P9.

**Core 0 blocked** (v1.2.1, dual-core, 200 MHz, a DUT build that busy-waits on Core 0 once every 200 ms, P8 and P9, 3 rounds, about 181,100 packets per setting):

| Block | 2048 words: lost | Overruns (P8 + P9) | 1024 words: lost | Overruns (P8 + P9) |
|------:|-----------------:|---------:|-----------------:|---------:|
| 0 | 0 | 0 | 0 | 6 |
| 0.5 ms | | | 0 | 82 |
| 1 ms | 0 | 36 | 0 | 300 |
| 1.5 ms | | | 0 | 498 |
| 2 ms | 0 | 171 | 81 | 717 |
| 2.5 ms | | | 203 | 925 |
| 3 ms | 0 | 350 | 869 | 329 |
| 3.5 ms | | | 1,203 | 328 |
| 4 ms | 21 | 501 | 1,219 | 533 |
| 4.5 ms | 66 | 583 | | |
| 5 ms | 115 | 671 | | |
| 5.5 ms | 152 | 736 | | |
| 6 ms | 1,193 | 425 | | |
| 7 ms | 2,398 | 258 | | |
| 8 ms | 2,482 | 373 | | |

The README's "< 5.4 ms" and the `dual_core_sniffer` example's "~5 ms" came from buffer timing and were never measured; v1.2.2 replaced them with these limits. Overruns appear before any packet is lost, so `fifo_overruns` works as an early warning. The 200 ms period keeps each block apart from the next, so the table measures the length of a block, not its duty cycle.

**Quiet bus** (generator's serial port closed, so the bus carries only SOFs, one per millisecond; 2048 words):
- v1.2.1 dual-core decoded 657 to 658 SOFs per second, with the CRC, SYNC, stuffing and overrun counters at 0. v1.2.0 decoded 634.
- The generator's own USB controller counted 1,000 SOFs per second in the same windows, with consecutive frame numbers, so the SOFs were on the bus.
- A host-side test that feeds a clean SOF-only stream to the decoder (single-core and dual-core, 2048 and 1024 words) decodes all of them, so the loss depends on something the host test does not model.
- At Full-Speed a 2048-word buffer fills 366.2 times per second; v1.2.0 lost 366 SOFs per second and v1.2.1 342. Open: [discussion #2](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/discussions/2).

**Resources** (minimal dual-core sketch minus an empty one, 2048-word buffers, arduino-pico 6.3.1): RAM 38,732 bytes in v1.2.0 and 35,748 in v1.2.1; flash image 8,896 and 5,912 bytes. About 19 KB of RAM with 1024-word buffers.

**Cores:** v1.2.1 compiles on arduino-pico 4.0.0 (pico-sdk 2.0.0) and 6.3.1. On 3.9.5 (pico-sdk 1.5.1) it does not: `gpio_function_t` does not exist there.

## 2026-11-24 and earlier: v1.0.0 to v1.2.0

These rows are scored against the count the host program read, not against Wireshark, and some have no date beyond their version. Kept as they were published in the README.

| Version / Mode / Clock | 10 pkt/s (16B) | 100–1,000 pkt/s (16B) | 5,000 pkt/s (16B) | 1,000 pkt/s (64B `0xFF`) | 1,000 pkt/s (64B `0x00`) | MAX (~9,860–10k/s, 64B) | CRC / FIFO (`P8_MAX`) |
|------------------------|---------------:|----------------------:|------------------:|-------------------------:|-------------------------:|------------------------:|----------------------:|
| `v1.0.0` Single-Core (`200 MHz -Os`) | 1.0% | 1.6–1.9% | 1.9% | 0.0% *(overflow)* | 1.3% | 1.6% | 26 / — |
| `v1.1.0` Single-Core (`200 MHz` official) | **100.0%** | 79.5–80.8% | 76.9% | 79.4% | 78.0% | 64.0% | 3 / 1369 |
| `v1.1.0` Single-Core (`250 MHz -O3`) | **100.0%** | **100.0%** | 97.1% | 91.8% | 98.5% | 80.0% | 3 / 1183 |
| `v1.1.0` Single-Core (`276 MHz -O3`, 8h) | **100.00%** | **100.00%** | **100.00%** | **100.00%** | **100.00%** | 88.43% | 3 / 1181 |
| `v1.2.0` **Dual-Core** (`120 MHz -Os`, zero OC) | 98.0% | 94.6–96.0% | 89.5% | 91.6% | 93.3% | 69.6% | 13 / 1627 |
| `v1.2.0` **Dual-Core** (`133 MHz -Os`, zero OC) | **100.0%** | 99.9–100.0% | **100.0%** | **100.0%** | 99.9% | 77.1% | 8 / 1424 |
| `v1.2.0` **Dual-Core** (`150 MHz -Os`, zero OC) | **100.0%** | 99.9–100.0% | 99.7% | **100.0%** | **100.0%** | 87.2% | 9 / 1454 |
| `v1.2.0` **Dual-Core** (`176 MHz -Os`, zero OC) | **100.0%** | **100.0%** | **100.0%** | 99.9% | **100.0%** | **100.0%** | **0 / 90** |

**8-hour stress test** (v1.1.0, single-core, 276 MHz `-O3`): 8.01 hours, 420 rounds, 3,360 tests, 15,320,290 packets generated, none lost by the host or Wireshark. From 10 to 5,000 packets per second, including 64 bytes of `0xFF` and of `0x00`: 2,562,000 of 2,562,000 packets captured, with no CRC, stuffing, overflow or FIFO error. At the top rate (about 9,862 per second): 11,282,309 of 12,758,290 (88.43%).

**Clock notes published with v1.2.0 and v1.1.0:**
- 240 to 250 MHz, single-core: 250 MHz reached 100% up to 1,000 packets per second.
- 276 MHz, single-core: the 8-hour run above, on one board. Overclocking depends on the chip and its temperature.
- 300 MHz: USB enumeration failed on the bench's RP2040.

The optimization steps that led to v1.1.0 are recorded in [extras/test_bench/OPTIMIZATION_LOG.md](../extras/test_bench/OPTIMIZATION_LOG.md) (Snapshot, in Portuguese).
