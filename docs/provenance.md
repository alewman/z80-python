# Provenance

Where every part of z80-python came from, the licence of each source, and a
verdict, as audited on 2026-11-13 against `origin/main` `b62891b` (provenance
audit, wave 1). Verdicts: **clean** (our own work from facts or permissive
sources, cited), **cite** (clean, but a source must be named or a notice
kept), **rewrite** (derived from code we may not take), **unclear** (what
would settle it is stated).

No GPL or LGPL source was opened for this audit. `provenance_check.py`
(pcengine-python) was run against the one permissive code source the core
was informed by, the SingleStepTests z80 generator (MIT; its `.js` files
copied with a `.c` suffix so the tool would scan them): **no hits**, on both
`b62891b` and `65e7f08`.

## Extraction

This repository was extracted from the `src/z80/` instruction core in the
private/local Galemu development project at source commit
`535970e Record PyPy Z80 certification and benchmarks`. The extraction
carried only the CPU core, its focused tests, a minimal host example, the
benchmark harness, the ZEX validation adapter and the validation evidence. It
did not carry Galaxian ROMs, arcade hardware code, machine assets, or the
parent project's history. The import package was renamed from `z80` to
`z80_python` (the PyPI name `z80` is taken by an unrelated project). The
standalone repository must remain buildable and testable on its own. The
parent project's history is not public and was not audited.

## The core (`src/z80_python/`)

| Part | Where its behaviour came from | Source licence | Verdict |
| --- | --- | --- | --- |
| Instruction semantics, every handler (`_alu`, `_loads`, `_blocks`, `_control`, `_rotate`, `_io`, `_index*`, `_dispatch`) | Zilog UM0080 and Sean Young, *The Undocumented Z80 Documented* v0.91, cited per handler (enforced by `tests/test_readability.py`) | manual: Zilog copyright; Young: GNU FDL document | clean (facts from documents, cited) |
| WZ (MEMPTR) and Q rules | the z80memptr document and raxoft z80test (`z80memptr`, `z80ccf`, hardware-captured), and the SingleStepTests file named on each `WZ:`/`Q:` line | z80test MIT (Patrik Rak); SST MIT | clean |
| Flag rules first worked out from the SST generator (`tests/z80_test_vectors/generation/*.js`, read during the early opcode-group work, as the deleted `docs/z80-undocumented-behavior.md` records) | the generator, which its own comments call "a semi-port from Ares" | generator: MIT, (c) 2024 SingleStepTests; ares: ISC | **cite**, done 2026-12-02: the generator (MIT, notice kept) and its ares (ISC) lineage are named in NOTICE.md, README's License section and undocumented-behavior.md. provenance_check finds no shared code. |
| Flag tables (`_flags.py`: `SZXY`, `PARITY`, `SZXYP`) | computed at import from their definitions | n/a | clean |
| DAA (`_alu._op_daa`) | the rule in UM0080 p. 173 and Young 4.7, written as two tests | facts | clean |
| T-state counts | UM0080 / Young, checked against SST per-T-state traces | facts / MIT | clean |
| `timing.py` + `_access_timing.py` (generated table, 135 KB) | derived by `scripts/derive_access_timing.py` from the SST corpus's per-T-state pin samples | MIT | **cite**, done 2026-12-02: the generator writes `SPDX-License-Identifier: MIT` and, under it, "Derived from SingleStepTests/z80 (MIT, (c) 2024 SingleStepTests): notice in NOTICE.md" |
| Prefix runs (DD/FD) | Young 3.7, 6.1; FUSE's `ddfd00` case named as agreeing | Young FDL; FUSE GPL-2.0 (a test vector, not code) | clean |
| RESET clears I and R | UM0080 "RESET"; MAME 0.285 `z80.cpp` named as agreeing | MAME `z80.cpp` is BSD-3-Clause (Juergen Buchmueller; header checked) | clean (a fact; no code taken) |
| Opt-in CMOS `OUT (C),0` | Young 3.4 and documented CMOS behaviour | facts | clean |
| Debugger, disassembler, trace, conformance kit, console | own work | n/a | clean |

