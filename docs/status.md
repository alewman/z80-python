<!-- SPDX-License-Identifier: MIT -->
# Status

Written 2026-12-22 against `main` at `71e886b` (2026-12-12). Every row names the commit it was
run on and the date. [validation.md](validation.md) says what each check compares and cannot
see; this page says what was run, when, and what is waiting.

Release 0.4.0 (tag `v0.4.0`, 2026-09-21) is the newest on PyPI. `main` is ahead of it by five
changes to the core, listed under "Unreleased" in [CHANGELOG.md](../CHANGELOG.md): the
`read_m1` hook, the access-timing table, the opt-in CMOS `OUT (C),0`, `EI` re-arming its delay,
and RESET clearing I and R.

## Checks

"Where its answers came from" uses the words of validation.md's "Oracle tiers".

| Check | Command | Result | Commit | Date | Run by |
| --- | --- | --- | --- | --- | --- |
| Quick loop, nothing fetched | `python -m pytest -q -m "not slow"` | 3,317 passed, 29 skipped, 8 deselected | `71e886b` | 2026-12-22 | by hand, CPython 3.14.4 |
| Quick loop, test sets fetched | the same | 4,694 passed, 7 expected failures, 1,611 deselected | `71e886b` | 2026-12-22 | by hand, CPython 3.14.4 |
| Lints | `python -m ruff check .`; `python -m ruff format --check .` | pass; 94 files already formatted | `71e886b` | 2026-12-22 | by hand |
| Example host | `python examples/minimal_z80_host.py` | `A=0x2B; T-states=7+4` | `71e886b` | 2026-12-22 | by hand |
| FUSE 1.6.0 (emulator-derived) | `python -m pytest -q tests/test_fuse_suite.py` | 1,351 passed, 6 expected failures (1,350 of 1,356 cases agree; one more test checks the set has its pinned size) | `71e886b` | 2026-12-22 | by hand |
| Interrupt scenarios against superzazu/z80 (emulator-derived) | `python -m pytest -q -rx tests/test_interrupt_crosscheck.py` | 9 passed, 1 expected failure | `71e886b` | 2026-12-22 | by hand |
| SingleStepTests, 1,604 files, 1,604,000 cases (emulator-derived) | `python -m pytest tests/test_z80.py -q` | workflow succeeded | `71e886b` | 2026-12-21 | GitHub's weekly Oracles workflow, CPython 3.12 |
| z80test `z80full`, `z80ccf`, `z80memptr` (hardware-captured) | `python -m pytest tests/test_z80test_suite.py -q` | workflow succeeded | `71e886b` | 2026-12-21 | the same workflow |
| ZEXDOC and ZEXALL (hardware-captured) | `Z80_PYTHON_ZEX_DIR=<directory> python -m pytest -q tests/test_zex_integration.py` | 67 of 67 groups `OK` each | `f9cb279` | 2026-09-18 | by hand, CPython 3.14.4 and PyPy 7.3.20 |
| Everything above, both interpreters | validation.md, "Certification record" | all passed | `f9cb279` | 2026-09-18 | by hand |

The Oracles workflow also succeeded on `71e886b` on 2026-12-14, and on `b59c80b` (the commit
before the `read_m1` merge) on 2026-11-30 and 2026-12-07. The workflow's logs hold the counts;
this page records only that it succeeded.

The two quick-loop rows differ because a test whose files have not been fetched is skipped
(FUSE, the interrupt scenarios, the tests that read a few SingleStepTests files).

## What has not been rerun, and what that leaves open

- **ZEXDOC and ZEXALL were not run on `main` as it stands.** The last run on a commit of `main`
  is the 0.4.0 certification (`f9cb279`). They were run once more on 2026-11-12, on the
  `read_m1` branch before it was rebased onto `main` (its record is in
  [issues/0001-m1-cycle-signal.md](issues/0001-m1-cycle-signal.md)); that tree had the hook but
  not the `EI` change or the access table. Both programs passed there, on both interpreters.
  No ZEX run includes the `EI` change, the RESET change and the hook together. Neither program
  can see interrupts (validation.md), and the hook is off unless a host passes one, so a
  difference is not expected; it has not been measured. A release should rerun them.
- **PyPy has no recorded full run on `main` since `2f334ef`** (2026-09-24: 6,278 passed, 2
  skipped, 7 expected failures, PyPy 7.3.20, from that commit's message). CI runs the quick
  loop on PyPy 3.11 on every push; the weekly workflow uses CPython only.
- **Speed was last compared on a quiet enough machine at 0.4.0** (validation.md, "Speed").
  The `read_m1` comparison of 2026-11-12 could not separate the change from noise (issue 0001).
- No check here has faults put into the core on purpose to show the checks can fail. What is
  known about their reach comes from real bugs: the order of the two writes of `EX (SP),HL` was
  wrong while every state-comparing test passed, and only the bus comparison saw it; the
  `EI; EI` bug passed every test set and was found by a random side-by-side run in
  z80-python-fast.

## Upstream and downstream

Nothing is upstream: this is where Z80 behaviour is defined. Read from each dependent's
manifest on 2026-12-22:

| Dependent | Depends on | Note |
| --- | --- | --- |
| z80-rust (and z80-rust-fast by merging it) | `4eb77a6` | the `read_m1` merge; `71e886b` adds only a README change |
| sms-python, megadrive-python, neogeo-python, system16-python | `b59c80b` | before the `read_m1` hook |
| colecovision-python | `5434349` | the `read_m1` branch's tip, an ancestor of `4eb77a6` |
| zxspectrum-python | `4993e7a` | the branch `internal-cycles`, not on `main` (below) |
| galemu | release 0.3.0 from PyPI | |

## Branches not on `main`

| Branch | Commits ahead of `main`'s history | Holds |
| --- | --- | --- |
| `provenance-owed` (includes `provenance-audit`) | 2, from `b59c80b` | the provenance audit of 2026-11-13 and its settled items: a full `docs/provenance.md`, `NOTICE.md`, SPDX headers on every code file, a FUSE runner rewritten from a description of the file format, `docs/fuse-test-format.md` |
| `spdx-headers` | 1, from `b59c80b` | SPDX headers alone (also in `provenance-owed`) |
| `internal-cycles` | 1, from `b59c80b` | every T-state of a step with its address (`bus_timing` and related functions); zxspectrum-python depends on it |
| `retire-polish-brief` | 1 | `scripts/fetch_reference_docs.py` sends a descriptive User-Agent and pauses between requests (`a61848e`, 2026-12-07) |

Until `provenance-owed` is merged, `main`'s [provenance.md](provenance.md) is only the note on
how the repository was extracted, most files on `main` have no SPDX header, and the README's
credits name sources that `NOTICE.md` (on that branch) records in full.

## Commit names

The repository's history was rewritten on 2026-11-19: a hand-off brief and a copy of FUSE's
GPL-2.0 test files (which are fetched by script, not kept) were removed from every commit, and
every commit after them got a new name. Records written before that date use the old names.
validation.md, "Commit names", has the table of old and new for every commit those records
cite, and what was compared to pair them.

## Owed

- Merge `provenance-owed`, then reconcile it with this page, the README's credits and
  validation.md's FUSE section.
- Decide `internal-cycles`: merge it, or say in zxspectrum-python that it follows a branch.
- Rerun ZEXDOC and ZEXALL on `main` before the next release, on both interpreters.
- The next release note should say which README links point at the tag and which at `main`
  (the README is also the PyPI page, so its links are absolute).
