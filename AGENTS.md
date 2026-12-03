# AGENTS.md: maintainer manual

How to change, measure and release this library without fooling yourself. For people and for coding agents alike. `CLAUDE.md` points here; the README is for users.

## 1. Where things are

| | |
|---|---|
| Library | `src/`: the PIO program (`usb_sniffer.pio`, and the header pioasm generates from it), DMA and interrupt setup (`USBSnifferPIO_RP2040.*`), the decoder (`USBPacketDecoder.*`), protocol types (`USBProtocol.h`) |
| Examples | `examples/`: seven sketches, all compiled by CI |
| Host test | `extras/host_test/`: the decoder on the PC, with AddressSanitizer and UBSan; synthesizes Full-Speed and Low-Speed traffic and compares single-core and dual-core output |
| Bench | `extras/test_bench/`: the Pico 2 W traffic generator, the sniffer firmware under test, Wireshark scripts and the stress runner ([README](extras/test_bench/README.md)) |
| Tools | `extras/tools/`: `check_repo.py` (repository gate) and its self-test, `compile_all.sh` (every sketch, no warnings), `verify_published.py` (what the registries serve) |
| Measurements | [`docs/VERIFICATION.md`](docs/VERIFICATION.md): every bench result, dated, newest first |
| Package metadata | `library.properties` (Arduino), `library.json` (PlatformIO), `keywords.txt` |

## 2. Checks before a push

`main` is protected: changes go through a pull request, and the CI jobs `gates`, `arduino (4.0.0)`, `arduino (latest)` and `platformio` must pass. CI runs on the pull request, so run the checks locally first:

```bash
python3 extras/tools/check_repo.py        # versions, CHANGELOG, package, README's PlatformIO block, docs, secrets
python3 extras/tools/test_check_repo.py   # each rule of the gate bites, and only once
make -C extras/host_test                  # decoder regression test, about 3 s
extras/tools/compile_all.sh               # 18 images, no compiler warning in this repository's files
```

`pre-commit install` (see `.pre-commit-config.yaml`) runs the gate on every commit, and the self-test and the host test when their files change.

What each gate holds, and why:

- **`check_repo.py`.** The version in `library.properties` and `library.json`, and a CHANGELOG section with its link for it: the two registries read different files, and a mismatch would publish two different versions. The PlatformIO package leaves out everything that is not the library. The README's `platformio.ini` names the same platform CI builds with. Every public method of `USBSnifferPIO` has a line in `keywords.txt`. No emoji used as an icon, no flat (gradient) badge, no token or key, and no e-mail address except GitHub noreply ones, the reserved example domains and `git@github.com`. The gate never prints what it found, only where: a public CI log must not publish it.
- **`compile_all.sh`.** Every example for the Pico and the Pico 2, the two build-flag variants the README documents, and both bench sketches. A warning in `src/`, `examples/` or `extras/` fails it: v1.2.1's hand-written PIO header warned in every sketch, and nobody saw it. Each image starts from an empty build folder, because an object that is not recompiled prints no warning.
- **pioasm check** (CI, latest core). `src/usb_sniffer.pio.h` must be byte for byte what pioasm writes from `src/usb_sniffer.pio`.

### The generated PIO header

Never edit `src/usb_sniffer.pio.h`. Change `src/usb_sniffer.pio`, then regenerate from `src/` with the pioasm that ships with arduino-pico:

```bash
cd src && ~/.arduino15/packages/rp2040/tools/pqt-pioasm/*/pioasm -o c-sdk usb_sniffer.pio usb_sniffer.pio.h
```

pioasm drops blank lines inside `c-sdk` blocks and ends the file with a blank line; leave both as they are. The pre-commit hooks skip the file for that reason.

### The decoder's hot loop

