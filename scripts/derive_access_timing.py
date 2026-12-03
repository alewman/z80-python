"""Derive the access-timing tables in src/z80_python from the SingleStepTests corpus.

SingleStepTests gives every case's bus state once per T-state (``cycles``:
``[address, data, pins]``, sampled between T-states; ``pins`` shows ``r``/``w``
and ``m``/``i``). This script reads all 1,604 files and, for each instruction,
records where each of its memory and I/O accesses falls: the index of the
first sample whose pins show that access. It then checks that every case of
an instruction agrees.

An instruction has one *shape* (a fixed list of accesses and a fixed length)
or, for the conditional and repeating ones, two. The two always agree on every
access they both make: they differ only in whether the later accesses happen
and in how many internal T-states follow. So one list per instruction, the
longest, answers "when does the k-th access fall" before the instruction has
decided which way it goes. The script refuses to write a table if any
instruction breaks that.

It writes two modules. ``_access_timing.py`` (``TABLE``) holds each access's
kind and offset, as it has since 0.4. ``_bus_timing.py`` (``CYCLES``) adds
what a contended-memory board also needs: every T-state of the instruction
placed, each access with the *source* of its address, and every internal
T-state (the Z80 holds an address on the bus with no MREQ or IORQ) with the
source of the address it holds there. A source is a name such as ``pc+1``,
``hl``, ``sp-2``, ``ix+d`` or ``ir``, evaluated on the registers the
instruction starts with (z80_python.timing lists them). The script finds each
sample's source by testing every candidate against every case of the
instruction, and refuses to write the table unless exactly one candidate fits
every case.

    python scripts/fetch_test_vectors.py        # once
    python scripts/derive_access_timing.py      # rewrite both tables
    python scripts/derive_access_timing.py --check
    python scripts/derive_access_timing.py --check --corpus DIR/v1

``--check`` exits 1 if either committed table differs from a fresh derivation;
tests/test_access_timing.py runs the same comparison when the corpus is present.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORPUS = ROOT / "tests" / "z80_test_vectors" / "v1"
TABLE = ROOT / "src" / "z80_python" / "_access_timing.py"
BUS_TABLE = ROOT / "src" / "z80_python" / "_bus_timing.py"

#: SingleStepTests pin strings, as the access kinds of z80_python.timing.
KINDS = {"r-m-": "read", "-wm-": "write", "r--i": "in", "-w-i": "out"}

#: Where each kind of cycle starts and ends, as sample offsets from its ``t``
#: (the first sample showing its strobe), checked against every case below:
#: an opcode fetch holds its address for two samples and the refresh address
#: for two; a memory read or write holds its address for three samples; an I/O
#: cycle for four (its automatic wait state included).
SPANS = {"fetch": (-1, 3), "read": (-1, 2), "write": (-1, 2), "in": (-2, 2), "out": (-2, 2)}


def key_of(stem: str) -> tuple[int, ...]:
    """``"dd cb __ 06"`` -> ``(0xDD, 0xCB, 0x06)``: the opcode bytes, displacement left out."""
    return tuple(int(token, 16) for token in stem.split() if token != "__")


def accesses_of(cycles: list) -> tuple[tuple[str, int], ...]:
    found: list[tuple[str, int]] = []
    previous = "----"
    for t, (_address, _data, pins) in enumerate(cycles):
        if pins != previous and pins in KINDS:
            found.append((KINDS[pins], t))
        elif pins != "----" and pins not in KINDS:
            raise ValueError(f"unknown pins {pins!r}")
        previous = pins
    return tuple(found)


def fetches_in(key: tuple[int, ...]) -> int:
    """How many opcode fetches (M1 cycles) begin an instruction with these opcode bytes.

    Every prefix and opcode byte is fetched by an M1 cycle except in ``DD CB d op``
    and ``FD CB d op``, whose displacement and final opcode are ordinary reads
    (Young 3.6; the corpus shows no refresh address after them).
    """
    return 2 if len(key) == 3 and key[1] == 0xCB else len(key)


def candidates(key: tuple[int, ...], initial: dict) -> dict[int, set[str]]:
    """Every named address an access or internal T-state might show, by value.

    Registers are their values when the instruction starts. ``ir`` is not here:
    it depends on how many fetches have run, so :func:`sources_of` adds it.
    """
    pc, sp = initial["pc"], initial["sp"]
    ram = dict(initial["ram"])
    hl = (initial["h"] << 8) | initial["l"]
    de = (initial["d"] << 8) | initial["e"]
    bc = (initial["b"] << 8) | initial["c"]
    operand = pc + (2 if key[0] in (0xDD, 0xED, 0xFD) else 1)
    nn = ram.get(operand & 0xFFFF, 0) | (ram.get((operand + 1) & 0xFFFF, 0) << 8)
    displacement = ram.get((pc + 2) & 0xFFFF, 0)
    displacement -= 256 if displacement > 127 else 0
    named = {
        "pc": pc,
        "pc+1": pc + 1,
        "pc+2": pc + 2,
        "pc+3": pc + 3,
        "sp-2": sp - 2,
        "sp-1": sp - 1,
        "sp": sp,
        "sp+1": sp + 1,
        "hl": hl,
        "de": de,
        "bc": bc,
        "b-1:c": bc - 0x100,
        "ix+d": initial["ix"] + displacement,
        "iy+d": initial["iy"] + displacement,
        "nn": nn,
        "nn+1": nn + 1,
        "a:n": (initial["a"] << 8) | ram.get(operand & 0xFFFF, 0),
    }
    by_value: dict[int, set[str]] = {}
    for name, value in named.items():
        by_value.setdefault(value & 0xFFFF, set()).add(name)
    return by_value


def sources_of(key: tuple[int, ...], case: dict, accesses: tuple) -> tuple[list, list]:
    """The candidate sources of each access, and of each internal T-state, in one case.

    Returns ``(access_names, internal)``: one set of names per access, and
    ``(t, names)`` for every sample no access covers. Checks the spans in
    :data:`SPANS`: no overlaps, and one address throughout each (an opcode
    fetch's first two samples; its last two hold the refresh address).
    """
    cycles = case["cycles"]
    initial = case["initial"]
    by_value = candidates(key, initial)
    fetches = fetches_in(key)
    covered = [False] * len(cycles)
    access_names = []
    for index, (kind, t) in enumerate(accesses):
        span_kind = "fetch" if index < fetches else kind
        first, end = SPANS[span_kind]
        held = range(t + first, t + (1 if span_kind == "fetch" else end))
        if t + first < 0 or t + end > len(cycles):
            raise SystemExit(f"{key}: {span_kind} at {t} runs outside the instruction")
        for sample in range(t + first, t + end):
            if covered[sample]:
                raise SystemExit(f"{key}: cycles overlap at sample {sample}")
            covered[sample] = True
        if len({cycles[sample][0] for sample in held}) != 1:
            raise SystemExit(f"{key}: the address changes inside the {span_kind} at {t}")
        if span_kind == "fetch":
            # T3-T4: the refresh address, I and R before this fetch's increment.
            refresh = (initial["i"] << 8) | (initial["r"] & 0x80) | ((initial["r"] + index) & 0x7F)
            if cycles[t + 1][0] != refresh or cycles[t + 2][0] != refresh:
                raise SystemExit(f"{key}: fetch {index} does not drive the refresh address")
        access_names.append(set(by_value.get(cycles[t][0], ())))
    i, r = initial["i"], initial["r"]
    internal = []
    fetched = 0
    for t, (address, _data, _pins) in enumerate(cycles):
        while fetched < fetches and accesses[fetched][1] <= t:
            fetched += 1
        if covered[t]:
            continue
        names = set(by_value.get(address, ()))
        # The refresh address the latest fetch drove: R before that fetch's increment.
        refresh = (r & 0x80) | ((r + fetched - 1) & 0x7F)
        if fetched and address == (i << 8) | refresh:
            names.add("ir")
        internal.append((t, names))
    return access_names, internal


def _one(names: set[str], where: str) -> str:
    if len(names) != 1:
        raise SystemExit(f"{where}: {len(names)} sources fit every case: {sorted(names)}")
    return next(iter(names))


def scan(corpus: Path = CORPUS) -> dict[tuple[int, ...], dict]:
    """Read the corpus once: per instruction, per shape, its accesses and their sources."""
    files = sorted(corpus.glob("*.json"))
    if len(files) != 1604:
        raise SystemExit(f"expected 1,604 corpus files in {corpus}, found {len(files)}")
    scanned = {}
    for path in files:
        key = key_of(path.stem)
        shapes: dict[tuple, list] = {}
        for case in json.loads(path.read_text()):
            accesses = accesses_of(case["cycles"])
            shape = (accesses, len(case["cycles"]))
            access_names, internal = sources_of(key, case, accesses)
            if shape not in shapes:
                shapes[shape] = [access_names, internal]
                continue
            seen = shapes[shape]
            for names, more in zip(seen[0], access_names, strict=True):
                names &= more
            for (t, names), (t_more, more) in zip(seen[1], internal, strict=True):
                assert t == t_more
                names &= more
        scanned[key] = {
            shape: (
                tuple(_one(n, f"{path.name} access {k}") for k, n in enumerate(names)),
                tuple((t, _one(n, f"{path.name} T-state {t}")) for t, n in internal),
            )
            for shape, (names, internal) in shapes.items()
        }
    return scanned


def table_from(scanned: dict) -> dict[tuple[int, ...], tuple[tuple, tuple]]:
    """``{opcode bytes: (longest access list, ((t_states, accesses made), ...))}``.

    The shapes are those the corpus shows, plus each block repeat's last pass
    (see below); the accesses are the corpus's alone.
    """
    table = {}
    for key, shapes in scanned.items():
        longest = max((accesses for accesses, _ in shapes), key=len)
        for accesses, _ in shapes:
            if longest[: len(accesses)] != accesses:
                raise SystemExit(f"{key}: shapes disagree on a shared access: {set(shapes)}")
        table[key] = (
            longest,
            tuple(sorted((t_states, len(accesses)) for accesses, t_states in shapes)),
        )
    # A block instruction's last pass (BC or B run out, or CPIR/CPDR matching)
    # is its one-shot form: LDIR ends as LDI. The corpus draws BC at random, so
    # LDIR/LDDR's last pass (BC = 1) never occurs in it; take that shape from
    # the one-shot form, whose accesses must be the repeat's exactly.
    for repeat in _block_repeats():
        once = table[(0xED, repeat - 0x10)]
        accesses, shapes = table[(0xED, repeat)]
        if once[0] != accesses:
            raise SystemExit(f"ED {repeat:02X}: accesses differ from ED {repeat - 0x10:02X}")
        table[(0xED, repeat)] = (accesses, tuple(sorted(set(shapes) | set(once[1]))))
    return table


def _block_repeats() -> list[int]:
    return [repeat for repeat in range(0xB0, 0xBC) if (repeat & 0x07) <= 3]


def derive(corpus: Path = CORPUS) -> dict[tuple[int, ...], tuple[tuple, tuple]]:
    """Return ``{opcode bytes: (longest access list, ((t_states, accesses made), ...))}``."""
    return table_from(scan(corpus))


def bus_from(scanned: dict) -> dict[tuple[int, ...], tuple[tuple[str, int, str], ...]]:
    """``{opcode bytes: every cycle of the longest shape, as (kind, t, source), by t}``.

    An opcode fetch has the kind ``fetch``; every internal T-state is its own
    ``("internal", t, source)``. Each shorter shape must be exactly the cycles
    with ``t`` below its length, so one list serves every way the instruction
    can go; the script refuses otherwise.
    """
    bus = {}
    for key, shapes in scanned.items():
        listed = {}
        for (accesses, t_states), (sources, internal) in shapes.items():
            fetches = fetches_in(key)
            cycles = [
                ("fetch" if index < fetches else kind, t, source)
                for index, ((kind, t), source) in enumerate(zip(accesses, sources, strict=True))
            ]
            cycles += [("internal", t, source) for t, source in internal]
            listed[t_states] = tuple(sorted(cycles, key=lambda cycle: cycle[1]))
        longest = listed[max(listed)]
        for t_states, cycles in listed.items():
            if cycles != tuple(c for c in longest if c[1] < t_states):
                raise SystemExit(f"{key}: the {t_states}-T-state shape is not a prefix")
        bus[key] = longest
    for repeat in _block_repeats():
        once = bus[(0xED, repeat - 0x10)]
        length = max(t_states for _, t_states in scanned[(0xED, repeat - 0x10)])
        if once != tuple(c for c in bus[(0xED, repeat)] if c[1] < length):
            raise SystemExit(f"ED {repeat:02X}: cycles differ from ED {repeat - 0x10:02X}")
    return bus


def render(table: dict) -> str:
    lines = [
        '"""GENERATED by scripts/derive_access_timing.py from SingleStepTests. Do not edit.',
        "",
        "Where each memory and I/O access of each instruction falls; see z80_python.timing.",
        "Key: the opcode bytes (prefixes and opcode, not operands or displacement).",
        "Value: (accesses, shapes). accesses: (kind, t) for every access the",
        "instruction can make, in order, t being the index of the first per-T-state bus",
        "sample that shows it. shapes: (t_states, how many of those accesses are made)",
        "for each way the instruction can execute.",
        '"""',
        "",
        "# fmt: off",
        "TABLE = {",
    ]
    for key, (accesses, shapes) in table.items():
        opcode = ", ".join(f"0x{byte:02X}" for byte in key)
        listed = ", ".join(f'("{kind}", {t})' for kind, t in accesses)
        lines.append(f"    ({opcode},): (({listed},), {shapes!r}),")
    lines += ["}", "# fmt: on", ""]
    return "\n".join(lines)


