# SPDX-License-Identifier: MIT
"""z80_python.timing's bus timing: every T-state of a step, placed, with its address source.

Fast tests: the bus table agrees with the access table it extends, every step's
cycles tile it, the interrupt, NMI and halted steps are the core's (lengths,
and the reads and writes it makes, at the sources' addresses), next_step_kind
predicts step(), and the whole table is compared with the ZX Spectrum FAQ's and
the Sinclair Wiki's contention breakdowns, every difference recorded below. The
slow test re-derives the bus table from the SingleStepTests corpus.
"""

from __future__ import annotations

import importlib.util
from collections import Counter
from pathlib import Path

import pytest
from conftest import MemoryCPU
from contention_breakdowns import rows

from z80_python import Z80CPU
from z80_python._access_timing import TABLE
from z80_python._bus_timing import CYCLES
from z80_python.timing import (
    BusCycle,
    BusTiming,
    bus_timing,
    halt_timing,
    instruction_timing,
    interrupt_timing,
    next_step_timing,
    nmi_timing,
)

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests" / "z80_test_vectors" / "v1"
SOURCES = {
    "pc", "pc+1", "pc+2", "pc+3", "hl", "de", "bc", "b-1:c", "sp-2", "sp-1", "sp", "sp+1",
    "ix+d", "iy+d", "nn", "nn+1", "a:n", "ir",
}  # fmt: skip


def _data(key: tuple[int, ...]) -> list[int]:
    """Bytes that decode to ``key``: the displacement of DD/FD CB is 0."""
    return [key[0], key[1], 0, key[2]] if len(key) == 3 else [*key, 0, 0]


def _every_instruction() -> list[list[int]]:
    """The corpus's instructions, the undefined ED opcodes, and stray prefixes."""
    data = [_data(key) for key in TABLE]
    data += [[0xED, op] for op in range(0x100) if (0xED, op) not in TABLE]
    data += [[0xDD, 0xFD, 0x7E, 0], [0xFD, 0xED, 0xB0], [0xDD, 0xDD, 0xCB, 0, 0x06]]
    return data