`USBPacketDecoder::feedSamples()` runs once per USB symbol and sits at the limit of Thumb-1 branch range. Measured on 2026-11-25 (arduino-pico 6.3.1, `rpipico`, GCC 14): about 904 bytes of SRAM code, with two copies of the loop because GCC unswitches on `_speed`. A conditional branch reaches ±254 bytes; code added to the loop pushed targets out of range, and GCC put `b<cc> skip; b.n far` trampolines on the common PACKET_BODY path: 25 to 27 cycles per symbol. A first version of the v1.2.1 fix grew the function to 1,052 bytes and 34 trampolines (v1.2.0: 21) and had to be reworked.

After any edit there:
1. Size: `arm-none-eabi-nm -C -S` on the sketch's `.elf`.
2. Trampolines: count them in `arm-none-eabi-objdump -d`, and follow the PACKET_BODY path for a 0 bit.
3. Keep rare logic out of the loop, in separate `noinline` helpers or in `finalizePacket()`.

Single-core Full-Speed at 200 MHz already captures only 75 to 80%, so two cycles per symbol show up on the bench.

## 3. Measuring without being fooled

- **Score against Wireshark, not the host program.** `stress_8h.py` prints a capture rate against the count the host program read, and at the top rate the host misses 5 to 6 packets per round. Compare the sniffer's `snif_gen_seen` with Wireshark's `ws_pkts` in `results.jsonl`.
- **Know what the bench does not exercise.** The generator tops out at about 9,900 packets of 64 bytes per second, half of what Full-Speed allows. The host polls the generator without pause, so the bus is never idle: the stress runs could not show the quiet-bus SOF loss. Low-Speed and buses with several devices were never measured.
- **`fifo_overruns` rises before packets are lost.** It is the early warning; a run with overruns and no loss is close to its limit.
- **A count above 100% is a bug, not a good run:** packets delivered twice under heavy overrun.
- **Change a copy, never the repository, for a temporary firmware.** Instruments such as a DUT that blocks Core 0 for a set time, or a generator that counts SOFs from `usb_hw->sof_rd`, are patched copies of the bench sketches. Afterwards, reflash both boards with the repository's firmware and run a one-round smoke test.
- **Prove the instrument first.** Before blaming the sniffer, check the script, the generator and the host test against a known answer.
- **Record what you measured** in `docs/VERIFICATION.md`, with the date, the version, the method and what it does not cover. The README quotes from there.

### The bench

- Generator: Raspberry Pi Pico 2 W running `extras/test_bench/pico2w_usb_generator`, at `/dev/serial/by-id/usb-Raspberry_Pi_Pico_2W_*-if00`.
- Sniffer under test: Raspberry Pi Pico running `extras/test_bench/sniffer_bench_dut`, at `/dev/serial/by-id/usb-Raspberry_Pi_Pico_*-if00`, tapping the generator's cable on GP2 and GP3 through 100 Ω.
- Use the `by-id` paths: the `ttyACM` numbers change between plugs.
- DUT serial commands: `P` ping, `R` reset counters, `S` state as JSON, `1` and `2` single-core and dual-core, `F` and `L` Full-Speed and Low-Speed. `R` blocks Core 0 for more than 1 ms, so runs with 1024-word buffers show about one FIFO overrun per profile, with no packet lost.
- Run: `python3 extras/test_bench/stress_8h.py --rounds 3 --sniffer <by-id path>`. Results go to `extras/test_bench/results/`, which git ignores.
- Custom profiles without editing the repository: import `stress_8h` with `sys.dont_write_bytecode = True`, replace `TEST_PROFILES`, then call `main()`.
- `stdbuf` breaks the sanitized host test (its `LD_PRELOAD` clashes with ASan); the test makes its own output unbuffered.

## 4. Local pitfalls

