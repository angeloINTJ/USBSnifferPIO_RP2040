#!/usr/bin/env python3
"""Self-test of check_repo.py: every rule bites, and only once.

A gate that reports nothing on a clean tree proves nothing by itself. This
test builds a small, valid copy of the repository's layout in a temporary
folder, checks that the gate finds nothing there, and then breaks one thing
at a time. Each broken copy must give exactly one finding, from the rule that
owns the thing that was broken. A control case next to most mutations shows
that the rule does not fire on something it should accept.

The fixture is synthetic on purpose: it pins the rules, not today's README.
CI runs the gate on the real tree as a separate step.

    python3 extras/tools/test_check_repo.py      # exit 0 when every case passes

The pioasm regeneration cases need the pioasm that ships with arduino-pico.
They run when PIOASM names it or when one is found under ~/.arduino15, and are
skipped with a message otherwise.

@license MIT License
"""
import glob
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
GATE = os.path.join(HERE, "check_repo.py")
REPO = os.path.dirname(os.path.dirname(HERE))
RULES = ("version", "changelog", "tag", "packaging", "platformio",
         "emoji", "badges", "privacy", "pioasm", "keywords")
FINDING = re.compile(r"^(%s): " % "|".join(RULES))

BASE = "https://github.com/angeloINTJ/USBSnifferPIO_RP2040"
PLATFORM = "https://github.com/maxgerhardt/platform-raspberrypi.git"

FIXTURE = {
    "library.properties": (
        "name=USBSnifferPIO_RP2040\n"
        "version=1.2.2\n"
        "author=Fixture Author\n"
        "maintainer=Fixture Author\n"
        "sentence=Passive USB 1.1 packet sniffer.\n"
        "paragraph=Fixture paragraph.\n"
        "category=Communication\n"
        f"url={BASE}\n"
        "architectures=rp2040\n"
        "includes=USBSnifferPIO_RP2040.h\n"
        "depends=\n"
    ),
    "library.json": (
        "{\n"
        '  "name": "USBSnifferPIO_RP2040",\n'
        '  "version": "1.2.2",\n'
        '  "frameworks": "arduino",\n'
        '  "platforms": "raspberrypi",\n'
        '  "export": {\n'
        '    "exclude": [".github", ".gitignore", "extras", "docs", "AGENTS.md"]\n'
        "  }\n"
        "}\n"
    ),
    "CHANGELOG.md": (
        "# Changelog\n"
        "\n"
        "## [Unreleased]\n"
        "\n"
        "## [1.2.2] - 2026-12-03\n"
        "\n"
        "### Fixed\n"
        "- One fix, described in an arrow: v1.2.1 \u2192 v1.2.2.\n"
        "\n"
        "## [1.2.1] - 2026-11-25\n"
        "\n"
        "- Another.\n"
        "\n"
        "## [1.0.0] - 2026-03-29\n"
        "\n"
        "- First.\n"
        "\n"
        f"[Unreleased]: {BASE}/compare/v1.2.2...HEAD\n"
        f"[1.2.2]: {BASE}/compare/v1.2.1...v1.2.2\n"
        f"[1.2.1]: {BASE}/compare/v1.0.0...v1.2.1\n"
        f"[1.0.0]: {BASE}/releases/tag/v1.0.0\n"
    ),
    "README.md": (
        "# USBSnifferPIO_RP2040\n"
        "\n"
        "[![License: MIT](https://img.shields.io/badge/License-MIT-1f6355?style=flat-square&labelColor=5f5b54)](LICENSE)\n"
        "[![CI](https://img.shields.io/github/actions/workflow/status/angeloINTJ/USBSnifferPIO_RP2040/build.yml"
        "?branch=main&label=CI&style=flat-square&labelColor=5f5b54)](x)\n"
        "\n"
        "Box drawing is not an icon: \u250c\u2500\u2500\u2510 and \u2192 arrows are text.\n"
        "Commits use 117550822+angeloINTJ@users.noreply.github.com; clone with git@github.com:angeloINTJ/x.git.\n"
        "\n"
        "## Installation\n"
        "\n"
        "```ini\n"
        "[env:pico]\n"
        f"platform = {PLATFORM}\n"
        "board = pico\n"
        "framework = arduino\n"
        "board_build.core = earlephilhower\n"
        "lib_deps =\n"
        "    angelointj/USBSnifferPIO_RP2040@^1.2.2\n"
        "```\n"
    ),
    "keywords.txt": (
        "# Fixture keywords\n"
        "USBSnifferPIO\tKEYWORD1\n"
        "begin\tKEYWORD2\n"
        "task\tKEYWORD2\n"
        "decoder\tKEYWORD2\n"
        "isRunning\tKEYWORD2\n"
    ),
    "LICENSE": "MIT License\n",
    "AGENTS.md": "# Agents\n\nThe example identity is you@example.com.\n",
    ".gitignore": "build/\n",
    "docs/VERIFICATION.md": "# Verification\n",
    "src/USBSnifferPIO_RP2040.h": (
        "#pragma once\n"
        "class USBSnifferPIO {\n"
        "public:\n"
        "    USBSnifferPIO();\n"
        "    ~USBSnifferPIO();\n"
        "\n"
        "    bool begin(\n"
        "        unsigned pin_dp);\n"
        "    void task();\n"
        "    const USBPacketDecoder& decoder() const { return _decoder; }\n"
        "    bool isRunning() const { return _running; }\n"
        "\n"
        "private:\n"
        "    bool setupDMA();\n"
        "    bool _running;\n"
        "};\n"
    ),
    "src/usb_sniffer.pio": ".program usb_sniffer\n    in pins, 2\n",
    "src/usb_sniffer.pio.h": (
        "// -------------------------------------------------- //\n"
        "// This file is autogenerated by pioasm; do not edit! //\n"
        "// -------------------------------------------------- //\n"
        "\n"
        "#pragma once\n"
    ),
    "examples/basic/basic.ino": 'void setup() { Serial.println("PASS"); }\nvoid loop() {}\n',
    "extras/test_bench/OPTIMIZATION_LOG.md": "# Snapshot\n\nA snapshot may keep its \u2713 marks.\n",
    ".github/workflows/build.yml": (
        "name: CI\n"
        "jobs:\n"
        "  platformio:\n"
        "    steps:\n"
        "      - run: |\n"
        "          pio ci examples/basic --lib . --board pico \\\n"
        f'            -O "platform = {PLATFORM}" \\\n'
        '            -O "board_build.core = earlephilhower"\n'
    ),
}


