# Security policy

## Supported versions

| Version | Supported |
|---------|-----------|
| 1.2.x, latest release | Yes |
| Earlier versions | No: update to the latest 1.2.x |

## What counts as a security problem

The decoder parses whatever is on the wire, so a malformed or hostile USB stream is its input. Report privately:

- memory-safety bugs: a read or write past a buffer while decoding, a DMA buffer overrun, out-of-bounds packet parsing;
- a way for bus traffic to crash, hang or take control of the sniffer;
- an electrical risk in the documented wiring or pin setup.

## How to report

1. Use GitHub's [private vulnerability report](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/security/advisories/new). Do not open a public issue with the details before a fix is out.
2. Include the library version, the board and core version, a minimal sketch that reproduces it and, if you have one, a `.pcapng` or logic-analyzer capture of the traffic.

GitHub keeps the report between you and the maintainer. When a fix is released, the advisory can be published with credit to you.

## Responsible use

This library is for education, embedded debugging and authorized hardware auditing. Tap only USB buses that you own or have written permission to test. The README's "Legal use" section lists laws that apply to recording someone else's keyboard.