## Tests, validation and fixtures

| Part | Source | Licence | Verdict |
| --- | --- | --- | --- |
| `tests/test_*.py` recorded rows | the core's own earlier per-opcode tests, checked against SST | own / MIT | clean |
| `tests/test_prefix_sequences.py::test_fuse_ddfd00_case` | one FUSE vector (`DD FD 00 00` from a zeroed CPU: 16 T-states, PC 4, R 4), restated as a fact; Young 3.7 says the same | FUSE tests GPL-2.0 | clean (four input bytes and three counts are a fact about the chip as FUSE models it, also documented by Young). Prefer Young as the stated source. |
| SingleStepTests z80 corpus | fetched by `scripts/fetch_test_vectors.py`, pinned `ebe1875`, not bundled | MIT | clean |
| raxoft z80test 1.2a | fetched by `scripts/fetch_z80test.py`, not bundled | MIT | clean |
| ZEXDOC / ZEXALL | fetched by hand, not bundled; `examples/conformance/zex/` ships only manifests and SHA-256 sums of checkpoints, deliberately, because a checkpoint holds the GPL-2.0 program | GPL-2.0 (Frank Cringle) | clean |
| FUSE 1.6.0 `z80/tests` | fetched by `scripts/fetch_fuse_tests.py`; see History for the 11 commits that carried it | GPL-2.0 | clean today |
| `validation/fuse_runner.py` | reads FUSE's file format; its docstring says the harness conventions (DE AD BE EF fill, port reads return the high byte) "are those of FUSE's `coretest.c`" | FUSE GPL-2.0 (data and README prose: facts only) | **clean**, settled 2026-12-02. The old module (whose provenance was unclear: whether `coretest.c` was opened is not recorded) was moved aside and rewritten from [fuse-test-format.md](fuse-test-format.md), a description in words of the two files' format taken from FUSE 1.6.0's `z80/tests/README` and from checks on the data. Its conventions are not in that README; they are checked against the expected file's own events: all 38 port reads return the port's high byte, and none of the 4,550 memory reads touches memory the case did not set, so the fill (`DE AD BE EF`, the value validation.md has always named) changes no result. The rewrite was done by an agent that opened only the format page, the core, the test that consumes the runner and the data files, never the old module, git history or any FUSE code; `coretest.c` was not opened by anyone for this. Not in the wheel; it is in the sdist. |
| `validation/interrupt_oracle_wrapper.c`, `interrupt_crosscheck.py` | drives superzazu/z80 through its public API (fetched, not bundled) | MIT (Nicolas Allemand) | clean |
| `examples/conformance/*.json(l)` | the core's own traces | own | clean |

## Documents

- `docs/validation.md` lines 33 and 251 attribute the words "a semi-port from
  Ares" to the corpus's README. They are in `generation/z80_opcodes.js`; the
  README says "created by translating Ares' Z80 core". Correct the
  attribution (document error).
- `docs/validation.md` quotes `zexall.z80`'s header ("found empirically on a
  real Z80"): a short attributed quote from a GPL-2.0 test program's prose,
  not code. Clean; paraphrase if quotes from GPL files are to be avoided
  altogether.
