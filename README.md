<!-- SPDX-License-Identifier: MIT -->
# z80-python

> **Lineage:** **z80-python** → z80-rust → z80-rust-fast (z80-python-fast, a Python speed fork) ·
> boards: sms-python, colecovision-python, megadrive-python, neogeo-python, system16-python,
> zxspectrum-python, galemu · fixes start here and flow down by merges ·
> [family charter](https://github.com/alewman/emulator-lineage/blob/main/docs/charter.md)

[![CI](https://github.com/alewman/z80-python/actions/workflows/ci.yml/badge.svg)](https://github.com/alewman/z80-python/actions/workflows/ci.yml)
[![Oracles](https://github.com/alewman/z80-python/actions/workflows/oracles.yml/badge.svg)](https://github.com/alewman/z80-python/actions/workflows/oracles.yml)

The Zilog Z80 is the 8-bit processor of the ZX Spectrum, the MSX computers, the Sega Master
System and arcade boards such as Pac-Man and Galaxian, and the sound processor of the Mega
Drive. This repository is that processor written in plain Python as a reference: each
instruction is one ordinary method that cites the manual page its rule comes from. It is the
specification the rest of this family's Z80 work is built from, so it is written to be read
and checked, not to be fast.

**Choose this repository** to learn how the Z80 works, to step through a Z80 program with a
debugger, or to build a machine in Python. For a Rust program, use
[z80-rust](https://github.com/alewman/z80-rust), the same core transcribed. It is a processor
only: memory, devices and timing between chips belong to the program that embeds it.

## What works, and what does not

**Works.** Every opcode, documented or not, with every flag (the two undocumented ones
included), the hidden registers emulator authors call WZ and Q, the refresh counter R, and the
length of each instruction in clock periods (T-states). Reset, the non-maskable interrupt, the
three maskable interrupt modes, the one-instruction delay after `EI`, and HALT are modelled
between instructions. Around the core sit a debugger, a disassembler, state capture, a trace
format and a kit for comparing a Z80 written in another language against this one.

**Not here.** A computer: no memory map, video, sound or CP/M. The `WAIT` and `BUSREQ` pins,
memory contention and anything finer than a whole instruction: `step()` returns a total, and a
separate table says where in the instruction each memory access falls. An interrupting device
may supply only an `RST` opcode in mode 0. Version 0.4.0 is on PyPI (2026-09-21); the `main`
branch adds that table, a hook (`read_m1=`) that shows a host the opcode fetches apart from
data reads, and three smaller changes, none released yet
([changelog](https://github.com/alewman/z80-python/blob/main/CHANGELOG.md)).

**Not known.** The order of an instruction's memory accesses was never captured from a real
chip here: it rests on two emulators' test sets agreeing. No hardware-captured answers exist in
this repository for interrupt sequences, for runs of `DD`/`FD` prefixes, or for which cycles
the `read_m1` hook reports; those rest on the manuals. The checks below have also missed a
bug: in September 2026 a random side-by-side run in a sibling project found that `EI; EI`
accepted an interrupt one instruction early, which every test set here had passed.

## A short example

```console
python -m pip install z80-python    # Python 3.11 or newer (CPython or PyPy), no dependencies
```

```python
from z80_python import Z80CPU

memory = bytearray(0x10000)
cpu = Z80CPU(memory.__getitem__, memory.__setitem__)  # read_byte, write_byte
memory[:3] = bytes((0x3E, 0x2A, 0x3C))  # LD A,2Ah; INC A
assert cpu.step() == 7  # one instruction; returns the T-states it took
assert cpu.step() == 4
assert cpu.a == 0x2B
```

The host owns the memory and passes it in as two functions; devices on the I/O bus come in the
same way as `read_port=` and `write_port=`. `step()` runs one instruction, or accepts one
reset or interrupt. Registers are plain attributes. (The import is `z80_python` because the
name `z80` on PyPI belongs to an unrelated project.) To work on the source instead:

```console
git clone https://github.com/alewman/z80-python && cd z80-python
python -m venv .venv && . .venv/bin/activate && python -m pip install -e '.[dev]'
python examples/minimal_z80_host.py    # prints A=0x2B; T-states=7+4
```

## How it is tested, and what each test proves

| Test | Its answers came from | Passing shows | It cannot show |
| --- | --- | --- | --- |
| raxoft z80test 1.2a: `z80full`, `z80memptr`, `z80ccf` | checksums recorded on a ZX Spectrum's Zilog NMOS Z80 | every flag and register result, WZ, and the Q rule of `SCF`/`CCF`, for the instructions it covers | T-states, access order, interrupts, R |
| ZEXDOC and ZEXALL (Frank Cringle, 1994) | checksums its source says were found on a real Z80 | long runs of register, flag and memory results agree, one checksum a group, 67 of 67 groups each | WZ, Q, R, I/O, T-states, interrupts; which case in a group failed |
| SingleStepTests z80: 1,000 cases for each of 1,604 opcode forms, 1,604,000 | another emulator (a port of ares), which generated them | this core and that emulator agree on registers, flags, WZ, Q, R, memory, I/O, T-states and the order of memory accesses | that either matches the chip; interrupts (each case is one instruction) |
| FUSE 1.6.0's Z80 tests, 1,356 cases | the FUSE emulator's own core | 1,350 agree; in four of the other six z80test decides against FUSE, in two only SingleStepTests does | anything about the chip |
| Interrupt scenarios against superzazu/z80, 10 | another Z80 core, written separately | 9 agree, T-states included; the tenth is a double-counted cycle in that core | that either matches the chip |
| This repository's own tests, `tests/test_readability.py` among them | the manuals, cited by page | prefix runs, the `read_m1` hook and the interrupt rules do what the manuals say; every handler cites its page | that the manuals were read correctly |

Results. Release 0.4.0 passed every row on CPython 3.14 and PyPy 7.3.20 (commit `f9cb279`,
2026-09-18). `main` has changed the core since (commit `71e886b`, 2026-12-12): GitHub's weekly
run passed SingleStepTests, z80test, FUSE and the interrupt scenarios on it on 2026-12-21, and
the quick loop gave 4,694 passed and 7 expected failures on 2026-12-22. ZEXDOC and ZEXALL were
not rerun on `main`; they take about 90 minutes each on CPython and are run by hand before a
release. Commands, counts and dates: [status](https://github.com/alewman/z80-python/blob/main/docs/status.md);
versions, hashes, limits: [validation](https://github.com/alewman/z80-python/blob/main/docs/validation.md).

```console
python -m pytest -q -m "not slow"         # the quick loop: seconds
python scripts/fetch_test_vectors.py      # SingleStepTests, about 580 MB
python scripts/fetch_z80test.py           # z80test
python scripts/fetch_fuse_tests.py        # FUSE's test files (GPL-2.0; fetched, never committed)
python scripts/fetch_interrupt_oracle.py  # superzazu/z80; needs git and a C compiler
python -m pytest -q                       # every case: minutes; PyPy is fastest
```

Continuous integration runs the quick loop and the lints on CPython 3.12, 3.13, 3.14 and PyPy
3.11 and FUSE on every push, and the larger test sets weekly; never ZEXDOC or ZEXALL.

## Where it sits in the family

This is one of a family of emulators that keeps three versions of each part. The Python one
(this) is the specification, where hardware behaviour is defined and corrected;
[z80-rust](https://github.com/alewman/z80-rust) transcribes it line by line and must match it
on every instruction; [z80-rust-fast](https://github.com/alewman/z80-rust-fast) makes that
faster without changing a result. A bug found in a Rust version is reported here, fixed here,
and carried down by merges. z80-rust follows commit `4eb77a6`. The family's Python machines
(Master System, Mega Drive, Neo Geo, ColecoVision and others, most not yet public) depend on
this core at a fixed commit; [galemu](https://github.com/alewman/galemu), a Galaxian board, is
where it began and uses release 0.3.0. The family's other cores, such as
[6502-python](https://github.com/alewman/6502-python), copy the shape set here.

## More to read

- [Start here](https://github.com/alewman/z80-python/blob/main/docs/start-here.md): registers,
  flags, how opcodes are laid out, prefixes, WZ, Q and R, and how a host embeds the core.
- [Validation](https://github.com/alewman/z80-python/blob/main/docs/validation.md),
  [status](https://github.com/alewman/z80-python/blob/main/docs/status.md) and
  [provenance](https://github.com/alewman/z80-python/blob/main/docs/provenance.md): what is
  checked, the current counts, where the code came from.
- [Scope, lifecycle and tooling](https://github.com/alewman/z80-python/blob/main/docs/scope-and-tooling.md):
  what the core owns and what a host owns, and the debugging tools (the earlier README, whole).
- The rest of [docs/](https://github.com/alewman/z80-python/tree/main/docs): comparing a core
  in another language with this one (conformance.md, trace-schema.md), the interrupt lifecycle,
  undocumented behaviour, CPU state, disassembly, debug sessions, trace comparison, API
  stability, AI-assisted development and the release notes. Links on this page are absolute
  because it is also shown on PyPI.

## Licence and credits

MIT; see [LICENSE](https://github.com/alewman/z80-python/blob/main/LICENSE). External
validation artifacts retain their own licenses and are not bundled in this distribution: the
test sets and the manuals are fetched by script (ZEXDOC and ZEXALL by hand) and never
committed.

The behaviour comes from Zilog's *Z80 CPU User Manual* (UM0080) and Sean Young's *The
Undocumented Z80 Documented* v0.91; the WZ and Q rules from raxoft's z80test and the
SingleStepTests file each handler names. The checks are z80test (raxoft, MIT), ZEXDOC and
ZEXALL (Frank Cringle, GPL-2.0: run as programs, never copied or redistributed),
SingleStepTests z80 (MIT, (c) 2024 SingleStepTests; its generator is a port of the ares Z80
core, ISC), FUSE 1.6.0's core tests (GPL-2.0: fetched and read as data) and superzazu/z80
(MIT). The access-timing table is derived from the SingleStepTests corpus. The project was
developed with extensive AI assistance; its claims rest on the tests above, not on review.