def _derive_module():
    spec = importlib.util.spec_from_file_location(
        "derive_access_timing", ROOT / "scripts" / "derive_access_timing.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_bus_table_lists_the_access_tables_accesses_with_their_fetches_marked() -> None:
    assert CYCLES.keys() == TABLE.keys()
    for key, cycles in CYCLES.items():
        accesses = [
            ("read" if kind == "fetch" else kind, t) for kind, t, _ in cycles if kind != "internal"
        ]
        assert tuple(accesses) == TABLE[key][0], key
        fetches = [kind for kind, _, _ in cycles if kind == "fetch"]
        assert len(fetches) == (2 if len(key) == 3 else len(key)), key
        assert all(kind == "fetch" for kind, _, _ in cycles[: len(fetches)]), key
        assert {source for _, _, source in cycles} <= SOURCES, key


def _tiles(cycles: tuple[BusCycle, ...], t_states: int) -> bool:
    covered: list[int] = []
    for cycle in cycles:
        covered += range(cycle.start, cycle.start + cycle.length)
    return covered == list(range(t_states))


def test_every_way_every_instruction_can_go_is_tiled_by_its_cycles() -> None:
    for data in _every_instruction():
        timing = bus_timing(data)
        shapes = dict(instruction_timing(data).shapes)
        assert timing.lengths == tuple(sorted(shapes)), data
        for t_states in timing.lengths:
            made = timing.made(t_states)
            assert _tiles(made, t_states), (data, t_states)
            assert made == tuple(c for c in timing.cycles if c.t < t_states), data
            assert sum(c.kind != "internal" for c in made) == shapes[t_states], data


def test_bus_timing_agrees_with_instruction_timing_on_every_access() -> None:
    for data in _every_instruction():
        accesses = [
            ("read" if c.kind == "fetch" else c.kind, c.t)
            for c in bus_timing(data).cycles
            if c.kind != "internal"
        ]
        assert accesses == [(a.kind, a.t) for a in instruction_timing(data).accesses], data


def test_internal_t_states_carry_the_address_held_on_the_bus() -> None:
    def internal(data: list[int]) -> list[tuple[int, str]]:
        return [(c.t, c.source) for c in bus_timing(data).cycles if c.kind == "internal"]

    assert internal([0x03]) == [(4, "ir"), (5, "ir")]  # INC BC
    assert internal([0x18, 0]) == [(t, "pc+1") for t in range(7, 12)]  # JR e
    assert internal([0x34]) == [(7, "hl")]  # INC (HL)
    assert internal([0xED, 0xB0]) == [(t, "de") for t in range(14, 21)]  # LDIR
    assert internal([0xED, 0xB3]) == [(8, "ir"), *((t, "b-1:c") for t in range(16, 21))]  # OTIR
    assert internal([0xE3]) == [(10, "sp+1"), (17, "sp"), (18, "sp")]  # EX (SP),HL
    assert internal([0xDD, 0x7E, 0]) == [(t, "pc+2") for t in range(11, 16)]  # LD A,(IX+d)
    assert internal([0xFD, 0xCB, 0, 0x06]) == [(14, "pc+3"), (15, "pc+3"), (19, "iy+d")]


def test_a_stray_prefix_moves_every_pc_source_one_byte_on() -> None:
    stray = bus_timing([0xFD, 0xDD, 0x7E, 0])
    plain = bus_timing([0xDD, 0x7E, 0])
    assert stray.cycles[0] == BusCycle("fetch", 1, "pc")
    assert [(c.kind, c.t - 4) for c in stray.cycles[1:]] == [(c.kind, c.t) for c in plain.cycles]
    assert [c.source for c in stray.cycles[1:]] == [
        "pc+1", "pc+2", "pc+3", *["pc+3"] * 5, "ix+d"
    ]  # fmt: skip
    assert bus_timing([0xED, 0x00]) == BusTiming(
        (BusCycle("fetch", 1, "pc"), BusCycle("fetch", 5, "pc+1")), (8,)
    )
    with pytest.raises(ValueError, match="not one of"):
        bus_timing([0x00]).made(5)


def test_the_interrupt_nmi_and_halted_steps_are_tiled_by_documented_cycles() -> None:
    # UM0080 p. 13, Figure 9: the acknowledge M1 is T1, T2, two automatic wait
    # states, T3, T4, with PC on the bus; p. 14, Figure 10: the NMI's is an
    # ordinary 4-T-state fetch; p. 14, HALT: "a normal M1 (fetch) cycle".
    for timing in (interrupt_timing(0), interrupt_timing(1), interrupt_timing(2)):
        acknowledge = timing.cycles[0]
        assert (acknowledge.kind, acknowledge.start, acknowledge.length) == ("acknowledge", 0, 6)
        assert acknowledge.source == "pc"
    assert (nmi_timing().cycles[0].kind, nmi_timing().cycles[0].length) == ("fetch", 4)
    assert halt_timing() == BusTiming((BusCycle("fetch", 1, "pc-1"),), (4,))
    for timing in (interrupt_timing(1), interrupt_timing(2), nmi_timing(), halt_timing()):
        (t_states,) = timing.lengths
        assert _tiles(timing.cycles, t_states), timing
    with pytest.raises(ValueError, match="interrupt mode"):
        interrupt_timing(3)


def _logged(cpu: Z80CPU) -> list[tuple[str, int]]:
    """Record the kind and address of every bus call ``cpu`` makes from now on."""
    calls: list[tuple[str, int]] = []
    read_byte, write_byte = cpu.read_byte, cpu.write_byte

    def logged_read(address: int) -> int:
        calls.append(("read", address))
        return read_byte(address)

    def logged_write(address: int, value: int) -> None:
        calls.append(("write", address))
        write_byte(address, value)

    cpu.read_byte, cpu.write_byte = logged_read, logged_write
    return calls


def _address(source: str, cpu: Z80CPU, vector: int) -> int:
    named = {
        "sp-1": cpu.sp - 1,
        "sp-2": cpu.sp - 2,
        "i:v": (cpu.i << 8) | vector,
        "i:v+1": ((cpu.i << 8) | vector) + 1,
    }
    return named[source] & 0xFFFF


@pytest.mark.parametrize(("mode", "vector"), [(0, 0xFF), (1, 0x00), (2, 0xFF), (2, 0x40)])
def test_the_maskable_response_makes_the_tables_reads_and_writes(mode: int, vector: int) -> None:
    cpu = MemoryCPU()
    cpu.pc, cpu.sp, cpu.i, cpu.im, cpu.iff1 = 0x8123, 0x0001, 0x80, mode, True
    cpu.request_maskable_interrupt(vector)
    assert cpu.next_step_kind == "interrupt"
    timing = next_step_timing(cpu, [0x00])
    assert timing == interrupt_timing(mode)
    expected = [
        (c.kind, _address(c.source, cpu, vector))
        for c in timing.cycles
        if c.kind in ("read", "write")
    ]
    calls = _logged(cpu)
    assert (cpu.step(),) == timing.lengths
    assert calls == expected


def test_the_nmi_response_and_a_halted_step_make_the_tables_calls() -> None:
    cpu = MemoryCPU()
    cpu.pc, cpu.sp = 0x4000, 0x8000
    cpu.request_non_maskable_interrupt()
    assert next_step_timing(cpu, [0x00]) == nmi_timing()
    expected = [("write", 0x7FFF), ("write", 0x7FFE)]
    calls = _logged(cpu)
    assert (cpu.step(),) == nmi_timing().lengths
    assert calls == expected  # the fetch's byte is ignored: no read

    cpu = MemoryCPU()
    cpu.memory[0x7FFF] = 0x76  # HALT
    cpu.pc = 0x7FFF
    calls = _logged(cpu)
    cpu.step()
    assert cpu.next_step_kind == "halted"
    assert next_step_timing(cpu, [0x00]) == halt_timing()
    del calls[:]
    assert (cpu.step(),) == halt_timing().lengths
    assert calls == []  # the halted fetch's byte is ignored
    assert cpu.pc - 1 == 0x7FFF  # pc-1: the HALT opcode's address


def test_next_step_kind_predicts_what_step_does() -> None:
    cpu = MemoryCPU()
    cpu.memory[:4] = bytes((0xFB, 0x00, 0x76, 0x00))  # EI; NOP; HALT
    cpu.im = 1
    assert cpu.next_step_kind == "instruction"
    cpu.request_maskable_interrupt()
    assert cpu.next_step_kind == "instruction"  # IFF1 clear
    cpu.step()  # EI
    assert cpu.next_step_kind == "instruction"  # the EI delay
    assert next_step_timing(cpu, cpu.memory[cpu.pc :]) == bus_timing([0x00])
    cpu.step()  # NOP
    assert cpu.next_step_kind == "interrupt"
    assert cpu.step() == 13
    cpu.request_non_maskable_interrupt()
    cpu.request_maskable_interrupt()
    assert cpu.next_step_kind == "nmi"
    cpu.request_reset()
    assert cpu.next_step_kind == "reset"
    assert next_step_timing(cpu, [0x00]) == BusTiming((), (3,))
    assert cpu.step() == 3
    cpu.clear_reset()
    cpu.clear_maskable_interrupt()
    cpu.clear_non_maskable_interrupt()
    cpu.pc = 2
    cpu.step()  # HALT
    assert cpu.next_step_kind == "halted"
    cpu.iff1 = True
    cpu.request_maskable_interrupt()
    assert cpu.next_step_kind == "interrupt"


# --- The ZX Spectrum contention breakdowns (tests/contention_breakdowns.py) ---


def _expand(notation: str) -> tuple[list[str], list[str]]:
    """A breakdown as one entry per contention test: (with [...], without [...])."""
    longest: list[str] = []
    shortest: list[str] = []
    inside = False
    for raw in notation.split(","):
        entry = raw.strip()
        if entry.startswith("["):
            inside, entry = True, entry[1:]
        closing = entry.endswith("]")
        entry = entry.rstrip("]").replace("(write)", "")
        entry, _, count = entry.partition(" x ")
        for _ in range(int(count or 1)):
            longest.append(entry)
            if not inside:
                shortest.append(entry)
        inside = inside and not closing
    return longest, shortest


def _breakdown(cycles: tuple[BusCycle, ...]) -> list[str]:
    """Cycles in the breakdowns' notation: ``source:T-states`` at each T1, ``IO``."""
    entries = []
    for cycle in cycles:
        source = "ii+n" if cycle.source in ("ix+d", "iy+d") else cycle.source
        entries.append("IO" if cycle.kind in ("in", "out") else f"{source}:{cycle.length}")
    return entries


def _t_states(entries: list[str]) -> int:
    return sum(4 if entry == "IO" else int(entry.split(":")[1]) for entry in entries)


def _written(entries: list[str]) -> str:
    runs: list[list] = []
    for entry in entries:
        if runs and runs[-1][0] == entry and entry.endswith(":1"):
            runs[-1][1] += 1
        else:
            runs.append([entry, 1])
    return ",".join(entry if n == 1 else f"{entry} x {n}" for entry, n in runs)


def _differences(column: int) -> Counter:
    """``(row, theirs, ours) -> how many keys`` where the table and a breakdown differ."""
    found: Counter = Counter()
    for row, key, *columns in rows(TABLE):
        theirs = columns[column]
        longest, shortest = _expand(theirs)
        timing = bus_timing(_data(key))
        ours = [_breakdown(timing.made(t_states)) for t_states in reversed(timing.lengths)]
        if len(ours) == 2:
            agree = ours == [longest, shortest]
        else:
            # One way only: a repeating row's one-shot form (LDI under LDI/LDIR) is
            # the row without its [...]; an unconditional CALL nn is the row with it.
            fits = longest if _t_states(longest) == _t_states(ours[0]) else shortest
            agree = ours[0] == fits
        if not agree:
            found[(row, theirs, " | ".join(_written(entries) for entries in ours))] += 1
    return found


#: Every row where the bus table differs from FAQ48: (row, FAQ48, ours) -> keys.
#: Ours lists the longest way, then " | " and the shortest, for two-way rows.
FAQ48_DIFFERENCES = {
    ("LD A,I, LD A,R, LD I,A, LD R,A", "pc:4,pc+1:5", "pc:4,pc+1:4,ir:1"): 4,
    ("INC/DEC dd, LD SP,HL", "pc:6", "pc:4,ir:1 x 2"): 9,
    ("ADD HL,dd", "pc:11", "pc:4,ir:1 x 7"): 4,
    ("ADC HL,dd, SBC HL,dd", "pc:4,pc+1:11", "pc:4,pc+1:4,ir:1 x 7"): 8,
    (
        "BIT b,(ii+n)",
        "pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3,ii+n:1",
        "pc:4,pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3,ii+n:1",
    ): 128,
    ("RET cc", "pc:5,[sp:3,sp+1:3]", "pc:4,ir:1,sp:3,sp+1:3 | pc:4,ir:1"): 8,
    ("PUSH dd, RST n", "pc:5,sp-1:3,sp-2:3", "pc:4,ir:1,sp-1:3,sp-2:3"): 12,
    (
        "DJNZ n",
        "pc:5,pc+1:3,[pc+1:1 x 5]",
        "pc:4,ir:1,pc+1:3,pc+1:1 x 5 | pc:4,ir:1,pc+1:3",
    ): 1,
    (
        "EX (SP),HL",
        "pc:4,sp:3,sp+1:4,sp(write):3,sp+1(write):3,sp+1(write):1 x 2",
        "pc:4,sp:3,sp+1:3,sp+1:1,sp+1:3,sp:3,sp:1 x 2",
    ): 1,
    ("INI, INIR, IND, INDR", "pc:4,pc+1:5,IO,hl:3,[hl:1 x 5]", "pc:4,pc+1:4,ir:1,IO,hl:3"): 2,
    (
        "INI, INIR, IND, INDR",
        "pc:4,pc+1:5,IO,hl:3,[hl:1 x 5]",
        "pc:4,pc+1:4,ir:1,IO,hl:3,hl:1 x 5 | pc:4,pc+1:4,ir:1,IO,hl:3",
    ): 2,
    ("OUTI, OTIR, OUTD, OTDR", "pc:4,pc+1:5,hl:3,IO,[hl:1 x 5]", "pc:4,pc+1:4,ir:1,hl:3,IO"): 2,
    (
        "OUTI, OTIR, OUTD, OTDR",
        "pc:4,pc+1:5,hl:3,IO,[hl:1 x 5]",
        "pc:4,pc+1:4,ir:1,hl:3,IO,b-1:c:1 x 5 | pc:4,pc+1:4,ir:1,hl:3,IO",
    ): 2,
    ("DD/FD prefix + INC/DEC dd, LD SP,HL", "pc:4,pc+1:6", "pc:4,pc+1:4,ir:1 x 2"): 18,
    ("DD/FD prefix + ADD HL,dd", "pc:4,pc+1:11", "pc:4,pc+1:4,ir:1 x 7"): 8,
    (
        "DD/FD prefix + DJNZ n",
        "pc:4,pc+1:5,pc+2:3,[pc+2:1 x 5]",
        "pc:4,pc+1:4,ir:1,pc+2:3,pc+2:1 x 5 | pc:4,pc+1:4,ir:1,pc+2:3",
    ): 2,
    (
        "DD/FD prefix + RET cc",
        "pc:4,pc+1:5,[sp:3,sp+1:3]",
        "pc:4,pc+1:4,ir:1,sp:3,sp+1:3 | pc:4,pc+1:4,ir:1",
    ): 16,
    (
        "DD/FD prefix + PUSH dd, RST n",
        "pc:4,pc+1:5,sp-1:3,sp-2:3",
        "pc:4,pc+1:4,ir:1,sp-1:3,sp-2:3",
    ): 24,
    (
        "DD/FD prefix + EX (SP),HL",
        "pc:4,pc+1:4,sp:3,sp+1:4,sp(write):3,sp+1(write):3,sp+1(write):1 x 2",
        "pc:4,pc+1:4,sp:3,sp+1:3,sp+1:1,sp+1:3,sp:3,sp:1 x 2",
    ): 2,
}

#: Every row where the bus table differs from the Wiki's ULA column.
WIKI_DIFFERENCES = {
    (
        "OUTI, OTIR, OUTD, OTDR",
        "pc:4,pc+1:4,ir:1,hl:3,IO,[bc:1 x 5]",
        "pc:4,pc+1:4,ir:1,hl:3,IO,b-1:c:1 x 5 | pc:4,pc+1:4,ir:1,hl:3,IO",
    ): 2,
}


def test_every_breakdown_row_covers_known_keys_and_every_key_has_a_row() -> None:
    covered = [key for _, key, _, _ in rows(TABLE)]
    assert len(covered) == len(set(covered))
    missing = set(TABLE) - set(covered)
    assert missing == {(0x76,), (0xDD, 0x76), (0xFD, 0x76)}  # HALT: neither lists it
    assert len(covered) == 1777  # 1,601 corpus keys and the 176 undefined ED opcodes


def test_the_bus_table_differs_from_faq48_only_where_recorded() -> None:
    assert dict(_differences(0)) == FAQ48_DIFFERENCES


def test_the_bus_table_differs_from_the_wiki_only_where_recorded() -> None:
    assert dict(_differences(1)) == WIKI_DIFFERENCES


@pytest.mark.slow
def test_the_committed_bus_table_is_a_fresh_derivation_from_the_corpus() -> None:
    if not CORPUS.is_dir():
        pytest.skip("SingleStepTests corpus not fetched (scripts/fetch_test_vectors.py)")
    derive = _derive_module()
    assert derive.BUS_TABLE.read_text() == derive.render_bus(derive.bus_from(derive.scan()))