- `README.md` ("External validation artifacts retain their own licenses and
  are not bundled") is true of every release and of `main`, but was false for
  commits `e0620a9`..`b99c5a4^` (below).

## History (public: `alewman/z80-python`)

**Rewritten 2026-11-19** (Aubrey's ruling, "rewrite the public histories too"):
`git filter-repo` removed `validation/fuse_data/` and the hand-off brief of
item 3 from every commit and mapped the author name of item 2 to `alewman`.
Commits that touched only those files are gone; every other hash changed. The
tip trees are unchanged (old `main` `b62891b` and new `main` share tree
`d13c6a2`). The hashes below are the **pre-rewrite** ones, as audited; the
pre-rewrite history is kept offline as the record of what was removed. 0.4.1
re-releases 0.4.0's code without the brief.

1. **FUSE GPL-2.0 test data committed.** `e0620a9` (2026-09-07, "Conformance
   kit: checkpoints for long runs, ...", an unrelated commit) added
   `validation/fuse_data/COPYING` (GPL-2.0 text), `tests.in` (161,511 bytes)
   and `tests.expected` (323,000 bytes); `b99c5a4` (2026-09-18) removed them.
   They are in the trees of the 11 commits from `e0620a9` to `b99c5a4`'s
   parent, and in the history of every later commit: `main`, tags `v0.4.0-rc1` (`dadff4d`) and `v0.4.0`
   (`500608c`), and the remote branches `access-timing`, `cmos-out-c-zero`,
   `docs-bus-transaction-claim`, `ei-delay-chain`, `fix-ex-sp-bus-order`,
   `kit-checkpoints`, `polish-0.4.0`, `release-0.4.0-readme`,
   `release-0.4.0-verified`, `retire-polish-brief`. No tag's own tree holds
   them, and no PyPI file does (checked: every sdist and wheel, 0.1.0 to
   0.4.0). The data travelled with its COPYING, so GPL-2.0's terms for the
   data itself were met; the issue is GPL files in an MIT repository's
   history. A rewrite would drop `validation/fuse_data/` from those commits
   (`git filter-repo --path validation/fuse_data --invert-paths`), changing
   every hash from `e0620a9` on, including the certified `b1720b6`, the
   tagged `500608c`, and the pins other repos use (`b62891b` in z80-rust,
   z80-rust-fast, z80-python-fast, megadrive-rust-fast; `465d30d` in
   z80-python-fast's CI).
2. **Author name.** 33 commits are authored with the owner's full name
   (`e018d78`, 2026-09-05, to `65e7f08`, 2026-09-23); the rest are
   `alewman`. No `.mailmap`. They are in `main` and tags `v0.4.0-rc1`,
   `v0.4.0`. Four commit messages name Aubrey (`5bf29ee`, `651b7bf`,
   `5848249`, `1344ecc`).
3. **Name in a published file.** The 0.4.0 polish brief under `docs/` (added `5bf29ee`,
   edited `dadff4d`, `651b7bf`, `5848249`, removed `3b99354`) names Aubrey 8
   times and holds `/data/emu` paths. It is in tag `v0.4.0`'s tree, so it is
   in the **PyPI sdist `z80_python-0.4.0.tar.gz`** and the identical GitHub
   release v0.4.0 asset. PyPI files are immutable: only a yank or a new
   release (0.4.1) without it changes what new installs see. The wheels and
   sdists 0.1.0-0.3.0 (and GitHub's 0.2.0 assets) carry neither the name nor
   GPL text.
4. Nothing else: no file ever committed came from a GPL/LGPL program apart
   from item 1, and no removed source line cites one.

## Owed items, settled 2026-12-02 (branch `provenance-owed`)

- SingleStepTests generator (MIT notice) and its ares (ISC) lineage: NOTICE.md,
  README's License section, undocumented-behavior.md.
- `_access_timing.py` header: "MIT, (c) 2024 SingleStepTests", written by its
  generator so `--check` keeps it.
- `docs/validation.md`: the "semi-port" words are attributed to
  `generation/z80_opcodes.js`, and the README's own words quoted beside them.
- `validation/fuse_runner.py`: rewritten from a format description (above).
- SPDX headers: every code file (Python, the C wrapper, the CI workflows) has
  `SPDX-License-Identifier: MIT` within its first lines. Not headed, as data or
  markers: `py.typed`, `.gitignore`, the `SHA256SUMS.*` files.

Still open: the FUSE test data is fetched transiently into
`validation/fuse_data/` by `scripts/fetch_fuse_tests.py` (gitignored, never
committed) until an emu-tools-gpl `fuse-tests` tool provides it, after which
the runner reads that tool's output.