- **An old copy of the library shadows the repository.** A copy in `~/Arduino/libraries/USBSnifferPIO_RP2040` wins whenever a sketch compiles without `--library <repository>`, Arduino IDE included. Always pass `--library`; the scripts here do.
- **`arduino-lint` on `.`** reports a false LS003 ("prohibited character in folder name"). Give it the absolute path.
- **An old core in isolation.** Point `ARDUINO_DIRECTORIES_DATA`, `ARDUINO_DIRECTORIES_USER` and `ARDUINO_DIRECTORIES_DOWNLOADS` at scratch folders, symlink `~/.arduino15/staging/packages/*` into the downloads folder so cached archives are reused, install `rp2040:rp2040@<version>`, and delete the folders afterwards (one core takes about 770 MB).
- **Commit identity.** Commits use the maintainer's GitHub noreply address. Five early commits carry git's placeholder identity; `.mailmap` maps them, and history is not rewritten because published tags point at them.

## 5. Releasing

Neither registry is published to by hand. Both copy a pushed tag whose `library.properties` version is new:

- **Arduino Library Manager:** the indexer checks the repositories in Arduino's `library-registry`. v1.2.1, pushed at 11:33 (−03:00) on 2026-11-25, was in `arduino-cli lib search` at 13:00, about 1.5 hours later. Its zip leaves out dotfiles. The indexer's log for this library: <https://downloads.arduino.cc/libraries/logs/github.com/angeloINTJ/USBSnifferPIO_RP2040/>.
- **PlatformIO:** a crawler mirrors the libraries in Arduino's registry about every 24 hours, under the owner `angelointj` it took from the GitHub handle; v1.2.1 was not there 10 hours after its tag, and the registry's record of the package was updated 22 hours after it (PlatformIO staff say the crawler checks every 24 hours, community.platformio.org/t/48225). Its package is the tag minus `library.json`'s `export.exclude`. Two tags within one day give one version: 1.1.0 was skipped.

Steps:

1. On a branch: set the version in `library.properties` and `library.json`; move the `[Unreleased]` notes into `## [X.Y.Z] - YYYY-MM-DD` and add its link at the bottom of `CHANGELOG.md`; update the README's PlatformIO pin (`@^X.Y.Z`) if users should get this version.
2. Run the checks of section 2, then `python3 extras/tools/check_repo.py --tag vX.Y.Z`.
3. Open the pull request, wait for the four checks, merge.
4. On `main`, tag the merge commit and push the tag: `git tag -a vX.Y.Z -m "vX.Y.Z" && git push origin vX.Y.Z`. CI runs the gate again on the tag.
5. Create the GitHub release from the tag, with the CHANGELOG section as its notes. Nothing runs on it.
6. Check the effect, not the push: `python3 extras/tools/verify_published.py vX.Y.Z`. Exit 2 means a registry does not have the version yet; run it again later. Exit 0 means both serve exactly the tag's files.

Never:
- **Run `pio pkg publish`, or add a workflow that does.** A manual publish takes the package off the crawler for good (PlatformIO staff, community.platformio.org/t/48225). The workflow that did this on every GitHub release failed for v1.2.1 and was removed with its token.
- **Publish from another PlatformIO account.** That creates a second package under another owner. To take over `angelointj`, ask PlatformIO staff on the community forum (Registry category); a transfer took two days in 2023 (t/36399).
- **Move or reuse a tag.** Both registries keep the first copy of a version; a fix is a new version.

## 6. Documents

**Living** documents are kept in step with the code: when one disagrees with it, the document is wrong. A **Snapshot** is a dated record and is not edited, because an edited record stops being evidence.

| Document | State | About |
|---|---|---|
| `README.md` | Living | For users: install, API, measured performance, known issues |
| `CHANGELOG.md` | Living | `[Unreleased]` grows; a released version's section is a record and stays as published |
| `docs/VERIFICATION.md` | Living | Every measurement, dated, newest first |
| `AGENTS.md`, `CLAUDE.md` | Living | This manual, and the pointer to it |
| `CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md` | Living | For contributors |
| `extras/test_bench/README.md` | Living | How to run the bench |
| `extras/test_bench/OPTIMIZATION_LOG.md` | Snapshot (v1.1.0, in Portuguese) | The optimization steps that led to v1.1.0 |

Results and bench reports go to [discussion #2](https://github.com/angeloINTJ/USBSnifferPIO_RP2040/discussions/2), in English, with numbers and dates.
