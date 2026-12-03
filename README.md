# USBSnifferPIO_RP2040

> Passive USB 1.1 packet sniffer for the RP2040: a PIO program recovers the bit clock, two chained DMA channels fill a buffer ring, and the decoding runs on one core or on both.

[![License: MIT](https://img.shields.io/badge/License-MIT-1f6355?style=flat-square&labelColor=5f5b54)](LICENSE)
[![Platform: RP2040](https://img.shields.io/badge/Platform-RP2040-1f6355?style=flat-square&labelColor=5f5b54)](https://www.raspberrypi.com/products/raspberry-pi-pico/)
[![Framework: Arduino](https://img.shields.io/badge/Framework-Arduino-1f6355?style=flat-square&labelColor=5f5b54)](https://arduino-pico.readthedocs.io/)
[![CI](https://img.shields.io/github/actions/workflow/status/angeloINTJ/USBSnifferPIO_RP2040/build.yml?branch=main&label=CI&style=flat-square&labelColor=5f5b54)](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/actions/workflows/build.yml)
[![Release](https://img.shields.io/github/v/release/angeloINTJ/USBSnifferPIO_RP2040?label=Release&color=1f6355&style=flat-square&labelColor=5f5b54)](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/releases/latest)
[![Arduino Library Manager](https://img.shields.io/badge/Arduino-Library_Manager-1f6355?style=flat-square&labelColor=5f5b54)](https://docs.arduino.cc/libraries/usbsnifferpio_rp2040/)
[![PlatformIO](https://img.shields.io/badge/PlatformIO-angelointj%2FUSBSnifferPIO__RP2040-1f6355?style=flat-square&labelColor=5f5b54)](https://registry.platformio.org/libraries/angelointj/USBSnifferPIO_RP2040)

The sniffer taps D+ and D- of a USB cable through two GPIO inputs and decodes Low-Speed (1.5 Mbps) and Full-Speed (12 Mbps) packets. It never drives the bus: both pins are PIO inputs with their pull resistors off.

At the default 200 MHz clock, in dual-core mode, the bench lost no Full-Speed packet up to about 9,900 packets per second of 64 bytes, checked against Wireshark on 2026-11-25. Two limits are known and open: on a bus that carries only SOF packets, dual-core mode decodes about two thirds of them, and single-core mode captures 75 to 80% of Full-Speed traffic. Both are under [Known issues](#known-issues).

## Legal use

This project is for **education, authorized security research and hardware auditing** on equipment you own or have written permission to test. It helps people learn USB protocol internals and PIO-based signal capture.

You are responsible for using it within the law where you are. Recording or monitoring keyboard input from a device you do not own, or without the informed consent of its owner, is **illegal** in most places, under laws such as:

- **Brazil:** Lei 12.737/2012, Art. 154-A (invasão de dispositivo informático)
- **United States:** Computer Fraud and Abuse Act (18 U.S.C. § 1030) and Wiretap Act (18 U.S.C. § 2511)
- **European Union:** GDPR (Art. 5 and 6) and the national laws on computer misuse
- **United Kingdom:** Computer Misuse Act 1990

The author and contributors do not support the use of this tool for unauthorized surveillance or any other illegal purpose. By using, downloading or distributing it, you agree that:

1. You will use it only on devices you own or have written authorization to test.
2. You are liable for how you use it.
3. The MIT License covers copyright and redistribution only; it gives no permission to break any law.

If you are not sure your use is lawful, ask a lawyer before you start.

## Features

| Feature | Details |
|---------|---------|
| **Passive** | Two GPIO inputs behind 100 Ω series resistors; the sniffer never drives D+ or D- |
| **Low-Speed and Full-Speed** | 1.5 and 12 Mbps, USB 1.1 |
| **Clock recovery in PIO** | A 22-instruction program oversamples 8× and keeps one symbol per bit: 8× less data for DMA and the CPU than raw oversampling |
| **Gapless DMA** | Two chained DMA channels fill a ring of four buffers; when one finishes, the other is already running |
| **Decoder in SRAM** | NRZI, bit unstuffing, PID check and table-driven CRC5/CRC16, compiled `-O3` into RAM even when the sketch builds `-Os` |
| **Dual-core decoding** | Core 1 decodes even buffers and Core 0 odd ones; needed for Full-Speed at 200 MHz |
| **Callback API** | Each packet arrives as a `USBPacket` with PID, address, endpoint, frame number and payload |
| **Small footprint** | 1 state machine, 22 instruction slots, 2 DMA channels; about 35 KB of RAM, or 19 KB with 1024-word buffers (measured 2026-11-25) |

## How it works

```
┌──────────────┐     ┌──────────────────────┐     ┌────────────────────┐
│  PIO SM      │────►│ 2-channel DMA        │────►│ USBPacketDecoder   │
│  8× DPLL     │     │ 4 × 8 KB ring        │     │ (SRAM, -O3)        │
│  22 instr.   │     │ chained, DMA_IRQ_1   │     │                    │
│  D+ ─┐ (JMP) │     └──────────────────────┘     │ SYNC + NRZI        │
│  D- ─┘       │                                  │ Bit unstuffing     │
└──────────────┘                                  │ Table CRC5 / CRC16 │
                                                  └─────────┬──────────┘
                                                            │
                                                    callback(USBPacket)
```

1. **Clock recovery.** The PIO state machine runs at 8× the bit rate (12 MHz for Low-Speed, 96 MHz for Full-Speed). It watches D+ for edges, samples `[D+, D-]` four cycles after the last edge it saw, about the middle of the bit, and packs 16 recovered bits into each 32-bit word of its 8-deep RX FIFO.
2. **Buffering.** Two DMA channels are chained across a ring of four 8 KB buffers (`ch0` fills buffers 0 and 2, `ch1` fills 1 and 3). When one channel finishes, the other is already running, and `DMA_IRQ_1` re-arms the idle one. A 2048-word buffer holds 2.73 ms of Full-Speed traffic or 21.85 ms of Low-Speed traffic, which is how long the interrupt has to re-arm it.
3. **Decoding.** The decoder runs from RAM (`.time_critical`). It skips a word of idle bus in one comparison, then decodes NRZI, removes stuffed bits, packs bytes, looks up the PID and checks CRC5 or CRC16 from tables.

## Hardware setup

```
USB cable (device ↔ host)            Raspberry Pi Pico
┌────────────────────┐              ┌──────────────────┐
│  VBUS (red)        │   not wired  │                  │
│  D-   (white)      │───[100 Ω]───►│ GP3              │
│  D+   (green)      │───[100 Ω]───►│ GP2              │
│  GND  (black)      │─────────────►│ GND              │
└────────────────────┘              └──────────────────┘
```

- **Use the 100 Ω series resistors.** They keep the Pico's pins from loading the 90 Ω differential pair.
- **Do not connect VBUS to the Pico.** Power the Pico from its own USB port or another supply.
- **D+ and D- must be consecutive GPIOs,** D- right after D+: the PIO reads both in one instruction.

## Installation

### Arduino IDE (Library Manager)

Search for **USBSnifferPIO_RP2040** in the Library Manager (**Tools > Manage Libraries…**). The library needs the [arduino-pico core](https://github.com/earlephilhower/arduino-pico) by Earle Philhower, version 4.0 or later.

### PlatformIO

The library builds only on the arduino-pico core. PlatformIO's own `raspberrypi` platform ships the Arduino mbed core instead, where it fails to compile (`'gpio_function_t' was not declared`; checked 2026-12-03). Use Max Gerhardt's platform and select the core:

```ini
[env:pico]
platform = https://github.com/maxgerhardt/platform-raspberrypi.git
board = pico
framework = arduino
board_build.core = earlephilhower
lib_deps =
    angelointj/USBSnifferPIO_RP2040@^1.2.2
```

CI builds every example this way on each change.

### ZIP file

1. Download the [latest release](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/releases/latest) as a `.zip` file.
2. In the Arduino IDE, choose **Sketch > Include Library > Add .ZIP Library…**
3. Select the downloaded file.

## Quick start

```cpp
#include <USBSnifferPIO_RP2040.h>

USBSnifferPIO sniffer;

void onPacket(const USBPacket& pkt) {
    if (pkt.isHIDKeyboardReport()) {
        Serial.printf("Mods=0x%02X Key=0x%02X\n",
                      pkt.data[0], pkt.data[2]);
    }
}

void setup()  { Serial.begin(115200); }
void setup1() { sniffer.begin(2); sniffer.onPacket(onPacket); }
void loop()   { }
void loop1()  { sniffer.task(); }
```

This is single-core mode, enough for Low-Speed devices such as keyboards and mice. For Full-Speed, use dual-core mode:

```cpp
// Dual-core Full-Speed capture at the default 200 MHz clock
void setup()  { Serial.begin(115200); }
void loop()   { sniffer.taskCore0(); }   // Core 0 decodes odd DMA buffers

void setup1() {
    sniffer.begin(2, USBSpeed::FULL_SPEED, 1);
    sniffer.onPacket(onPacketCore1);
    sniffer.onPacketCore0(onPacketCore0); // optional callback of its own for Core 0
    sniffer.enableDualCore(true);
}
void loop1()  { sniffer.task(); }        // Core 1 decodes even DMA buffers
```

In dual-core mode, keep every pause between two `taskCore0()` calls under 3 ms with the default buffers, or 1.5 ms with `SNIFFER_DMA_BUF_WORDS=1024`. On the bench, single pauses that long, one every 200 ms, lost no packet, and longer ones did; frequent pauses were not measured (see [Measured performance](#measured-performance)). Keep blocking work, such as printing every packet, out of Core 0's loop.

## Examples

| Example | What it shows |
|---------|---------------|
| [`basic_sniffer`](examples/basic_sniffer/) | Minimal capture that prints every packet |
| [`dual_core_sniffer`](examples/dual_core_sniffer/) | Full-Speed capture with both cores at 200 MHz, with `sniffer.stats()` |
| [`keyboard_logger`](examples/keyboard_logger/) | HID keyboard reports with modifier decoding |
| [`packet_analyzer`](examples/packet_analyzer/) | Protocol analyzer with hex dump and serial commands |
| [`hid_filter`](examples/hid_filter/) | Device discovery, address and endpoint filters, JSON output |
| [`statistics_monitor`](examples/statistics_monitor/) | Bus health dashboard with error rates |
| [`diagnostic`](examples/diagnostic/) | Layer-by-layer hardware check: GPIO, PIO, DMA, decoder |

## API reference

### USBSnifferPIO

| Method | Description |
|--------|-------------|
| `bool begin(pin_dp, speed, pio_instance)` | Start capture. Returns `false` if a PIO state machine, instruction space or DMA channel is not free. |
| `void end()` | Stop capture and release every hardware resource. |
| `void task()` | Decode pending DMA buffers on Core 1: all of them in single-core mode, the even ones in dual-core mode. |
| `void taskCore0()` | Decode the odd DMA buffers on Core 0 in dual-core mode. |
| `void enableDualCore(bool enable)` | Turn dual-core decoding on or off (default: off). |
| `bool isDualCore()` | Whether dual-core mode is on. |
| `void onPacket(callback)` | Set the packet callback. Core 1 calls it, and Core 0 too unless `onPacketCore0()` set one. |
| `void onPacketCore0(callback)` | Set a callback of its own for Core 0 in dual-core mode. |
| `USBSnifferStats stats()` | Both cores' counters added together, plus the clock and buffer configuration. |
| `void resetStats()` | Reset both cores' counters. |
| `void setWarmupBuffers(uint8_t n)` | How many DMA buffers `begin()` discards before decoding (default: `2`). |
| `USBPacketDecoder& decoder()` | Core 1's decoder. |
| `USBPacketDecoder& decoderCore0()` | Core 0's decoder. |
| `bool isRunning()` | Whether capture is running. |

### Compile-time settings

Define any of these **before** `#include <USBSnifferPIO_RP2040.h>`, or pass them as `-D` build flags:

| Macro | Default | Description |
|-------|---------|-------------|
| `SNIFFER_DMA_BUF_WORDS` | `2048` | Words per DMA buffer: `2048` is 8 KB and 2.73 ms of Full-Speed traffic; `1024` halves the DMA RAM, and lost no packet at 200 MHz in dual-core mode on 2026-11-25 |
| `SNIFFER_DMA_BUF_COUNT` | `4` | DMA ring slots: `4` for dual-core; `2` saves RAM in single-core mode |
| `SNIFFER_DUALCORE_TAIL_WORDS` | `48` | Words each core reads from the end of the previous buffer and the start of the next, to finish packets that cross a buffer boundary in dual-core mode (at least `44`, checked at compile time) |
| `SNIFFER_DMA_IRQ_INDEX` | `1` | DMA interrupt line: `1` for `DMA_IRQ_1`, `0` for `DMA_IRQ_0`; change it if another library claims `DMA_IRQ_1` for itself |
| `USB_MAX_PACKET_BYTES` | `72` | Maximum unstuffed bytes per packet: PID, 64 data bytes, CRC16 and a margin |
| `USB_MAX_PACKET_BITS` | `680` | Maximum raw bits per packet (64 bytes of `0xFF` with worst-case bit stuffing take 625) |
| `USB_MIN_SYNC_BITS` | `4` | SYNC alternations (`4` to `7`) needed to accept a packet |

### USBPacket

| Field | Type | Description |
|-------|------|-------------|
| `timestamp_us` | `uint32_t` | `micros()` when the decoder finished the packet. This is decode time, not bus time: see [Known issues](#known-issues). |
| `type` | `USBPacketType` | `TOKEN`, `DATA`, `HANDSHAKE`, `SPECIAL` or `UNKNOWN` |
| `pid` | `uint8_t` | Packet identifier (lower 4 bits) |
| `addr` | `uint8_t` | Device address (tokens only) |
| `endp` | `uint8_t` | Endpoint number (tokens only) |
| `frame_number` | `uint16_t` | Frame number (SOF only) |
| `data[64]` | `uint8_t[]` | Payload bytes (data packets only) |
| `data_length` | `uint8_t` | Payload size, without the CRC |
| `crc_valid` | `bool` | Whether the CRC matched |
| `isHIDKeyboardReport()` | `bool` | Heuristic: DATA0 or DATA1 with 8 bytes |

### Decoder counters

Read them with `sniffer.stats()` (both cores) or `sniffer.decoder()`:

| Counter | Counts |
|---------|--------|
| `packets_decoded` | Packets decoded |
| `crc_errors` | CRC5 or CRC16 mismatches |
| `sync_errors` | Malformed SYNC patterns |
| `stuffing_errors` | Bit-stuffing violations |
| `overflow_errors` | Packets longer than the maximum |
| `fifo_overruns` | PIO RX FIFO stalls, and DMA buffers refilled before a core released them |

`fifo_overruns` rises before packets are lost: blocking Core 0 for 1 ms every 200 ms gave 36 overruns and no lost packet (2026-11-25). A count that keeps growing means the decoding is falling behind; watch it when you add other libraries.

## Measured performance

Bench: a Raspberry Pi Pico 2 W sends numbered Full-Speed bulk packets, Wireshark (`usbmon`) on the host is the reference, and the sniffer is a Raspberry Pi Pico (RP2040) built with the core's default `-Os`. Each figure is packets the sniffer decoded over packets Wireshark saw. The runs below used v1.2.1; v1.2.2 builds the same firmware byte for byte (arduino-pico 6.3.1, 2026-12-03). The full record, older versions included, is in [docs/VERIFICATION.md](docs/VERIFICATION.md).

**Dual-core at 200 MHz** (2026-11-25, 8 profiles from 10 to about 9,900 packets per second, 5 rounds):

| Buffers | Packets lost | Errors | Overruns |
|---------|-------------:|-------:|---------:|
| 2048 words (default) | 0 of 183,913 | 0 | 0 |
| 1024 words | 0 of 182,730 | 0 | 4, while the bench firmware reset its counters between profiles |

**Clock** (2026-11-25, dual-core, 2048 words, 3 rounds; the top rate is 64-byte packets at about 9,870 per second with a counting payload and 9,740 with `0xFF`, the worst case for bit stuffing):

| System clock | 10 to 5,000 pkt/s | Top rate, counting payload | Top rate, `0xFF` payload |
|-------------:|------------------:|---------------------------:|-------------------------:|
| 200 MHz | 100% | 100% | 100% |
| 176 MHz | 100% | 100%, with 467 overruns | 95.9% |
| 150 MHz | 100% | 85.9% | 81.6% |
| 133 MHz | 94.6 to 100.6% | 76.0% | 72.3% |
| 120 MHz | 88.9 to 93.7% | 68.6% | 65.1% |
| 100 MHz | 70.3 to 77.5% | 57.0% | 54.1% |

Below 200 MHz the margin runs out, so keep the default clock. Figures above 100% are packets delivered twice (see [Known issues](#known-issues)).

**Core 0 blocked** (2026-11-25, dual-core, 200 MHz, Core 0 busy-waiting once every 200 ms at the top rate, 3 rounds, about 181,100 packets per setting):

| Buffers | No packet lost up to | First loss |
|---------|---------------------:|-----------:|
| 2048 words | 3 ms | 21 packets at 4 ms |
| 1024 words | 1.5 ms | 81 packets at 2 ms |

**Single-core at 200 MHz** (2026-11-25, 3 rounds): 75.0 to 79.7% from 10 to 5,000 packets per second, and 59.2% at the top rate. Use dual-core mode for Full-Speed.

**What these numbers do not cover:** Low-Speed traffic, buses with more than one device or a hub, and rates above the generator's top rate. The generator reaches about half of what Full-Speed allows (19 bulk packets of 64 bytes per 1 ms frame).

## Coexistence with other PIO and DMA users

- **Resources:** `begin()` claims with `pio_claim_unused_sm(..., false)`, `pio_can_add_program()` and `dma_claim_unused_channel(..., false)`. If something is missing, or another `USBSnifferPIO` is already running, it releases what it took and returns `false`.
- **Shared DMA interrupt:** it installs its handler with `irq_add_shared_handler()` and acknowledges only its own two channels. If another library claims `DMA_IRQ_1` for itself, define `SNIFFER_DMA_IRQ_INDEX 0` before the include.
- **Interrupt latency:** the interrupt has a buffer's time to re-arm the idle channel, 2.73 ms at Full-Speed and 21.8 ms at Low-Speed with the default buffers.

| Other module | Setup | Notes |
|---|---|---|
| **Pico W Wi-Fi (CYW43)** | If `begin()` returns `false`, pass the other PIO block | The Wi-Fi driver loads a 4- to 6-instruction SPI program (pico-sdk in arduino-pico 6.3.1, read 2026-12-03), so the 22-instruction sniffer fits beside it. Wi-Fi running together with the sniffer was not tested. |
| **NeoPixel / WS2812** | NeoPixel on `pio0`, sniffer on `pio1` (default) | The WS2812 program is 4 instructions, so both fit in one block too. |
| **`DHT22PIO_RP2040`** | DHT22 on `pio0`, sniffer on `pio1` (default) | 17 + 22 = 39 instructions, more than a block's 32. |
| **Blocking work on Core 0** (Wi-Fi HTTP, SD card, I2C display, heavy `Serial`) | Single-core mode | In dual-core mode, keep each pause between `taskCore0()` calls under 3 ms (2048-word buffers) or 1.5 ms (1024). If Core 0 cannot, stay in single-core mode, at Low-Speed or with Full-Speed losses. |
| **Tight RAM** (Pico W with Wi-Fi and TLS) | `SNIFFER_DMA_BUF_WORDS 1024` | 16 KB of DMA buffers instead of 32 KB; no packet lost at 200 MHz in dual-core mode on 2026-11-25, with half the time for Core 0. |

## Resource usage

| Resource | Usage |
|----------|-------|
| PIO state machines | 1, claimed automatically |
| PIO instruction memory | 22 of a block's 32 slots |
| DMA channels | 2, chained, with a shared `DMA_IRQ_1` handler |
| RAM | 35,748 bytes with the default buffers: the 32 KB DMA ring plus the decoder's code and tables in RAM. About 19 KB with `SNIFFER_DMA_BUF_WORDS=1024`. Measured as a minimal dual-core sketch minus an empty one, arduino-pico 6.3.1, 2026-11-25. |
| Flash | 5,912 bytes of image, the decoder copied to RAM at boot included (same method) |
| CPU | Not measured |

## Requirements

- **Board:** Raspberry Pi Pico (RP2040), the board the bench runs on. The Pico W has the same chip, but the library has not been run on one. For the Pico 2 (RP2350) the library and every example compile (arduino-pico 4.0.0 and 6.3.1, 2026-12-03), but it has not been run on one.
- **Core:** [arduino-pico](https://github.com/earlephilhower/arduino-pico) 4.0 or later. CI compiles every sketch on 4.0.0 and on the latest release; 3.9.5 (pico-sdk 1.5.1) does not compile the library.
- **PIO:** one free state machine and 22 free instruction slots on `pio0` or `pio1`.
- **DMA:** two free channels, and a share of `DMA_IRQ_1` (or `DMA_IRQ_0`, see `SNIFFER_DMA_IRQ_INDEX`).

## Known issues

- **SOF packets lost on a quiet bus.** With only SOF packets on the bus (one per millisecond), dual-core mode decoded 657 to 658 of the 1,000 SOFs per second on 2026-11-25, and no counter showed the loss; v1.2.0 decoded 634. The loss is close to one SOF per DMA buffer (366 buffers per second at Full-Speed with 2048 words), which points at buffer handling. Traffic with idle stretches between packets, such as a keyboard polled once per frame, may lose packets the same way; that was not measured. The stress bench never showed it because its host keeps the bus busy. Under investigation in [discussion #2](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/discussions/2).
- **Packets delivered twice under heavy overrun.** When the DMA ring overruns thousands of times in a run (at 133 MHz and below on 2026-11-25), the same packet can reach the callback twice: counts reached 100.6% of what Wireshark saw.
- **Single-core mode at Full-Speed** captured 75 to 80% of packets at 200 MHz (2026-11-25). Use dual-core mode.
- **Timestamps are decode times.** `timestamp_us` is read when the decoder finishes the packet. In single-core mode a buffer is decoded once it is full; in dual-core mode, once the next one is full too, because each core finishes its last packet in the next buffer. So the timestamp trails the bus by up to one buffer's fill time in single-core mode and two in dual-core mode (2.73 and 5.46 ms at Full-Speed with 2048-word buffers), and by more when a core runs behind. These delays follow from the code; they were not measured.
- **Error counters in dual-core mode** are exact for valid traffic. With a corrupted stream, an error in a packet that crosses a buffer boundary can be counted by both cores, and after a stretch with no SE0 and no run of 10 J symbols, where a core can resynchronize at a buffer boundary, packets and errors up to the next such point can be missed.

## Limitations

- USB 1.1 only. High-Speed (480 Mbps) is beyond what the PIO can sample.
- Do not block inside `onPacket()`. Copy packets into a ring buffer and print from the other core, as the examples do.
- The decoder is not interrupt-safe: call `task()` from one core only.
- Payloads are up to 64 bytes, the Full-Speed limit for bulk and interrupt endpoints.

## FAQ

**Can I use it with NeoPixels (WS2812)?**
Yes. NeoPixel libraries usually take `pio0`; the sniffer defaults to `pio1` and claims a free state machine. If a block lacks 22 free instruction slots, `begin()` returns `false`: pass the other one as `pio_instance`.

**Does it work on the Pico W?**
It has the same RP2040, so it should capture the same way, but the library has not been run on a Pico W, with or without Wi-Fi. See the coexistence table for the Wi-Fi driver's PIO use.

**Why not use the RP2040's own USB controller?**
It can only be a host or a device on a bus. It cannot watch a bus it is not part of, which is what tapping D+ and D- with the PIO does.

**What about the Pico 2 (RP2350)?**
The library and every example compile for it, but it has not been run on one.

## Project structure

```
USBSnifferPIO_RP2040/
├── src/                      The library
│   ├── USBSnifferPIO_RP2040.h/.cpp   PIO and DMA setup, interrupt, task loops
│   ├── USBPacketDecoder.h/.cpp       Decoder in SRAM, counters
│   ├── USBProtocol.h                 PIDs, CRC, USBPacket
│   ├── usb_sniffer.pio               PIO program and state machine setup
│   └── usb_sniffer.pio.h             Generated from usb_sniffer.pio by pioasm
├── examples/                 Seven sketches (table above)
├── docs/VERIFICATION.md      Everything measured on the bench, dated
├── extras/host_test/         Decoder test on the PC, run by CI
├── extras/test_bench/        Pico 2 W generator, Wireshark scripts, stress runs
├── extras/tools/             Repository gate, compile-all script, release check
├── AGENTS.md                 Maintainer manual: gates, bench, releasing
├── CHANGELOG.md
└── CONTRIBUTING.md
```

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening a pull request: it lists the checks to run first. Questions and bench results go to [Discussions](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/discussions); security reports, to the [private advisory form](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/security/advisories/new).

## License

MIT License. See [LICENSE](LICENSE).

## Acknowledgments

- Raspberry Pi, for the RP2040 and its PIO.
- Earle Philhower and the arduino-pico contributors, for the Arduino core.
- Max Gerhardt, for the PlatformIO platform that carries that core.
- The people who compared captures with Wireshark and reported back.

## See also

- [DHT22PIO_RP2040](https://github.com/angeloINTJ/DHT22PIO_RP2040): a PIO-based DHT22 library by the same author.
