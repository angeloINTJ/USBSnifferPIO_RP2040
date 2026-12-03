---
name: Bug report
about: Report a bug or a capture problem in USBSnifferPIO_RP2040
title: "[Bug] "
labels: bug
assignees: ''
---

**What happened**
What the sniffer did, and what you expected it to do.

**How to reproduce**
1.
2.
3.

**Hardware and configuration**
- Board: [e.g. Raspberry Pi Pico, Pico W]
- arduino-pico core version: [e.g. 6.4.0], or PlatformIO platform and core
- Library version: [e.g. 1.2.2]
- CPU clock and optimization: [e.g. 200 MHz, -Os]
- Capture mode: [single-core or dual-core]
- Device being sniffed and its speed: [e.g. keyboard, Low-Speed]
- Sketch: [e.g. `basic_sniffer`, or a minimal sketch of your own]
- Series resistors on D+ and D-: [e.g. 100 Ω]

**Decoder counters (`sniffer.stats()`)**
```text
packets_decoded:
crc_errors:
sync_errors:
stuffing_errors:
overflow_errors:
fifo_overruns:
```

**Anything else**
Serial output, a Wireshark comparison or a photo of the wiring, if you have one.