def write(root, rel, text):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def write_bytes(root, rel, data):
    path = os.path.join(root, rel)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)


def read(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8", newline="") as f:
        return f.read()


def replace(root, rel, old, new):
    text = read(root, rel)
    if old not in text:
        raise AssertionError(f"mutation did not apply: {old!r} is not in {rel}")
    write(root, rel, text.replace(old, new, 1))


def append(root, rel, text):
    write(root, rel, read(root, rel) + text)


def find_pioasm():
    path = os.environ.get("PIOASM")
    if path:
        return path if os.access(path, os.X_OK) else None
    found = sorted(glob.glob(os.path.expanduser("~/.arduino15/packages/rp2040/tools/pqt-pioasm/*/pioasm")))
    return found[-1] if found else None


def clean_env(extra=None):
    env = {k: v for k, v in os.environ.items() if k != "GITHUB_REF"}
    env.update(extra or {})
    return env


def run_gate(root, args=(), env=None):
    proc = subprocess.run([sys.executable, GATE, "--root", root, *args],
                          capture_output=True, text=True, env=env or clean_env())
    out = proc.stdout + proc.stderr
    findings = [line for line in proc.stdout.splitlines() if FINDING.match(line)]
    return proc.returncode, findings, out


failures = []
skipped = []


def case(name, mutate=None, rule=None, args=(), env=None, forbid_in_output=(), count=1):
    """rule=None: the gate must pass. rule="x": exactly `count` findings, all from x.
    rule=("x", "y"): exactly one finding from each."""
    tmp = tempfile.mkdtemp(prefix="check_repo_test_")
    try:
        for rel, text in FIXTURE.items():
            write(tmp, rel, text)
        if mutate:
            mutate(tmp)
        rc, findings, out = run_gate(tmp, args, env)
        problems = []
        if rule is None:
            if rc != 0 or findings:
                problems.append(f"expected a clean pass, got exit {rc} and {len(findings)} finding(s)")
        else:
            if rc != 1:
                problems.append(f"expected exit 1, got {rc}")
            expected = sorted(rule) if isinstance(rule, tuple) else [rule] * count
            got = sorted(finding.split(":", 1)[0] for finding in findings)
            if got != expected:
                problems.append(f"expected findings from {expected}, got {got}: {findings}")
        for secret in forbid_in_output:
            if secret in out:
                problems.append("the output repeats the value it reports; a public CI log would publish it")
        if problems:
            failures.append(name)
            print(f"FAIL  {name}")
            for p in problems:
                print(f"      {p}")
            print("      gate output:")
            for line in out.splitlines():
                print(f"        {line}")
        else:
            print(f"PASS  {name}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    if not os.path.exists(GATE):
        print(f"FAIL  {GATE} does not exist")
        return 1

    # --- the clean fixture and the command line ---
    case("clean fixture passes")
    proc = subprocess.run([sys.executable, GATE, "--list"], capture_output=True, text=True)
    missing = [r for r in RULES if not re.search(r"^%s\b" % r, proc.stdout, re.M)]
    if proc.returncode != 0 or missing:
        failures.append("--list")
        print(f"FAIL  --list names every rule (exit {proc.returncode}, missing {missing})")
    else:
        print("PASS  --list names every rule")
    proc = subprocess.run([sys.executable, GATE, "--only", "nosuchrule"], capture_output=True, text=True)
    if proc.returncode != 2:
        failures.append("--only unknown")
        print(f"FAIL  --only with an unknown rule exits 2 (got {proc.returncode})")
    else:
        print("PASS  --only with an unknown rule exits 2")
    case("--only runs the named rules alone",
         lambda r: replace(r, "library.json", '"version": "1.2.2"', '"version": "1.2.1"'),
         None, args=("--only", "emoji,badges"))

    # --- version ---
    case("version: library.json version differs",
         lambda r: replace(r, "library.json", '"version": "1.2.2"', '"version": "1.2.1"'), "version")
    case("version: library.json name differs",
         lambda r: replace(r, "library.json", '"name": "USBSnifferPIO_RP2040"', '"name": "Other"'), "version")
    case("version: library.json is not valid JSON (one finding, dependent checks skipped)",
         lambda r: replace(r, "library.json", '"frameworks": "arduino",', '"frameworks": "arduino",,'), "version")

    # --- changelog ---
    case("changelog: [Unreleased] is not the first section",
         lambda r: replace(r, "CHANGELOG.md", "## [Unreleased]\n\n", ""), "changelog")
    case("changelog: a release dated after the newer one",
         lambda r: replace(r, "CHANGELOG.md", "## [1.2.1] - 2026-11-25", "## [1.2.1] - 2026-12-31"), "changelog")

    def version_out_of_order(r):
        replace(r, "CHANGELOG.md", "## [1.0.0] - 2026-03-29", "## [1.3.0] - 2026-03-29")
        replace(r, "CHANGELOG.md", f"[1.2.1]: {BASE}/compare/v1.0.0...v1.2.1",
                f"[1.2.1]: {BASE}/compare/v1.3.0...v1.2.1")
        replace(r, "CHANGELOG.md", f"[1.0.0]: {BASE}/releases/tag/v1.0.0",
                f"[1.3.0]: {BASE}/releases/tag/v1.3.0")
    case("changelog: versions not in descending order", version_out_of_order, "changelog")

    def no_section_for_version(r):
        replace(r, "library.properties", "version=1.2.2", "version=1.2.3")
        replace(r, "library.json", '"version": "1.2.2"', '"version": "1.2.3"')
    case("changelog: the library's version has no section", no_section_for_version, "changelog")
    case("changelog: a compare link names the wrong base",
         lambda r: replace(r, "CHANGELOG.md", f"{BASE}/compare/v1.0.0...v1.2.1", f"{BASE}/compare/v1.1.0...v1.2.1"),
         "changelog")
    case("changelog: the oldest release has no link",
         lambda r: replace(r, "CHANGELOG.md", f"[1.0.0]: {BASE}/releases/tag/v1.0.0\n", ""), "changelog")
    case("changelog: [Unreleased] compares from an old release",
         lambda r: replace(r, "CHANGELOG.md", f"{BASE}/compare/v1.2.2...HEAD", f"{BASE}/compare/v1.2.1...HEAD"),
         "changelog")

    # --- tag ---
    case("tag: --tag equal to v<version> passes", None, None, args=("--tag", "v1.2.2"))
    case("tag: --tag names another version", None, "tag", args=("--tag", "v1.2.1"))
    case("tag: --tag without the v prefix", None, "tag", args=("--tag", "1.2.2"))
    case("tag: GITHUB_REF names another tag", None, "tag",
         env=clean_env({"GITHUB_REF": "refs/tags/v9.9.9"}))
    case("tag: GITHUB_REF naming the library's own tag passes", None, None,
         env=clean_env({"GITHUB_REF": "refs/tags/v1.2.2"}))
    case("tag: GITHUB_REF on a branch is not a tag", None, None,
         env=clean_env({"GITHUB_REF": "refs/heads/main"}))

    # --- packaging ---
    case("packaging: a new top-level file outside the package and not excluded",
         lambda r: write(r, "NOTES.md", "# Notes\n"), "packaging")
    case("packaging: a dev folder dropped from export.exclude",
         lambda r: replace(r, "library.json", '"docs", ', ""), "packaging")
    case("packaging: export.exclude drops part of the library",
         lambda r: replace(r, "library.json", '"AGENTS.md"]', '"AGENTS.md", "src"]'), "packaging")
    case("packaging: the header in includes= does not exist",
         lambda r: replace(r, "library.properties", "includes=USBSnifferPIO_RP2040.h", "includes=Missing.h"),
         "packaging")

    # --- platformio ---
    case("platformio: an older pin of the same major passes",
         lambda r: replace(r, "README.md", "USBSnifferPIO_RP2040@^1.2.2", "USBSnifferPIO_RP2040@^1.2.1"), None)
    case("platformio: the README pins a version newer than the library",
         lambda r: replace(r, "README.md", "USBSnifferPIO_RP2040@^1.2.2", "USBSnifferPIO_RP2040@^1.3.0"),
         "platformio")
    case("platformio: the README pins another major",
         lambda r: replace(r, "README.md", "USBSnifferPIO_RP2040@^1.2.2", "USBSnifferPIO_RP2040@^0.9.0"),
         "platformio")
    case("platformio: the README and CI name different platforms",
         lambda r: replace(r, "README.md", f"platform = {PLATFORM}\n", f"platform = {PLATFORM}#develop\n"),
         "platformio")
    case("platformio: CI does not select the arduino-pico core",
         lambda r: replace(r, ".github/workflows/build.yml", ' \\\n            -O "board_build.core = earlephilhower"', ""),
         "platformio")
    case("platformio: the README block does not select the core",
         lambda r: replace(r, "README.md", "board_build.core = earlephilhower\n", ""), "platformio")

    # --- emoji ---
    case("emoji: a warning sign with its presentation selector counts once",
         lambda r: append(r, "README.md", "\n> **\u26a0\ufe0f Note**\n"), "emoji")
    case("emoji: two symbols on one line are two findings",
         lambda r: append(r, "AGENTS.md", "\nDone \u2713, failed \u2717\n"), "emoji", count=2)
    case("emoji: a check mark printed by an example",
         lambda r: replace(r, "examples/basic/basic.ino", '"PASS"', '"PASS \u2713"'), "emoji")

    # --- badges ---
    case("badges: a shields.io badge in the flat style",
         lambda r: append(r, "README.md", "\n[![X](https://img.shields.io/badge/X-y-1f6355)](z)\n"), "badges")

    # --- privacy ---
    address = "someone" + "@" + "gmail.com"
    case("privacy: an e-mail address that is not a noreply one",
         lambda r: append(r, "AGENTS.md", f"\nContact: {address}\n"), "privacy", forbid_in_output=(address,))
    token = "ghp_" + "A1b2C3d4E5" * 3 + "F6g7H8"
    case("privacy: a GitHub token",
         lambda r: append(r, "extras/test_bench/OPTIMIZATION_LOG.md", f"\ntoken = {token}\n"), "privacy",
         forbid_in_output=(token,))
    marker = "-----BEGIN " + "PRIVATE KEY-----"
    case("privacy: private key material",
         lambda r: write(r, "docs/key.txt", f"{marker}\n{'Q' * 64}\n"), "privacy")

    # --- pioasm (banner) ---
    case("pioasm: the header is not pioasm output",
         lambda r: replace(r, "src/usb_sniffer.pio.h", "autogenerated by pioasm", "written by hand"), "pioasm")

    # --- keywords ---
    case("keywords: a public method without a keyword",
         lambda r: replace(r, "src/USBSnifferPIO_RP2040.h", "\nprivate:\n", "    void newMethod();\n\nprivate:\n"),
         "keywords")
    case("keywords: a private method needs no keyword",
         lambda r: replace(r, "src/USBSnifferPIO_RP2040.h", "\nprivate:\n", "\nprivate:\n    bool hiddenHelper();\n"),
         None)

    # --- found in the review of 2026-12-03: values other rules echoed, files and
    # forms the rules missed. Each of these passed the gate before its fix. ---
    tok = "ghp_" + "Z9y8X7w6V5" * 3 + "U4t3S2"
    case("privacy: a token in a CHANGELOG link is not echoed by the changelog rule",
         lambda r: replace(r, "CHANGELOG.md", f"[1.2.1]: {BASE}/compare/v1.0.0...v1.2.1",
                           f"[1.2.1]: https://x:{tok}@github.com/compare/v1.0.0...v1.2.1"),
         ("changelog", "privacy"), forbid_in_output=(tok,))
    case("privacy: an address in includes= is not echoed by the packaging rule",
         lambda r: replace(r, "library.properties", "includes=USBSnifferPIO_RP2040.h", f"includes={address}"),
         ("packaging", "privacy"), forbid_in_output=(address,))
    case("privacy: a file with a NUL byte is still scanned",
         lambda r: write(r, "docs/dump.txt", "header\x00\x01 contact " + address + "\n"), "privacy",
         forbid_in_output=(address,))
    case("privacy: a UTF-16 file is still scanned",
         lambda r: write_bytes(r, "docs/notes.txt", ("contact " + address + "\n").encode("utf-16")), "privacy",
         forbid_in_output=(address,))
    case("privacy: a PGP private key block",
         lambda r: write(r, "docs/key.asc", "-----BEGIN PGP " + "PRIVATE KEY BLOCK-----\n" + "Q" * 64 + "\n"),
         "privacy")
    accented = "jos\u00e9" + "@" + "gmail.com"
    case("privacy: an address with a non-ASCII local part",
         lambda r: append(r, "AGENTS.md", f"\nContact: {accented}\n"), "privacy", forbid_in_output=(accented,))

    case("packaging: export.exclude names a file of the library",
         lambda r: replace(r, "library.json", '"AGENTS.md"]', '"AGENTS.md", "src/usb_sniffer.pio.h"]'), "packaging")
    case("packaging: export.exclude has a glob that matches the library",
         lambda r: replace(r, "library.json", '"AGENTS.md"]', '"AGENTS.md", "*.h"]'), "packaging")
    case("packaging: export.exclude names a library folder as ./src/",
         lambda r: replace(r, "library.json", '"AGENTS.md"]', '"AGENTS.md", "./src/"]'), "packaging")
    case("packaging: export.include is not used by this library",
         lambda r: replace(r, "library.json", '"export": {\n', '"export": {\n    "include": ["src"],\n'), "packaging")
    case("packaging: --only packaging still reports a library.json that does not parse",
         lambda r: replace(r, "library.json", '"frameworks": "arduino",', '"frameworks": "arduino",,'), "packaging",
         args=("--only", "packaging"))

    case("platformio: a commented-out core line in the README does not count",
         lambda r: replace(r, "README.md", "board_build.core = earlephilhower\n", "; board_build.core = earlephilhower\n"),
         "platformio")
    case("platformio: a commented-out core line in CI does not count",
         lambda r: replace(r, ".github/workflows/build.yml", '            -O "board_build.core = earlephilhower"\n',
                           '            # -O "board_build.core = earlephilhower"\n'), "platformio")
    case("platformio: a pin written with non-ASCII digits is not a pin",
         lambda r: replace(r, "README.md", "USBSnifferPIO_RP2040@^1.2.2", "USBSnifferPIO_RP2040@^\u0661.\u0662.\u0662"),
         "platformio")

    case("changelog: a date that does not exist",
         lambda r: replace(r, "CHANGELOG.md", "## [1.2.1] - 2026-11-25", "## [1.2.1] - 2026-11-31"), "changelog")

    def newer_section(r):
        replace(r, "CHANGELOG.md", "## [1.2.2] - 2026-12-03", "## [1.2.3] - 2026-12-04\n\n- Next.\n\n## [1.2.2] - 2026-12-03")
        replace(r, "CHANGELOG.md", f"[Unreleased]: {BASE}/compare/v1.2.2...HEAD",
                f"[Unreleased]: {BASE}/compare/v1.2.3...HEAD\n[1.2.3]: {BASE}/compare/v1.2.2...v1.2.3")
    case("changelog: a section newer than the library's version", newer_section, "changelog")

    case("emoji: a symbol in a .pio file", lambda r: append(r, "src/usb_sniffer.pio", "; done \u2705\n"), "emoji")
    case("emoji: a symbol in a file with no extension", lambda r: append(r, "LICENSE", "\u2705\n"), "emoji")
    case("emoji: a GitHub shortcode in Markdown", lambda r: append(r, "README.md", "\nShip it :rocket:\n"), "emoji")
    case("emoji: a time of day is not a shortcode", lambda r: append(r, "README.md", "\nAt 10:30:45 the run ended.\n"),
         None)

    case("badges: a raster shields.io badge",
         lambda r: append(r, "README.md", "\n[![X](https://raster.shields.io/badge/X-y-1f6355)](z)\n"), "badges")
    case("badges: flat-square in the badge text is not the style",
         lambda r: append(r, "README.md", "\n[![X](https://img.shields.io/badge/style=flat-square-y-1f6355)](z)\n"),
         "badges")

    case("keywords: public methods declared in other forms",
         lambda r: replace(r, "src/USBSnifferPIO_RP2040.h", "\nprivate:\n",
                           "    unsigned long newA();\n    [[nodiscard]] bool newB();\n"
                           "    std::pair<int, int> newC();\n    unsigned long\n        newD();\n\nprivate:\n"),
         "keywords", count=4)

    def git_fixture(r, track):
        for cmd in (["git", "init", "-q"], ["git", "add", "-A"],
                    ["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "base"]):
            subprocess.run(cmd, cwd=r, check=True, capture_output=True)
        write(r, "NOTES.md", "# Notes\n")
        if track:
            subprocess.run(["git", "add", "NOTES.md"], cwd=r, check=True, capture_output=True)
    case("files: in a git checkout an untracked file is not judged", lambda r: git_fixture(r, False), None)
    case("files: in a git checkout a tracked file is judged", lambda r: git_fixture(r, True), "packaging")

    empty = tempfile.mkdtemp(prefix="check_repo_empty_")
    try:
        rc, _findings, _out = run_gate(empty)
    finally:
        shutil.rmtree(empty, ignore_errors=True)
    if rc != 2:
        failures.append("empty root")
        print(f"FAIL  a root with no files exits 2, not a clean pass (got {rc})")
    else:
        print("PASS  a root with no files exits 2, not a clean pass")

    tmp = tempfile.mkdtemp(prefix="check_repo_slow_")
    try:
        for rel, text in FIXTURE.items():
            write(tmp, rel, text)
        append(tmp, "AGENTS.md", "\n@" + "a" * 200000 + "\n")
        started = time.monotonic()
        rc, _findings, _out = run_gate(tmp)
        elapsed = time.monotonic() - started
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    if rc != 0 or elapsed > 10:
        failures.append("long line")
        print(f"FAIL  a 200,000-character line with an at sign takes {elapsed:.1f} s (limit 10 s), exit {rc}")
    else:
        print(f"PASS  a 200,000-character line with an at sign takes {elapsed:.1f} s")

    # --- pioasm (regeneration), with the real program and header ---
    pioasm = find_pioasm()
    real_pio = os.path.join(REPO, "src", "usb_sniffer.pio")
    real_hdr = os.path.join(REPO, "src", "usb_sniffer.pio.h")
    if not pioasm:
        skipped.append("pioasm regeneration")
        print("SKIP  pioasm regeneration: no pioasm found (set PIOASM to the one arduino-pico ships)")
    else:
        def with_real_sources(r, extra=""):
            shutil.copyfile(real_pio, os.path.join(r, "src", "usb_sniffer.pio"))
            shutil.copyfile(real_hdr, os.path.join(r, "src", "usb_sniffer.pio.h"))
            if extra:
                append(r, "src/usb_sniffer.pio.h", extra)
        case("pioasm: the real header is what pioasm writes", with_real_sources, None,
             args=("--pioasm", pioasm))
        case("pioasm: a hand edit to the generated header",
             lambda r: with_real_sources(r, "// edited by hand\n"), "pioasm", args=("--pioasm", pioasm))

    print()
    if failures:
        print(f"test_check_repo: {len(failures)} case(s) failed")
        return 1
    note = f" ({', '.join(skipped)} skipped)" if skipped else ""
    print(f"test_check_repo: all cases passed{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
