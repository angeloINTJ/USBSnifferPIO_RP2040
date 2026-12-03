#!/usr/bin/env python3
"""Repository gate: the version, the CHANGELOG and the package contents agree, and nothing private is published.

WHY THIS EXISTS
---------------
An Arduino/PlatformIO library states the same facts in several hand-edited
places: the version in library.properties and library.json, the CHANGELOG's
sections and compare links, the git tag, the PlatformIO block in the README, the
list of files the package leaves out. When one copy goes stale, a registry serves
a release nobody meant to publish. The repository is also public, so a token or
a personal e-mail address that gets committed stays in its history for good. CI
runs this gate on every pull request (and on a tag push, with the tag), so a
drift or a leak fails the check before it reaches a release.

RULES (each one is a function; `--list` prints them)
  version     library.properties has a MAJOR.MINOR.PATCH version; library.json
              parses and has the same version and name.
  changelog   CHANGELOG.md starts with [Unreleased], lists versions in strictly
              descending order with dates that never increase, has a section for
              the library's version, and its link references are exactly the
              compare links of that order (the oldest release links to its tag).
  tag         the tag being released is v<version> (only when there is a tag).
  packaging   every top-level entry that is not part of the package is in
              library.json "export.exclude", nothing of the package is, and the
              header named by includes= exists under src/.
  platformio  the README's PlatformIO block selects the arduino-pico core and pins
              a version the library can have; CI builds with the same platform
              and core.
  emoji       no emoji or pictograph in the text files (the Angulo standard writes
              a state in words); dated snapshots are exempt.
  badges      every shields.io badge URL in the Markdown files has
              style=flat-square; dated snapshots are exempt.
  privacy     no e-mail address (no-reply and example ones excepted), token or
              private key in any text file, snapshots included. A finding names
              the kind and the place, never the value, because CI logs are public.
  pioasm      src/usb_sniffer.pio.h says it is pioasm output; with --pioasm it is
              also byte-identical to what that pioasm writes for
              src/usb_sniffer.pio.
  keywords    every public method of class USBSnifferPIO has a KEYWORD2 line in
              keywords.txt, so the Arduino IDE highlights it.

FILES SCANNED
  When --root is the top level of a git checkout, the files git tracks, so build
  output and ignored files are not judged. Anywhere else (the self-test's
  temporary copy, an unpacked archive), every file under it except .git.

    python3 extras/tools/check_repo.py                       # every rule, this repository
    python3 extras/tools/check_repo.py --tag v1.2.2          # also check the tag being released
    python3 extras/tools/check_repo.py --only pioasm --pioasm /path/to/pioasm
    python3 extras/tools/check_repo.py --list

Without --tag, a GITHUB_REF that starts with refs/tags/ names the tag. Each
finding is one line, "<rule>: <path>[:<line>]: <message>", with the path relative
to --root; the last line is the verdict. Exit status: 0 clean, 1 findings, 2 a
usage error. extras/tools/test_check_repo.py is this gate's specification: it
breaks each rule on purpose in a synthetic copy and wants the findings counted.

@license MIT License
"""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from functools import cached_property

# Dated records are never edited, because an edited record stops being evidence, so
# the rules about how a document looks skip them. The privacy rule does not: a
# secret in a record is published all the same.
SNAPSHOTS = {"extras/test_bench/OPTIMIZATION_LOG.md"}

# What a user installs. Every other top-level entry is development material and
# must be named in library.json "export.exclude", because PlatformIO publishes
# whatever that list leaves out (verify_published.py compares both registries with
# the tag).
ALLOWED = {
    "src", "examples", "library.json", "library.properties", "keywords.txt", "README.md",
    "CHANGELOG.md", "LICENSE", "CONTRIBUTING.md", "SECURITY.md", "CODE_OF_CONDUCT.md",
}

TEXT_EXTENSIONS = {".md", ".ino", ".cpp", ".c", ".h", ".py", ".sh", ".yml", ".yaml", ".txt",
                   ".properties", ".json"}

README = "README.md"
CHANGELOG = "CHANGELOG.md"
WORKFLOW = ".github/workflows/build.yml"
PIO_PROGRAM = "src/usb_sniffer.pio"
PIO_HEADER = "src/usb_sniffer.pio.h"
LIBRARY_HEADER = "src/USBSnifferPIO_RP2040.h"
KEYWORDS = "keywords.txt"
REGENERATE = "cd src && pioasm -o c-sdk usb_sniffer.pio usb_sniffer.pio.h"

