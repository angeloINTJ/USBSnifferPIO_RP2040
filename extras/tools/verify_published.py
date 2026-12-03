#!/usr/bin/env python3
"""Check that the Arduino Library Manager and PlatformIO serve exactly a tag's files.

WHY THIS EXISTS
---------------
Neither registry is published to by hand. Arduino's indexer and PlatformIO's
crawler each copy a pushed tag on their own schedule, and an index entry only
says that a version exists, not what is in it. A release is checked by its
effect: download what each registry serves for the version and compare it,
file by file, with `git archive <tag>`. This is the check that was done by hand
for v1.2.1 on 2026-11-25 and 2026-12-03.

What each registry is expected to drop from the tag:
  - Arduino: every path with a component that starts with "." (the indexer
    leaves dotfiles such as .github and .gitignore out of its zip).
  - PlatformIO: the entries of `export.exclude` in the tag's own library.json.
    v1.2.0 had none, and its package held the dotfiles too.

    extras/tools/verify_published.py v1.2.2                 # both registries
    extras/tools/verify_published.py --registry arduino v1.2.2

Exit status: 0 both match; 1 a registry serves different files; 2 the version
is not in a registry yet (Arduino took about 1.5 h for v1.2.1, PlatformIO's
crawler up to 24 h); 3 a registry could not be checked (network, or no `pio`).
"Not there yet" and "could not look" are different answers, and neither is a
pass.

Needs: git; network access to downloads.arduino.cc and the PlatformIO
registry; PlatformIO Core (`pio`) for the PlatformIO check, because the
registry serves packages only to it.

@license MIT License
"""
import argparse
import fnmatch
import gzip
import hashlib
import http.client
import io
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.error
import urllib.request
import zipfile
import zlib

ARDUINO_INDEX = "https://downloads.arduino.cc/libraries/library_index.json.gz"
PIO_API = "https://api.registry.platformio.org/v3/packages/{owner}/library/{name}"
# PlatformIO's crawler mirrors the libraries of Arduino's registry and took the
# owner name from the GitHub handle, lower-cased. AGENTS.md, "Releasing", says
# why the package must stay with the crawler.
PIO_OWNER = "angelointj"

OK, MISMATCH, ABSENT, ERROR = "ok", "mismatch", "absent", "error"

# Everything a download or an archive can raise when the network or the server
# misbehaves. A truncated answer is an http.client.HTTPException or, inside
# gzip, an EOFError or zlib.error, none of which is an OSError: uncaught, they
# ended the run with a traceback and exit 1, which means "the files differ".
FETCH_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError, EOFError, zlib.error,
                ValueError, zipfile.BadZipFile)


def git(repo, *args, binary=False):
    proc = subprocess.run(["git", "-C", repo, *args], capture_output=True, check=True)
    return proc.stdout if binary else proc.stdout.decode("utf-8")


def properties(text):
    out = {}
    for line in text.splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            out[key.strip()] = value.strip()
    return out


def read_tree(root):
    """Map of relative path -> bytes for every file under root."""
    files = {}
    for base, _dirs, names in os.walk(root):
        for name in names:
            path = os.path.join(base, name)
            rel = os.path.relpath(path, root).replace(os.sep, "/")
            with open(path, "rb") as f:
                files[rel] = f.read()
    return files