def render_bus(bus: dict) -> str:
    lines = [
        "# SPDX-License-Identifier: MIT",
        "# Derived from SingleStepTests/z80 (MIT, (c) 2024 SingleStepTests).",
        '"""GENERATED by scripts/derive_access_timing.py from SingleStepTests. Do not edit.',
        "",
        "Every T-state of each instruction's longest shape, placed; see z80_python.timing.",
        "Key: the opcode bytes, as in _access_timing.TABLE, whose lengths it shares.",
        'Value: (kind, t, source) by t. kind: "fetch", "read", "write", "in", "out"',
        'or "internal" (one T-state with an address held and no MREQ or IORQ). t: the',
        "per-T-state bus sample that first shows the access's strobe, or the internal",
        "T-state's own sample. source: where the address comes from (z80_python.timing).",
        '"""',
        "",
        "# fmt: off",
        "CYCLES = {",
    ]
    for key, cycles in bus.items():
        opcode = ", ".join(f"0x{byte:02X}" for byte in key)
        listed = ", ".join(f'("{kind}", {t}, "{source}")' for kind, t, source in cycles)
        lines.append(f"    ({opcode},): ({listed},),")
    lines += ["}", "# fmt: on", ""]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--corpus", type=Path, default=CORPUS, help="the corpus's v1 directory")
    args = parser.parse_args(argv)
    scanned = scan(args.corpus)
    outputs = {TABLE: render(table_from(scanned)), BUS_TABLE: render_bus(bus_from(scanned))}
    if args.check:
        stale = [path for path, source in outputs.items() if path.read_text() != source]
        for path in stale:
            print(f"{path} differs from a fresh derivation", file=sys.stderr)
        if stale:
            return 1
        for path in outputs:
            print(f"{path} matches the corpus")
        return 0
    for path, source in outputs.items():
        path.write_text(source)
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