# re.ASCII: \d must not accept the digits of other scripts, which int() would
# happily turn into a version.
VERSION = re.compile(r"\d+\.\d+\.\d+", re.ASCII)
RELEASE_HEADING = re.compile(r"## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})", re.ASCII)
LINK_REFERENCE = re.compile(r"\[([^\]]+)\]: (\S+)")

FENCE = re.compile(r"\s*(`{3,})(.*)")
PLATFORM_LINE = re.compile(r"\s*platform\s*=\s*(\S+)")
CI_PLATFORM = re.compile(r"""platform\s*=\s*([^\s"']+)""")
CORE_LINE = re.compile(r"board_build\.core\s*=\s*earlephilhower")

# Symbols that render as pictures: the pictograph planes, the dingbat and arrow
# blocks (check marks, warning sign, stars) and a few lone ones. U+FE0F, the
# selector that asks for the picture form, belongs to the symbol it follows. Written
# with escapes so that this file does not trip its own rule.
EMOJI = re.compile(
    r"[\U0001F000-\U0001FAFF\U00002600-\U000027BF\U00002B00-\U00002BFF\U000023E9-\U000023FA"
    r"\U0000231A\U0000231B\U00002139\U0000203C\U00002049\U000024C2]\U0000FE0F?|\U0000FE0F"
)

SHIELD_URL = re.compile(r"""(?:https?:)?//img\.shields\.io[^\s)\]>"'<`]*""")

EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z]{2,}")
HARMLESS_DOMAINS = {"users.noreply.github.com", "example.com", "example.org", "example.net"}
HARMLESS_ADDRESSES = {"git@github.com"}  # GitHub's SSH user, which every clone URL carries
# The private-key pattern spells PRIVATE as PRIVAT[E] so that this line does not
# match itself when the gate scans its own source.
SECRETS = (
    ("a GitHub token", re.compile(r"ghp_[A-Za-z0-9]{36}")),
    ("a GitHub token", re.compile(r"gh[ousr]_[A-Za-z0-9]{36}")),
    ("a GitHub fine-grained token", re.compile(r"github_pat_[A-Za-z0-9_]{22,}")),
    ("an AWS access key id", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("a Slack token", re.compile(r"xox[baprs]-[A-Za-z0-9-]{10,}")),
    ("a private key", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVAT[E] KEY-----")),
)

METHOD = re.compile(r"\s*(?:(?:static|virtual|inline|const)\s+)*[\w:<>]+\s*[&*]?\s+[&*]?(\w+)\s*\(")
ACCESS_LABEL = re.compile(r"\s*(public|private|protected)\s*:(?!:)")
# `class USBSnifferPIO;` has no body to read the methods from.
FORWARD_DECLARATION = re.compile(r"class USBSnifferPIO\s*;")

# JSON-quote any text taken from a file before it goes into a message: the result
# is one line of ASCII whatever the file held.
quote = json.dumps


def split_lines(text):
    """Lines without their terminators, split on LF only so the numbers match an editor's."""
    return [line[:-1] if line.endswith("\r") else line for line in text.split("\n")]


def as_tuple(version):
    return tuple(int(part) for part in version.split("."))


def read_text(path):
    """The file as text, or None when it is missing or binary (a NUL in its first 8 KiB)."""
    if not os.path.isfile(path):
        return None
    with open(path, "rb") as handle:
        head = handle.read(8192)
        if b"\0" in head:
            return None
        data = head + handle.read()
    return data.decode("utf-8", errors="replace")


def parse_properties(text):
    """The key=value lines of a library.properties file; '#' starts a comment."""
    props = {}
    for line in split_lines(text):
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            props[key.strip()] = value.strip()
    return props


def git_toplevel(root):
    """The top level of the git checkout that holds root, or None when there is none."""
    try:
        proc = subprocess.run(["git", "-C", root, "rev-parse", "--show-toplevel"], capture_output=True)
    except OSError:  # no git on this machine
        return None
    if proc.returncode != 0:
        return None
    return os.fsdecode(proc.stdout.rstrip(b"\r\n")) or None


def list_files(root):
    """Relative paths, '/'-separated and sorted, of the files the rules scan."""
    top = git_toplevel(root)
    # A root inside a larger checkout (or a copy of the tree in a temporary folder)
    # is not the checkout's own tree: git would list the larger one's files.
    if top is not None and os.path.realpath(top) == os.path.realpath(root):
        listing = subprocess.run(["git", "-C", root, "ls-files", "-z"], capture_output=True, check=True)
        return sorted(dict.fromkeys(os.fsdecode(path) for path in listing.stdout.split(b"\0") if path))

    def unreadable(error):
        raise error  # a folder the walk cannot open is not an empty folder

    files = []
    for base, dirs, names in os.walk(root, onerror=unreadable):
        dirs[:] = [name for name in dirs if name != ".git"]
        # git lists a symlink to a folder as a path, and so must this walk.
        names = names + [name for name in dirs if os.path.islink(os.path.join(base, name))]
        for name in names:
            files.append(os.path.relpath(os.path.join(base, name), root).replace(os.sep, "/"))
    return sorted(files)


class Report:
    """The findings of one rule, each already formatted as an output line."""

    def __init__(self, rule):
        self.rule = rule
        self.lines = []

    def add(self, path, message, line=None):
        where = path if line is None else f"{path}:{line}"
        # One finding is one line, whatever the message was built from.
        self.lines.append(re.sub(r"[\x00-\x1f\x7f]", "?", f"{self.rule}: {where}: {message}"))


class Repo:
    """The tree under check. Rules ask it for text and for the parsed manifests; each is read once."""

    def __init__(self, root, tag=None, pioasm=None):
        self.root = root
        self.tag = tag
        self.pioasm = pioasm
        self.files = list_files(root)
        self.fileset = set(self.files)
        self._text = {}

    def read(self, rel):
        if rel not in self._text:
            self._text[rel] = read_text(os.path.join(self.root, rel))
        return self._text[rel]

    @cached_property
    def props(self):
        """library.properties as a dict, or None when the file is missing."""
        text = self.read("library.properties")
        return None if text is None else parse_properties(text)

    @cached_property
    def version(self):
        """The library's version when it is well formed, else None (the version rule reports that)."""
        value = (self.props or {}).get("version")
        return value if value is not None and VERSION.fullmatch(value) else None

    @cached_property
    def manifest(self):
        """(library.json as a dict, None, None), or (None, why not, line) when it cannot be used."""
        text = self.read("library.json")
        if text is None:
            return None, "file is missing or is not text; PlatformIO reads the package from it", None
        try:
            data = json.loads(text)
        except ValueError as error:  # json.JSONDecodeError is one; it knows the line
            return None, f"is not valid JSON: {getattr(error, 'msg', error)}", getattr(error, "lineno", None)
        if not isinstance(data, dict):
            return None, "the top level is not a JSON object", None
        return data, None, None

    @property
    def library_json(self):
        return self.manifest[0]


def rule_version(repo):
    report = Report("version")
    props = repo.props
    if props is None:
        report.add("library.properties", "file is missing; the Arduino Library Manager reads the library from it")
    else:
        version = props.get("version")
        if version is None:
            report.add("library.properties", "there is no version= line")
        elif not VERSION.fullmatch(version):
            report.add("library.properties", f"version={version} is not MAJOR.MINOR.PATCH with digits only")
        if "name" not in props:
            report.add("library.properties", "there is no name= line")
    data, problem, line = repo.manifest
    if data is None:
        # This one finding stands for every check that needs the file: the other
        # rules skip those checks instead of repeating it.
        report.add("library.json", problem, line)
    elif props is not None:
        for key in ("version", "name"):
            if key in props and data.get(key) != props[key]:
                report.add("library.json", f"{key} is {quote(data.get(key))} here but {quote(props[key])} "
                                           "in library.properties; make them equal")
    return report.lines


def rule_changelog(repo):
    report = Report("changelog")
    text = repo.read(CHANGELOG)
    if text is None:
        report.add(CHANGELOG, "file is missing or is not text; keep a changelog with an [Unreleased] section")
        return report.lines
    lines = split_lines(text)
    headings = [(number, line) for number, line in enumerate(lines, 1) if line.startswith("## ")]
    if not headings:
        report.add(CHANGELOG, 'there is no "## " section; the first one must be "## [Unreleased]"')

    releases = []  # (line number, version, version as a tuple, date) in file order
    for index, (number, line) in enumerate(headings):
        match = RELEASE_HEADING.fullmatch(line)
        if match:
            releases.append((number, match.group(1), as_tuple(match.group(1)), match.group(2)))
        if index == 0:
            if line != "## [Unreleased]":
                report.add(CHANGELOG, f'the first section is {quote(line)}; it must be exactly "## [Unreleased]"',
                           number)
        elif not match:
            report.add(CHANGELOG, f'section {quote(line)} does not match "## [X.Y.Z] - YYYY-MM-DD"', number)

    # One finding per pair, even when the version and the date are both wrong: the
    # pair is what the author has to fix.
    for upper, lower in zip(releases, releases[1:]):
        problems = []
        if lower[2] >= upper[2]:
            problems.append(f"version {lower[1]} is listed below {upper[1]}; versions must decrease going down")
        if lower[3] > upper[3]:
            problems.append(f"date {lower[3]} is later than {upper[3]} above it; dates must not increase going down")
        if problems:
            report.add(CHANGELOG, "; ".join(problems), lower[0])

    version = repo.version
    if version is not None and version not in [release[1] for release in releases]:
        report.add(CHANGELOG, f"there is no section for version {version}, the one in library.properties; "
                              f"add '## [{version}] - YYYY-MM-DD'")

    if repo.props is None:
        return report.lines  # the version rule reports the missing file
    url = repo.props.get("url")
    if url is None:
        report.add("library.properties", "there is no url= line, so the CHANGELOG's links cannot be checked")
        return report.lines
    base = url.rstrip("/")
    if base.endswith(".git"):
        base = base[:-len(".git")]

    references = {}
    for number, line in enumerate(lines, 1):
        match = LINK_REFERENCE.fullmatch(line)
        if match:
            references.setdefault(match.group(1), (number, match.group(2)))  # the first one wins, as in Markdown

    expected = []  # (label, link, line of the heading it belongs to)
    unreleased = next((number for number, line in headings if line == "## [Unreleased]"), None)
    if unreleased is not None and releases:
        expected.append(("Unreleased", f"{base}/compare/v{releases[0][1]}...HEAD", unreleased))
    for index, (number, release, _, _) in enumerate(releases):
        if index + 1 < len(releases):
            expected.append((release, f"{base}/compare/v{releases[index + 1][1]}...v{release}", number))
        else:
            expected.append((release, f"{base}/releases/tag/v{release}", number))
    checked = set()
    for label, link, heading in expected:
        if label in checked:  # a repeated version is already a finding of its own
            continue
        checked.add(label)
        if label not in references:
            report.add(CHANGELOG, f"there is no link reference [{label}]: {link}", heading)
        elif references[label][1] != link:
            report.add(CHANGELOG, f"[{label}] points to {references[label][1]}; it must be {link}",
                       references[label][0])
    return report.lines


def rule_tag(repo):
    report = Report("tag")
    if repo.tag is None:
        return report.lines
    version = (repo.props or {}).get("version")
    if version is None:
        report.add("library.properties", f"cannot check the tag {quote(repo.tag)}: there is no version= line")
    elif repo.tag != f"v{version}":
        report.add("library.properties", f"the tag is {quote(repo.tag)}, but version={version} here makes the "
                                         f"release tag {quote('v' + version)}; change the tag or the version")
    return report.lines


def rule_packaging(repo):
    report = Report("packaging")
    data = repo.library_json
    if data is not None:  # an unusable library.json is the version rule's one finding
        export = data.get("export") or {}
        exclude = (export.get("exclude") or []) if isinstance(export, dict) else None
        if not isinstance(exclude, list) or not all(isinstance(entry, str) for entry in exclude):
            report.add("library.json", "export.exclude must be a list of strings")
        else:
            for entry in sorted({rel.split("/", 1)[0] for rel in repo.files}):
                if entry not in ALLOWED and entry not in exclude:
                    report.add(entry, "is not part of the package and is not in export.exclude of library.json; "
                                      "add it there, or PlatformIO publishes it")
            for entry in dict.fromkeys(exclude):
                if entry in ALLOWED:
                    report.add("library.json", f"export.exclude lists {quote(entry)}, which is part of the package; "
                                               "remove it from the list")
    includes = (repo.props or {}).get("includes", "")
    for header in (name.strip() for name in includes.split(",")):
        if header and f"src/{header}" not in repo.fileset:
            report.add("library.properties", f"includes= names {quote(header)}, which is not a file under src/; "
                                             "name a header that exists")
    return report.lines


def find_ini_block(lines):
    """(line number of the opening fence, the block's lines) for the first ini block with lib_deps."""
    index = 0
    while index < len(lines):
        opening = FENCE.fullmatch(lines[index])
        if not opening:
            index += 1
            continue
        ticks, info = len(opening.group(1)), opening.group(2).split()
        end = index + 1
        while end < len(lines):  # an unterminated block runs to the end, as in Markdown
            closing = FENCE.fullmatch(lines[end])
            if closing and len(closing.group(1)) >= ticks and not closing.group(2).strip():
                break
            end += 1
        body = lines[index + 1:end]
        if info[:1] == ["ini"] and any("lib_deps" in line for line in body):
            return index + 1, body
        index = end + 1
    return None


def rule_platformio(repo):
    report = Report("platformio")
    text = repo.read(README)
    if text is None:
        report.add(README, "file is missing or is not text; it must show PlatformIO users how to install the library")
        return report.lines
    block = find_ini_block(split_lines(text))
    if block is None:
        report.add(README, "there is no ```ini block with lib_deps; show the platform, the core and the library pin")
        return report.lines
    opening, body = block

    platform = next((m.group(1) for m in map(PLATFORM_LINE.match, body) if m), None)
    if platform is None:
        report.add(README, "the ini block has no 'platform = <value>' line", opening)
    if not any(CORE_LINE.search(line) for line in body):
        report.add(README, "the ini block does not select the arduino-pico core ('board_build.core = earlephilhower'); "
                           "the library builds only on that core", opening)

    name = (repo.props or {}).get("name")
    if name is not None:
        pin = re.compile(r"([A-Za-z0-9_.-]+)/" + re.escape(name) + r"@\^(\d+\.\d+\.\d+)")
        pins = [(opening + 1 + offset, found) for offset, line in enumerate(body) for found in pin.finditer(line)]
        if not pins:
            report.add(README, f"the ini block has no pin like owner/{name}@^X.Y.Z in lib_deps", opening)
        elif repo.version is not None:
            current = as_tuple(repo.version)
            for number, found in pins:
                pinned = as_tuple(found.group(2))
                if pinned[0] != current[0]:
                    report.add(README, f"pins {found.group(2)}, another major version than the library's "
                                       f"{repo.version}", number)
                elif pinned > current:
                    report.add(README, f"pins {found.group(2)}, newer than the library's {repo.version}; "
                                       "no such release exists yet", number)

    workflow = repo.read(WORKFLOW)
    if workflow is None:
        report.add(WORKFLOW, "file is missing or is not text; CI must build the way the README tells users to")
        return report.lines
    if not CORE_LINE.search(workflow):
        report.add(WORKFLOW, "does not select the arduino-pico core ('board_build.core = earlephilhower'); "
                             "CI would build on a core the library does not support")
    if platform is not None:
        built_with = CI_PLATFORM.findall(workflow)
        if platform not in built_with:
            report.add(WORKFLOW, f"builds with platform {', '.join(sorted(set(built_with))) or 'none'}, but the README "
                                 f"tells users {platform}; make them equal")
    return report.lines


def rule_emoji(repo):
    report = Report("emoji")
    for rel in repo.files:
        if rel in SNAPSHOTS or os.path.splitext(rel)[1].lower() not in TEXT_EXTENSIONS:
            continue
        text = repo.read(rel)
        if text is None:
            continue
        for number, line in enumerate(split_lines(text), 1):
            for match in EMOJI.finditer(line):
                shown = " ".join(f"U+{ord(char):04X}" for char in match.group())
                report.add(rel, f"{shown} is an emoji or pictograph; write the state in words", number)
    return report.lines


def rule_badges(repo):
    report = Report("badges")
    for rel in repo.files:
        if not rel.lower().endswith(".md") or rel in SNAPSHOTS:
            continue
        text = repo.read(rel)
        if text is None:
            continue
        for number, line in enumerate(split_lines(text), 1):
            for match in SHIELD_URL.finditer(line):
                if "style=flat-square" not in match.group():
                    report.add(rel, "shields.io badge without style=flat-square; add it to the URL", number)
    return report.lines


def rule_privacy(repo):
    report = Report("privacy")
    for rel in repo.files:  # every text file, snapshots included
        text = repo.read(rel)
        if text is None:
            continue
        for number, line in enumerate(split_lines(text), 1):
            # The address pattern takes time quadratic in the length of a run of
            # address characters (a run of 80,000 took 4.1 s on 2026-12-03, Python
            # 3.14.4), so a line that has no '@' never reaches it.
            if "@" in line:
                for match in EMAIL.finditer(line):
                    address = match.group().lower()
                    if address not in HARMLESS_ADDRESSES and address.rsplit("@", 1)[1] not in HARMLESS_DOMAINS:
                        report.add(rel, "e-mail address (not printed here); use the account's users.noreply.github.com "
                                        "address or remove it", number)
            for kind, pattern in SECRETS:
                for _ in pattern.finditer(line):
                    report.add(rel, f"looks like {kind} (not printed here); remove it and, if it was ever pushed, "
                                    "revoke it", number)
    return report.lines


def rule_pioasm(repo):
    report = Report("pioasm")
    text = repo.read(PIO_HEADER)
    if text is None:
        report.add(PIO_HEADER, "file is missing or is not text; the PIO program is built from it")
        return report.lines
    if not any("autogenerated by pioasm" in line for line in split_lines(text)[:5]):
        report.add(PIO_HEADER, f"the first 5 lines do not say 'autogenerated by pioasm', so the file looks hand "
                               f"written; regenerate it with `{REGENERATE}`", 1)
    if repo.pioasm is None:
        return report.lines

    program = shutil.which(repo.pioasm)
    if program is None:
        report.add(PIO_PROGRAM, f"cannot run pioasm: {repo.pioasm} is not an executable file or a command on PATH")
        return report.lines
    # pioasm runs in src/, where a relative path to it would point somewhere else.
    program = os.path.abspath(program)
    handle, fresh_path = tempfile.mkstemp(prefix="check_repo_", suffix=".pio.h")
    os.close(handle)
    try:
        try:
            proc = subprocess.run([program, "-o", "c-sdk", "usb_sniffer.pio", fresh_path],
                                  cwd=os.path.join(repo.root, "src"), capture_output=True, text=True,
                                  errors="replace", timeout=120)
        except (OSError, subprocess.TimeoutExpired) as error:
            report.add(PIO_PROGRAM, f"could not run pioasm: {error}")
            return report.lines
        if proc.returncode != 0:
            said = (proc.stderr or proc.stdout).strip().splitlines()
            report.add(PIO_PROGRAM, f"pioasm exited with code {proc.returncode}" + (f": {said[0][:200]}" if said else ""))
            return report.lines
        with open(fresh_path, "rb") as fresh:
            regenerated = fresh.read()
    finally:
        os.unlink(fresh_path)
    with open(os.path.join(repo.root, PIO_HEADER), "rb") as committed:
        if committed.read() != regenerated:
            report.add(PIO_HEADER, f"differs from what pioasm writes for {PIO_PROGRAM}; regenerate it with "
                                   f"`{REGENERATE}`")
    return report.lines


def rule_keywords(repo):
    report = Report("keywords")
    text = repo.read(LIBRARY_HEADER)
    if text is None:
        report.add(LIBRARY_HEADER, "file is missing or is not text; the public methods are read from it")
        return report.lines
    lines = split_lines(text)
    start = next((i for i, line in enumerate(lines)
                  if line.startswith("class USBSnifferPIO") and not FORWARD_DECLARATION.fullmatch(line.rstrip())), None)
    if start is None:
        report.add(LIBRARY_HEADER, "there is no definition of class USBSnifferPIO to read the public methods from")
        return report.lines
    end = next((i for i in range(start + 1, len(lines)) if lines[i] == "};"), None)
    if end is None:  # reading on would take another class's members for this one's
        report.add(LIBRARY_HEADER, "class USBSnifferPIO is not closed by a line that is exactly '};'", start + 1)
        return report.lines

    methods = {}  # name -> first line that declares it
    access = "private"  # a class's members are private until a label says otherwise
    for index in range(start + 1, end):
        label = ACCESS_LABEL.match(lines[index])
        if label:
            access = label.group(1)
            continue
        declaration = METHOD.match(lines[index]) if access == "public" else None
        if declaration is None:
            continue
        name = declaration.group(1)
        # Constructors and operators are not highlighted as methods. The word test
        # also catches `operator bool()`, whose captured name is "bool".
        if name == "USBSnifferPIO" or re.search(r"\boperator\b", lines[index][:declaration.end()]):
            continue
        methods.setdefault(name, index + 1)

    keywords = repo.read(KEYWORDS)
    if keywords is None:
        report.add(KEYWORDS, "file is missing or is not text; the Arduino IDE highlights the library from it")
        return report.lines
    highlighted = set()
    for line in split_lines(keywords):
        fields = line.split("\t")
        if len(fields) >= 2 and fields[1].strip() == "KEYWORD2":
            highlighted.add(fields[0].strip())
    for name, number in methods.items():
        if name not in highlighted:
            report.add(LIBRARY_HEADER, f'public method {name} has no "{name}<TAB>KEYWORD2" line in keywords.txt; '
                                       "add one", number)
    return report.lines


# rule id -> (what it checks, the function). The order is the order the rules run in.
RULES = {
    "version": ("library.properties and library.json carry the same version and name", rule_version),
    "changelog": ("CHANGELOG.md is ordered, has the library's version, and its links are exact", rule_changelog),
    "tag": ("the tag being released is v<version>", rule_tag),
    "packaging": ("the package exports only its own files, and includes= names a header in src/", rule_packaging),
    "platformio": ("the README's PlatformIO block and CI use the arduino-pico core and one platform", rule_platformio),
    "emoji": ("no emoji or pictograph in text files (snapshots excepted)", rule_emoji),
    "badges": ("shields.io badges use style=flat-square (snapshots excepted)", rule_badges),
    "privacy": ("no e-mail address, token or private key in a text file, snapshots included", rule_privacy),
    "pioasm": ("src/usb_sniffer.pio.h is pioasm output, and with --pioasm what pioasm writes", rule_pioasm),
    "keywords": ("every public method of USBSnifferPIO has a KEYWORD2 line in keywords.txt", rule_keywords),
}


def tag_from_environment():
    ref = os.environ.get("GITHUB_REF", "")
    return ref[len("refs/tags/"):] if ref.startswith("refs/tags/") else None


def main(argv=None):
    default_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0], allow_abbrev=False)
    parser.add_argument("--root", default=default_root, help="the repository to check (default: this one)")
    parser.add_argument("--tag", help="the tag being released; default: GITHUB_REF when it names a tag")
    parser.add_argument("--pioasm", help="a pioasm executable: also compare the header with its output")
    parser.add_argument("--only", help="run only these rules, comma-separated")
    parser.add_argument("--list", action="store_true", help="print the rules and exit")
    args = parser.parse_args(argv)

    if args.list:
        for rule_id, (description, _) in RULES.items():
            print(f"{rule_id:<11} {description}")
        return 0
    wanted = [rule_id.strip() for rule_id in args.only.split(",")] if args.only is not None else list(RULES)
    unknown = [rule_id for rule_id in wanted if rule_id not in RULES]
    if unknown:
        print(f"check_repo: unknown rule {quote(unknown[0])}; --list names the rules", file=sys.stderr)
        return 2
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        print(f"check_repo: {root} is not a folder; pass the repository's folder to --root", file=sys.stderr)
        return 2
    if hasattr(sys.stdout, "reconfigure"):  # a file name that is not ASCII must not stop the report
        sys.stdout.reconfigure(errors="backslashreplace")

    selected = [rule_id for rule_id in RULES if rule_id in wanted]
    repo = Repo(root, args.tag if args.tag is not None else tag_from_environment(), args.pioasm)
    findings = []
    for rule_id in selected:
        findings += RULES[rule_id][1](repo)
    for finding in findings:
        print(finding)
    if findings:
        print(f"check_repo: {len(findings)} finding(s)")
        return 1
    print(f"check_repo: clean ({','.join(selected)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
