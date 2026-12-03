# CLAUDE.md

Read [`AGENTS.md`](AGENTS.md) first: it is the maintainer manual (the checks before a push, the generated PIO header, the decoder's hot loop, the bench, releasing). This file exists because Claude Code loads `CLAUDE.md` and not `AGENTS.md`; everything of substance lives there.

## Building and testing

```bash
python3 extras/tools/check_repo.py        # the repository gate
python3 extras/tools/test_check_repo.py   # its self-test
make -C extras/host_test                  # the decoder on the PC
extras/tools/compile_all.sh               # every sketch, no warnings allowed
```

The bench needs two boards and is in `extras/test_bench/`. Flash and run it only when the maintainer asks, and put the repository's firmware back afterwards.

## House style

- Comments say **why**, and carry the measurement that settled it, with its date.
- A comment or document that no longer matches the code is a defect.
- Public text (code, comments, README, CHANGELOG, commits, pull requests, discussions) is in English. It follows the Ângulo standard: sentence-case headings, no emoji as icon or status, no promise a number does not support.

## Working agreements

- Every change goes through a pull request, and the CI checks must pass.
- Tests first: say which test proves the change before writing it, and show the result. A refactor is proved by unchanged behaviour (`compile_all.sh` hashes equal before and after), a fix by a reproduction that fails before and passes after.
- Measure before claiming. A number in the README or CHANGELOG comes from `docs/VERIFICATION.md`, with its date. If a change was not run on hardware, say so.
- Never run `pio pkg publish` (AGENTS.md, "Releasing").