def tag_tree(repo, tag, dest):
    data = git(repo, "archive", "--format=tar", tag, binary=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        # The "data" filter exists from Python 3.12 (and 3.10.12, 3.11.4); the
        # archive is git's own output for a local tag, so older Pythons extract
        # it without one.
        if hasattr(tarfile, "data_filter"):
            tar.extractall(dest, filter="data")
        else:
            tar.extractall(dest)
    return read_tree(dest)


def compare(label, expected, served):
    """Findings, one line per file that is missing, extra or different."""
    findings = []
    for path in sorted(set(expected) - set(served)):
        findings.append(f"{label}: missing {path}")
    for path in sorted(set(served) - set(expected)):
        findings.append(f"{label}: not in the tag: {path}")
    for path in sorted(set(expected) & set(served)):
        if expected[path] != served[path]:
            findings.append(f"{label}: differs from the tag: {path}")
    return findings


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "USBSnifferPIO_RP2040-verify-published"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        return resp.read()


def check_arduino(name, version, expected):
    try:
        index = json.loads(gzip.decompress(fetch(ARDUINO_INDEX)))
    except FETCH_ERRORS as exc:
        return ERROR, [f"arduino: could not read the library index: {exc!r}"]
    entries = [lib for lib in index.get("libraries", []) if lib.get("name") == name and lib.get("version") == version]
    if not entries:
        return ABSENT, [f"arduino: {name} {version} is not in the library index yet"]
    entry = entries[0]
    try:
        archive = fetch(entry["url"])
    except FETCH_ERRORS as exc:
        return ERROR, [f"arduino: could not download {entry['url']}: {exc!r}"]
    findings = []
    if len(archive) != int(entry.get("size", -1)):
        findings.append(f"arduino: the zip is {len(archive)} bytes, the index says {entry.get('size')}")
    algo, _, digest = entry.get("checksum", "").partition(":")
    if algo != "SHA-256" or hashlib.sha256(archive).hexdigest() != digest.lower():
        findings.append("arduino: the zip's SHA-256 is not the one in the index")
    served = {}
    try:
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                # Every path sits under one folder, "<name>-<version>/".
                rel = info.filename.split("/", 1)[1] if "/" in info.filename else info.filename
                served[rel] = zf.read(info)
    except FETCH_ERRORS as exc:
        if findings:
            return MISMATCH, findings + [f"arduino: the zip does not open: {exc!r}"]
        return ERROR, [f"arduino: the zip does not open: {exc!r}"]
    want = {p: b for p, b in expected.items() if not any(part.startswith(".") for part in p.split("/"))}
    findings += compare("arduino", want, served)
    return (MISMATCH if findings else OK), findings or [f"arduino: {name} {version} matches the tag ({len(served)} files)"]


def excluded(path, patterns):
    for pattern in patterns:
        pattern = pattern.strip("/")
        if path == pattern or path.startswith(pattern + "/") or fnmatch.fnmatch(path, pattern):
            return True
    return False


def check_platformio(name, version, expected, manifest, owner):
    url = PIO_API.format(owner=owner, name=name)
    try:
        package = json.loads(fetch(url))
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return ABSENT, [f"platformio: no package {owner}/{name} in the registry"]
        return ERROR, [f"platformio: the registry answered {exc.code} for {url}"]
    except FETCH_ERRORS as exc:
        return ERROR, [f"platformio: could not read {url}: {exc!r}"]
    if version not in [v.get("name") for v in package.get("versions", [])]:
        return ABSENT, [f"platformio: {owner}/{name} has no version {version} yet"]
    pio = shutil.which("pio") or shutil.which("platformio")
    if not pio:
        return ERROR, ["platformio: `pio` is not on PATH; the registry serves packages only to PlatformIO Core"]
    storage = tempfile.mkdtemp(prefix="verify_pio_")
    try:
        proc = subprocess.run([pio, "pkg", "install", "--skip-dependencies", "--storage-dir", storage,
                               "--library", f"{owner}/{name}@{version}"], capture_output=True, text=True)
        if proc.returncode != 0:
            return ERROR, [f"platformio: pio pkg install failed: {proc.stdout.strip()[-300:]} {proc.stderr.strip()[-300:]}"]
        dirs = [d for d in os.listdir(storage) if os.path.isdir(os.path.join(storage, d))]
        if len(dirs) != 1:
            return ERROR, [f"platformio: expected one installed package in {storage}, found {dirs}"]
        served = read_tree(os.path.join(storage, dirs[0]))
        findings = []
        meta = json.loads(served.pop(".piopm", b"{}"))
        if meta.get("version") != version or meta.get("spec", {}).get("owner") != owner:
            findings.append(f"platformio: installed {meta.get('spec', {}).get('owner')}/{meta.get('name')} "
                            f"{meta.get('version')}, not {owner}/{name} {version}")
        patterns = (manifest.get("export") or {}).get("exclude") or []
        want = {p: b for p, b in expected.items() if not excluded(p, patterns)}
        findings += compare("platformio", want, served)
        return (MISMATCH if findings else OK), findings or [
            f"platformio: {owner}/{name} {version} matches the tag ({len(served)} files)"]
    finally:
        shutil.rmtree(storage, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tag", help="the release tag, e.g. v1.2.2")
    ap.add_argument("--registry", choices=("arduino", "platformio", "all"), default="all")
    ap.add_argument("--repo", default=os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
    ap.add_argument("--pio-owner", default=PIO_OWNER)
    ap.add_argument("--tree", help="compare against this folder instead of the tag's files (to test this script)")
    args = ap.parse_args()

    try:
        props = properties(git(args.repo, "show", f"{args.tag}:library.properties"))
        manifest = json.loads(git(args.repo, "show", f"{args.tag}:library.json"))
    except subprocess.CalledProcessError:
        print(f"verify_published: no tag {args.tag} with a library.properties and library.json in {args.repo}")
        return 3
    name, version = props.get("name"), props.get("version")
    if args.tag != f"v{version}":
        print(f"verify_published: tag {args.tag} holds version {version}; releases are tagged v<version>")
        return 3

    work = tempfile.mkdtemp(prefix="verify_tag_")
    try:
        expected = read_tree(args.tree) if args.tree else tag_tree(args.repo, args.tag, work)
        results = []
        checks = []
        if args.registry in ("arduino", "all"):
            checks.append(("arduino", lambda: check_arduino(name, version, expected)))
        if args.registry in ("platformio", "all"):
            checks.append(("platformio", lambda: check_platformio(name, version, expected, manifest, args.pio_owner)))
        for label, check in checks:
            # Anything not foreseen above is "could not check" (exit 3), never a
            # traceback, whose exit 1 would read as "the files differ".
            try:
                results.append(check())
            except Exception as exc:  # noqa: BLE001 - reported, not swallowed
                results.append((ERROR, [f"{label}: the check stopped on {exc!r}"]))
    finally:
        shutil.rmtree(work, ignore_errors=True)

    for _status, lines in results:
        for line in lines:
            print(line)
    statuses = [status for status, _ in results]
    if MISMATCH in statuses:
        code, verdict = 1, "a registry serves files that differ from the tag"
    elif ERROR in statuses:
        code, verdict = 3, "a registry could not be checked"
    elif ABSENT in statuses:
        code, verdict = 2, "not published everywhere yet"
    else:
        code, verdict = 0, "every registry checked serves the tag's files"
    print(f"verify_published: {verdict} ({args.tag})")
    return code


if __name__ == "__main__":
    sys.exit(main())
