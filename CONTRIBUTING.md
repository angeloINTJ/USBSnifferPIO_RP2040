# Contributing to USBSnifferPIO_RP2040

Thank you for helping. This page says how to report a problem, how to propose a change, and which checks a change must pass. The maintainer manual, [AGENTS.md](AGENTS.md), has the details behind each check, the bench and the release process.

## Reporting a bug

Use the [bug report](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/issues/new?template=bug_report.md) template. Include the board, the arduino-pico core version (or your PlatformIO platform), the library version, the capture mode and the decoder counters from `sniffer.stats()`. A minimal sketch that shows the problem saves the most time.

Questions and bench results go to [Discussions](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/discussions). Security problems go to the [private advisory form](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/security/advisories/new), not to an issue (see [SECURITY.md](SECURITY.md)).

## Setting up

- [arduino-cli](https://arduino.github.io/arduino-cli/) with the arduino-pico core:
  ```bash
  arduino-cli config add board_manager.additional_urls https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
  arduino-cli core update-index
  arduino-cli core install rp2040:rp2040
  ```
- g++ with AddressSanitizer and UBSan for the host test (stock on Ubuntu), and Python 3.10 or later.
- Optional: [pre-commit](https://pre-commit.com/) (`pip install pre-commit && pre-commit install`), [arduino-lint](https://arduino.github.io/arduino-lint/), and PlatformIO.

## Checks before a pull request

CI runs these on every pull request, and each must pass before a merge. Run them first:

```bash
python3 extras/tools/check_repo.py        # versions, CHANGELOG, package contents, docs, secrets
python3 extras/tools/test_check_repo.py   # the gate's self-test
make -C extras/host_test                  # the decoder on the PC, with sanitizers
extras/tools/compile_all.sh               # every sketch; any warning in this repository fails it
```

CI also runs Arduino Lint with the Library Manager's rules, compiles on arduino-pico 4.0.0 as well as the latest core, and builds every example with PlatformIO.

## Tests first

Before you write a fix, a feature or a refactor, write down how you will prove it, then show the result in the pull request:

- **A fix:** a reproduction that fails before the change and passes after it. A decoder bug usually fits in `extras/host_test/decoder_test.cpp`.
- **A refactor, or any change that should not touch the firmware:** `compile_all.sh` prints a SHA-256 for each image. The hashes before and after must be equal.
- **New behaviour:** a test case that exercises it, where the host can.
- **Capture or decoding on hardware:** a bench run against Wireshark with the numbers and the date (`extras/test_bench/`), or a plain note that it was not run on hardware.

A new check counts only if it bites: break the thing it guards and show that it fails.

## Code conventions

- C++ for the Arduino core; 4 spaces, no tabs; braces on the same line.
- `camelCase` methods, `_camelCase` private members, `UPPER_CASE` constants; C++ casts (`static_cast<>`).
- Doxygen comments (`@brief`, `@param`, `@return`) on the public API.
- Comments say **why**, and carry the measurement and its date when a number settled the choice.
- Code, comments and documents are in English.
- `src/usb_sniffer.pio.h` is generated: edit `src/usb_sniffer.pio` and regenerate it (AGENTS.md, "The generated PIO header").
- `USBPacketDecoder::feedSamples()` is the hot loop. Read AGENTS.md, "The decoder's hot loop", before you add anything to it.

## Commits and pull requests

Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/), in English: `fix:`, `feat:`, `perf:`, `docs:`, `test:`, `ci:`, `chore:`, `refactor:`, and `release:` for a version bump. The subject says what changed; the body says why, with the measurement or the reproduction.

In the pull request:
- add an entry under `[Unreleased]` in `CHANGELOG.md`;
- update the README, `keywords.txt` and `docs/VERIFICATION.md` where the API or a measured number changed;
- fill in the template's test results.

## Ideas that would help

- Hub-aware decoding of the PRE preamble.
- Export to Wireshark's pcap format.
- Measurements on the Pico 2 (RP2350): the library compiles for it but has not run on one.
- Bench runs with Low-Speed devices, several devices on a hub, or traffic near the Full-Speed maximum.

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
