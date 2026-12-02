<!-- SPDX-License-Identifier: MIT -->
# FUSE's Z80 test files, described in words

`validation/fuse_runner.py` reads FUSE 1.6.0's Z80 core test set
(`z80/tests/tests.in` and `z80/tests/tests.expected`, GPL-2.0, fetched by
`scripts/fetch_fuse_tests.py`, never committed). This page describes those two
files and the machine their numbers assume, in our own words, so the runner can
be written from facts about a data format alone. The runner was rewritten from
this page on 2026-12-02; FUSE's code (its `coretest.c` harness and its Z80 core)
was not opened for this page or for the runner.

Where each fact comes from:

- **DOC**: FUSE 1.6.0's `z80/tests/README`, a prose description of the two
  file formats (read from the release tarball, SHA-256 `3a8fedf2…047096`, and
  restated here, not copied).
- **DATA**: a check run on the two data files themselves (1,356 cases),
  stated with its count.

## Numbers

Register pairs are four hex digits. `I` and `R` are two hex digits (DATA:
values such as `1e 17` and `d7 f3` occur). IFF1, IFF2, IM and the halted flag
are single decimal digits. The T-state count is decimal (DOC). Memory addresses
are four hex digits and memory bytes two hex digits (DOC, by example).

## `tests.in`: the machine before

A file is a series of cases. Blank lines may come between cases (DOC). Each case is:

1. A line holding the case's name (DOC calls it an arbitrary description; in
   1.6.0 it is a short identifier such as `00`, `ddfd00` or `edb2_1`, unique in
   the file).
2. A line of thirteen 16-bit values: AF BC DE HL AF' BC' DE' HL' IX IY SP PC
   MEMPTR (DOC). MEMPTR is the internal register this core calls WZ.
3. A line of seven values: I, R, IFF1, IFF2, IM, halted (whether the CPU starts
   halted), and the number of T-states to run (DOC).
4. Zero or more memory lines, each a start address, then bytes to store at
   that address and the ones after it, ending in `-1` (DOC: `1234 56 78 9a -1`
   puts 0x56 at 0x1234, 0x78 at 0x1235, 0x9a at 0x1236).
5. A line holding only `-1`, which ends the case (DOC).

## `tests.expected`: the machine after

A file is a series of results, one per case, each ending at a blank line. Each is:

1. The case's name, as in `tests.in` (DOC).
2. Zero or more event lines (DOC). Each begins with spaces (DATA: the time is
   right-aligned; every event line in the file starts with a space, and no
   other line does), then: the time the event happens, its type, an address
   or port, and the byte read or written. The types are `MR` memory read, `MW`
   memory write, `MC` memory contention, `PR` port read, `PW` port write and
   `PC` port contention; the contention types carry no byte (DOC).
3. The thirteen-value register line, as in `tests.in` (DOC).
4. The seven-value line, in the same field order as in `tests.in` (I R IFF1
   IFF2 IM halted T-states), except that the last value is now
   the time at which the run ended (DOC).
5. Zero or more memory lines in the `tests.in` form, listing the bytes that
   differ from the starting memory (DOC). There is no lone `-1` here: the blank
   line ends the result (DATA: no line in the file is a lone `-1`).

## The machine the numbers assume

These are not stated in FUSE's README. The expected events record the value
of every read, so they can be checked against the data:

- **A port read returns the high byte of the 16-bit port address** (DATA: all
  38 `PR` events read exactly the port's high byte).
- **Memory the case does not set is never read** (DATA: every one of the
  4,550 `MR` events reads a byte the case set or wrote earlier in the run; none
  reads anything else). So the value unset memory holds cannot change any
  result. The runner fills it with the repeating pattern `DE AD BE EF`
  (address `a` holds `DE`, `AD`, `BE` or `EF` as `a mod 4` is 0, 1, 2 or 3),
  the fill this project's validation record has named since the runner was
  first added; any other fill would give the same results (checked
  2026-12-02: changing one byte of the pattern changes no verdict).
- **Writes to ports go nowhere** (nothing in the files reads a written port
  back).
- **State the files do not carry starts cleared** (the runner's choice, marked
  provisional: Q, the EI delay and pending interrupts are zero or none; the
  halted flag of the seven-value line decides whether the CPU starts halted).
  Memory-line addresses wrap at 16 bits.
- **Whole instructions run until at least the requested T-states have
  elapsed** (DOC: "the number actually executed may be higher, as the final
  instruction is allowed to complete"); the final time in the expected file is
  the total actually run. A halted CPU keeps executing its halt cycle.

## What the runner compares, and what it does not

It compares the thirteen registers, I, R, IFF1, IFF2, IM, the halted flag, the
final time, and every byte listed in the expected memory lines. It parses the
events and does not compare them: memory-access order is certified against
SingleStepTests' per-T-state pin traces (a hardware-corrected oracle), so this
emulator-derived one adds nothing to that claim, and the contention timing the
events also carry is not modelled by this core.
