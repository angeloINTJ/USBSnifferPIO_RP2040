## What this changes

Describe the change and why it is needed. Link the issue or discussion: #

## How it was tested

Paste the results (CONTRIBUTING.md, "Checks before a pull request"):

- [ ] `python3 extras/tools/check_repo.py` and `python3 extras/tools/test_check_repo.py`
- [ ] `make -C extras/host_test`
- [ ] `extras/tools/compile_all.sh` (no warning in this repository's files)
- [ ] For a change to capture or decoding: a bench run against Wireshark, with the numbers and the date, or a note that it was not run on hardware
- [ ] For a change that should not touch the firmware: `compile_all.sh` hashes equal before and after

## Checklist

- [ ] `CHANGELOG.md` has an entry under `[Unreleased]`
- [ ] README, `keywords.txt` and `docs/VERIFICATION.md` updated where the API or a measured number changed
- [ ] Comments and documents in English; every number quoted is measured and dated
