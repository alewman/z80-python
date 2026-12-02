# SPDX-License-Identifier: MIT
"""Headless runner for FUSE's Z80 core test set (``tests.in`` / ``tests.expected``).

Written on 2026-12-02 from docs/fuse-test-format.md, a description in words of the
two data files' format, without FUSE's code (its ``coretest.c`` harness or its Z80
core) open. The machine the numbers assume is not stated in FUSE's README; the
format page checks it against the expected file's own events (its DATA facts): a
port read returns the high byte of the port address, and no case reads memory it
did not set, so the fill of unset memory (``DE AD BE EF`` here) changes no result.

Each case runs on a fresh machine: flat 64 KiB of memory filled with that pattern,
the case's bytes stored over it, port writes discarded. Whole instructions run
until at least the case's T-state count has elapsed. The comparison covers the
thirteen register pairs (MEMPTR is this core's WZ), I, R, IFF1, IFF2, IM, the
halted flag, the final T-state total and every byte the expected file lists. Bus
events are parsed and kept but not compared (see the format page's last section).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from z80_python.cpu import Z80CPU, CPUState

__all__ = [
    "REGISTER_NAMES",
    "FuseCase",
    "FuseExpected",
    "load_suite",
    "parse_tests_expected",
    "parse_tests_in",
    "run_case",
]

# The thirteen 16-bit values of the register line, in file order (DOC).
REGISTER_NAMES = (
    "AF",
    "BC",
    "DE",
    "HL",
    "AF'",
    "BC'",
    "DE'",
    "HL'",
    "IX",
    "IY",
    "SP",
    "PC",
    "MEMPTR",
)

# Memory not set by a case holds this pattern, by address mod 4. No case reads such
# memory (DATA), so the choice changes no result.
_FILL_PATTERN = bytes((0xDE, 0xAD, 0xBE, 0xEF))

_END = "-1"
_EVENT_TYPES = frozenset(("MR", "MW", "MC", "PR", "PW", "PC"))
_CONTENTION_TYPES = frozenset(("MC", "PC"))


@dataclass(frozen=True)
class MemoryBlock:
    """Bytes stored at ``address`` and the addresses after it."""

    address: int
    data: bytes


@dataclass(frozen=True)
class FuseEvent:
    """One bus event of an expected result: time, type, address or port, byte."""

    time: int
    kind: str
    address: int
    value: int | None  # None for the contention types, MC and PC


@dataclass(frozen=True)
class MachineState:
    """The register line and the seven-value line shared by both files."""

    registers: tuple[int, ...]  # thirteen values, in REGISTER_NAMES order
    i: int
    r: int
    iff1: int
    iff2: int
    im: int
    halted: int
    t_states: int  # tests.in: the count to run; tests.expected: the count run


@dataclass(frozen=True)
class FuseCase:
    """One case of ``tests.in``: the machine before the run."""

    name: str
    state: MachineState
    memory: tuple[MemoryBlock, ...]


@dataclass(frozen=True)
class FuseExpected:
    """One result of ``tests.expected``: the machine after the run, and its events."""

    name: str
    events: tuple[FuseEvent, ...]
    state: MachineState
    memory: tuple[MemoryBlock, ...]


def _parse_registers(line: str) -> tuple[int, ...]:
    fields = line.split()
    if len(fields) != len(REGISTER_NAMES):
        raise ValueError(f"expected {len(REGISTER_NAMES)} register values, got {line!r}")
    return tuple(int(field, 16) for field in fields)


def _parse_state(register_line: str, state_line: str) -> MachineState:
    fields = state_line.split()
    if len(fields) != 7:
        raise ValueError(f"expected seven values (I R IFF1 IFF2 IM halted T), got {state_line!r}")
    i, r = (int(field, 16) for field in fields[:2])
    iff1, iff2, im, halted, t_states = (int(field, 10) for field in fields[2:])
    return MachineState(_parse_registers(register_line), i, r, iff1, iff2, im, halted, t_states)


def _parse_memory_line(line: str) -> MemoryBlock:
    fields = line.split()
    if len(fields) < 2 or fields[-1] != _END:
        raise ValueError(f"a memory line is an address, bytes, then -1: {line!r}")
    return MemoryBlock(int(fields[0], 16), bytes(int(field, 16) for field in fields[1:-1]))


def _parse_event(line: str) -> FuseEvent:
    fields = line.split()
    if len(fields) < 3 or fields[1] not in _EVENT_TYPES:
        raise ValueError(f"unrecognised event line: {line!r}")
    time, kind, address = int(fields[0], 10), fields[1], int(fields[2], 16)
    expected_fields = 3 if kind in _CONTENTION_TYPES else 4
    if len(fields) != expected_fields:
        raise ValueError(f"event {kind} takes {expected_fields} fields: {line!r}")
    value = int(fields[3], 16) if expected_fields == 4 else None
    return FuseEvent(time, kind, address, value)


def parse_tests_in(text: str) -> list[FuseCase]:
    """Parse the text of ``tests.in`` into its cases, in file order."""
    lines = iter(text.splitlines())
    cases: list[FuseCase] = []
    for line in lines:
        name = line.strip()
        if not name:
            continue  # blank lines may come between cases
        try:
            register_line = next(lines)
            state_line = next(lines)
            memory: list[MemoryBlock] = []
            while (memory_line := next(lines)).strip() != _END:
                memory.append(_parse_memory_line(memory_line))
        except StopIteration:
            raise ValueError(f"tests.in ends inside case {name!r}") from None
        cases.append(FuseCase(name, _parse_state(register_line, state_line), tuple(memory)))
    return cases


def _split_results(text: str) -> list[list[str]]:
    """Split ``tests.expected`` into results, each a run of non-blank lines."""
    results: list[list[str]] = []
    current: list[str] = []
    for line in text.splitlines():
        if line.strip():
            current.append(line)
        elif current:
            results.append(current)
            current = []
    if current:
        results.append(current)
    return results


def parse_tests_expected(text: str) -> dict[str, FuseExpected]:
    """Parse the text of ``tests.expected`` into its results, keyed by case name."""
    expected: dict[str, FuseExpected] = {}
    for result in _split_results(text):
        name = result[0].strip()
        rest = result[1:]
        # Event lines, and only they, begin with a space (DATA).
        event_count = 0
        while event_count < len(rest) and rest[event_count].startswith(" "):
            event_count += 1
        events = tuple(_parse_event(line) for line in rest[:event_count])
        rest = rest[event_count:]
        if len(rest) < 2:
            raise ValueError(f"tests.expected result {name!r} lacks its register lines")
        state = _parse_state(rest[0], rest[1])
        memory = tuple(_parse_memory_line(line) for line in rest[2:])
        if name in expected:
            raise ValueError(f"tests.expected lists {name!r} twice")
        expected[name] = FuseExpected(name, events, state, memory)
    return expected


def load_suite(directory: Path | str) -> list[tuple[FuseCase, FuseExpected]]:
    """Read ``tests.in`` and ``tests.expected`` from ``directory``, paired by case name.

    The pairs follow ``tests.in`` order. A case with no result raises ``ValueError``.
    """
    directory = Path(directory)
    cases = parse_tests_in((directory / "tests.in").read_text(encoding="utf-8"))
    results = parse_tests_expected((directory / "tests.expected").read_text(encoding="utf-8"))
    missing = [case.name for case in cases if case.name not in results]
    if missing:
        raise ValueError(f"tests.expected lacks {len(missing)} case(s), first {missing[0]!r}")
    return [(case, results[case.name]) for case in cases]


def _fresh_memory(blocks: tuple[MemoryBlock, ...]) -> bytearray:
    memory = bytearray(_FILL_PATTERN * (0x10000 // len(_FILL_PATTERN)))
    for block in blocks:
        for offset, value in enumerate(block.data):
            memory[(block.address + offset) & 0xFFFF] = value
    return memory


def _read_port(port: int) -> int:
    """A port read returns the port address's high byte (DATA)."""
    return (port >> 8) & 0xFF


def _cpu_state(state: MachineState) -> CPUState:
    af, bc, de, hl, af_alt, bc_alt, de_alt, hl_alt, ix, iy, sp, pc, memptr = state.registers
    return CPUState(
        a=af >> 8,
        f=af & 0xFF,
        b=bc >> 8,
        c=bc & 0xFF,
        d=de >> 8,
        e=de & 0xFF,
        h=hl >> 8,
        l=hl & 0xFF,
        ix=ix,
        iy=iy,
        sp=sp,
        pc=pc,
        wz=memptr,
        i=state.i,
        r=state.r,
        iff1=bool(state.iff1),
        iff2=bool(state.iff2),
        im=state.im,
        af_alt=af_alt,
        bc_alt=bc_alt,
        de_alt=de_alt,
        hl_alt=hl_alt,
        halted=bool(state.halted),
    )


def _registers(state: CPUState) -> tuple[int, ...]:
    return (
        (state.a << 8) | state.f,
        (state.b << 8) | state.c,
        (state.d << 8) | state.e,
        (state.h << 8) | state.l,
        state.af_alt,
        state.bc_alt,
        state.de_alt,
        state.hl_alt,
        state.ix,
        state.iy,
        state.sp,
        state.pc,
        state.wz,
    )


def run_case(case: FuseCase, expected: FuseExpected) -> list[str]:
    """Run ``case`` on a fresh machine and list how it differs from ``expected``.

    An empty list means the case passes.
    """
    memory = _fresh_memory(case.memory)
    cpu = Z80CPU(memory.__getitem__, memory.__setitem__, read_port=_read_port)
    cpu.restore_state(_cpu_state(case.state))

    # Whole instructions until at least the requested count has elapsed (DOC).
    t_states = 0
    while t_states < case.state.t_states:
        t_states += cpu.step()

    final = cpu.capture_state()
    want = expected.state
    differences: list[str] = []
    for name, got, wanted in zip(REGISTER_NAMES, _registers(final), want.registers, strict=True):
        if got != wanted:
            differences.append(f"{name} {got:04x}, expected {wanted:04x}")
    for name, got, wanted, width in (
        ("I", final.i, want.i, 2),
        ("R", final.r, want.r, 2),
        ("IFF1", int(final.iff1), want.iff1, 1),
        ("IFF2", int(final.iff2), want.iff2, 1),
        ("IM", final.im, want.im, 1),
        ("halted", int(final.halted), want.halted, 1),
    ):
        if got != wanted:
            differences.append(f"{name} {got:0{width}x}, expected {wanted:0{width}x}")
    if t_states != want.t_states:
        differences.append(f"T-states {t_states}, expected {want.t_states}")
    for block in expected.memory:
        for offset, wanted in enumerate(block.data):
            address = (block.address + offset) & 0xFFFF
            if memory[address] != wanted:
                differences.append(
                    f"memory {address:04x} = {memory[address]:02x}, expected {wanted:02x}"
                )
    return differences
