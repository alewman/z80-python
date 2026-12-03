"""Where inside an instruction each of its memory and I/O accesses falls.

``step()`` reports an instruction's total T-states. A board that shares its
bus with another processor (the Mega Drive's arbiter, for one) also needs to
know *when* inside the instruction each access happens. The core does not
count T-states as it goes, so this module answers from a table instead:
:func:`instruction_timing` takes the instruction's bytes and returns every
access it can make, in order, each with its T-state offset.

The table (``_access_timing.py``) is derived from the SingleStepTests corpus
by ``scripts/derive_access_timing.py``, which records, for every one of its
1,604 instructions and every case, where each access falls, and refuses to
write a table unless every case of an instruction agrees. That corpus is
emulator-derived (docs/validation.md, "Oracle tiers"), and so is this table.
tests/test_access_timing.py re-derives it whenever the corpus is present,
and checks this core against it: for each shape of each instruction, the
accesses ``step()`` makes are the table's, in the same order and of the same
kinds, and its T-states are one of the table's lengths.

**Offsets.** The corpus samples the bus once per T-state, between T-states.
An access's ``t`` is the index of the first sample that shows it (RD or WR
with MREQ or IORQ), counted from the instruction's first T-state; every
opcode fetch has ``t == 1``, and an ordinary memory read after it ``t == 5``.

**Conditional and repeating instructions** have two shapes: ``CALL cc`` makes
five accesses when taken and three when not; ``LDIR`` takes 21 T-states when it
repeats and 16 when it stops. The two shapes always agree on every access they
both make, so :attr:`InstructionTiming.accesses` lists the longest, and the
k-th access a board sees falls at ``accesses[k].t`` whichever way the
instruction goes. :attr:`InstructionTiming.shapes` gives each shape's length
and how many of the accesses it makes.

**Not in the corpus**, and derived here by rule:

* The 176 undefined ED opcodes, which execute as 8-T-state no-ops (Young
  3.4): the ED prefix and opcode fetches, at the offsets every ED instruction
  in the corpus shows.
* A DD or FD followed by DD, FD or ED: the first byte is a stray prefix, its
  own 4-T-state opcode fetch (Young 3.7), and the instruction after it is
  timed as usual, 4 T-states later.

**Every T-state, with its address: the bus timing.** A board whose memory is
contended by address (the ZX Spectrum's ULA stalls the Z80 at any T-state with
an address in 4000-7FFF on the bus, MREQ or not) needs more than the accesses:
:func:`bus_timing` places every T-state of an instruction, each access with the
source of its address and each internal T-state (an address held on the bus
with no MREQ or IORQ) with the source of the address it holds. It comes from
the same corpus and derivation (``_bus_timing.py``), with the same rules for the
cases the corpus lacks. :func:`interrupt_timing`, :func:`nmi_timing` and
:func:`halt_timing` do the same for the steps that are not instructions, from
Zilog's timing diagrams (documentation, not the corpus: the corpus has no
interrupt cases), and :func:`next_step_timing` picks the right one for a CPU's
next step. :func:`instruction_timing` and its results are unchanged.

**Sources** name an address from the registers as the step starts (before
``step()``), the convention of the ZX Spectrum FAQ's contention tables:

* ``pc``, ``pc+1``, ``pc+2``, ``pc+3``: the step's first byte and those after it
  (``pc-1``: the byte before, the HALT opcode, in :func:`halt_timing`);
* ``hl``, ``de``, ``bc``; ``b-1:c``: B less one, then C (the port and the held
  address of OUTI, OUTD, OTIR and OTDR, which decrement B first);
* ``sp-2``, ``sp-1``, ``sp``, ``sp+1``;
* ``ix+d``, ``iy+d``: the index register plus the signed displacement;
* ``nn``, ``nn+1``: the instruction's 16-bit operand and the address after it;
* ``a:n``: A, then the instruction's operand byte (the port of IN A,(n) and
  OUT (n),A);
* ``ir``: I, then R as it was before the latest M1 cycle (an opcode fetch or an
  interrupt acknowledge) incremented it: the refresh address that cycle left
  on the bus. R counts in its low seven bits and keeps bit 7;
* ``i:v``, ``i:v+1``: I, then the IM 2 vector byte (the byte the device passed to
  ``request_maskable_interrupt``), and the address after it.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

from z80_python._access_timing import TABLE
from z80_python._bus_timing import CYCLES

if TYPE_CHECKING:
    from z80_python.cpu import Z80CPU

__all__ = [
    "AccessTiming",
    "BusCycle",
    "BusTiming",
    "InstructionTiming",
    "bus_timing",
    "halt_timing",
    "instruction_timing",
    "interrupt_timing",
    "next_step_timing",
    "nmi_timing",
]


@dataclass(frozen=True, slots=True)
class AccessTiming:
    """One bus access: its kind (``"read"``, ``"write"``, ``"in"`` or ``"out"``) and offset."""

    kind: str
    t: int


@dataclass(frozen=True, slots=True)
class InstructionTiming:
    """Every access an instruction can make, and the ways it can execute.

    ``shapes`` holds ``(t_states, accesses_made)`` for each way: the
    instruction takes ``t_states`` and makes the first ``accesses_made`` of
    ``accesses``.
    """

    accesses: tuple[AccessTiming, ...]
    shapes: tuple[tuple[int, int], ...]


def _entry(key: tuple[int, ...]) -> InstructionTiming:
    accesses, shapes = TABLE[key]
    return InstructionTiming(tuple(AccessTiming(kind, t) for kind, t in accesses), shapes)


# The fetches every ED instruction begins with; an undefined ED opcode is only these.
_ED_NOP = InstructionTiming((AccessTiming("read", 1), AccessTiming("read", 5)), ((8, 2),))
_STRAY_PREFIX = AccessTiming("read", 1)


def instruction_timing(data: Sequence[int]) -> InstructionTiming:
    """The access timing of the instruction whose bytes begin ``data``.

    ``data`` starts at the instruction's first byte, as a host would peek it
    at PC before ``step()``; it needs as many bytes as the instruction has
    opcode and prefix bytes (four for ``DD CB d op``, more for a run of
    prefixes). Operands and displacements are not looked at.
    """
    first = data[0]
    if first in (0xCB, 0xED):
        key = (first, data[1])
        if first == 0xED and key not in TABLE:
            return _ED_NOP
        return _entry(key)
    if first in (0xDD, 0xFD):
        second = data[1]
        if second in (0xDD, 0xED, 0xFD):
            rest = instruction_timing(data[1:])
            return InstructionTiming(
                (_STRAY_PREFIX, *(AccessTiming(a.kind, a.t + 4) for a in rest.accesses)),
                tuple((t_states + 4, made + 1) for t_states, made in rest.shapes),
            )
        if second == 0xCB:
            return _entry((first, 0xCB, data[3]))
        return _entry((first, second))
    return _entry((first,))


#: Each kind of cycle's first T-state, relative to its ``t``, and its length.
#: Memory and I/O: as every case of the corpus shows them (the derivation checks
#: it). The acknowledge: UM0080 p. 13, Figure 9 (DOC): T1, T2, two automatic wait
#: states and T3-T4; its IORQ falls in the first wait state, so by the corpus's
#: rule (a strobe falling in one T-state shows from the next sample: MREQ in T1
#: shows at T2, an I/O cycle's IORQ in T2 shows at its wait state) it shows from
#: the second.
_PLACEMENT = {
    "fetch": (-1, 4),
    "read": (-1, 3),
    "write": (-1, 3),
    "in": (-2, 4),
    "out": (-2, 4),
    "acknowledge": (-3, 6),
    "internal": (0, 1),
}


@dataclass(frozen=True, slots=True)
class BusCycle:
    """One machine cycle or internal T-state of a step, and where its address comes from.

    ``kind`` is ``"fetch"`` (an M1 opcode fetch: 4 T-states, the last two
    driving the refresh address ``ir``), ``"read"`` or ``"write"`` (3), ``"in"``
    or ``"out"`` (4, the automatic wait state included), ``"acknowledge"``
    (the interrupt acknowledge M1: 6) or ``"internal"`` (one T-state with
    ``source`` on the address bus and no MREQ or IORQ). ``t`` is the offset, as
    in :class:`AccessTiming`: the first bus sample that shows the cycle's strobe,
    and for an internal T-state its own. ``source`` names the address (see the
    module's list). :attr:`start` and :attr:`length` give the T-states the cycle
    spans, so ``start`` is its T1: where the ZX Spectrum FAQ's contention tables
    test the address.
    """

    kind: str
    t: int
    source: str

    @property
    def start(self) -> int:
        """The cycle's first T-state (T1), counted from the step's start."""
        return self.t + _PLACEMENT[self.kind][0]

    @property
    def length(self) -> int:
        """How many T-states the cycle spans, without any wait state the board adds."""
        return _PLACEMENT[self.kind][1]


@dataclass(frozen=True, slots=True)
class BusTiming:
    """Every T-state of a step, placed: its cycles in order and the lengths it can take.

    ``cycles`` covers the longest way the step can go, ordered by ``t``; their
    spans tile the step with no gap. ``lengths`` lists each way's T-states,
    shortest first. The way that takes ``n`` T-states makes exactly the cycles
    that start before ``n`` (:meth:`made`), so the k-th cycle falls where
    ``cycles[k]`` says whichever way the step goes.

    In an instruction, the cycles other than ``"internal"`` are its bus
    accesses, each one call to the host's ``read_byte``, ``write_byte``,
    ``read_port`` or ``write_port``, in order. In an interrupt response or a
    halted step only the ``"read"`` and ``"write"`` cycles are calls: the core
    makes none for a ``"fetch"`` whose byte the Z80 ignores, nor for the
    ``"acknowledge"``, whose byte the device passed to
    ``request_maskable_interrupt``.
    """

    cycles: tuple[BusCycle, ...]
    lengths: tuple[int, ...]

    def made(self, t_states: int) -> tuple[BusCycle, ...]:
        """The cycles of the way that takes ``t_states`` (one of :attr:`lengths`)."""
        if t_states not in self.lengths:
            raise ValueError(f"{t_states} T-states is not one of {self.lengths}")
        return tuple(cycle for cycle in self.cycles if cycle.start < t_states)


def _bus_entry(key: tuple[int, ...]) -> BusTiming:
    return BusTiming(
        tuple(BusCycle(kind, t, source) for kind, t, source in CYCLES[key]),
        tuple(sorted({t_states for t_states, _ in TABLE[key][1]})),
    )


def _one_byte_on(source: str) -> str:
    """The source as the instruction after a stray prefix names it: its bytes are one on."""
    if source == "pc":
        return "pc+1"
    if source.startswith("pc+"):
        return f"pc+{int(source[3:]) + 1}"
    return source


_BUS_ED_NOP = BusTiming((BusCycle("fetch", 1, "pc"), BusCycle("fetch", 5, "pc+1")), (8,))


def bus_timing(data: Sequence[int]) -> BusTiming:
    """Every T-state of the instruction whose bytes begin ``data``, with its address source.

    ``data`` is as for :func:`instruction_timing`, and the accesses are the same,
    at the same offsets, in the same order: an opcode fetch is ``"fetch"`` here
    and ``"read"`` there.
    """
    first = data[0]
    if first in (0xCB, 0xED):
        key = (first, data[1])
        if first == 0xED and key not in CYCLES:
            return _BUS_ED_NOP
        return _bus_entry(key)
    if first in (0xDD, 0xFD):
        second = data[1]
        if second in (0xDD, 0xED, 0xFD):
            rest = bus_timing(data[1:])
            return BusTiming(
                (
                    BusCycle("fetch", 1, "pc"),
                    *(BusCycle(c.kind, c.t + 4, _one_byte_on(c.source)) for c in rest.cycles),
                ),
                tuple(t_states + 4 for t_states in rest.lengths),
            )
        if second == 0xCB:
            return _bus_entry((first, 0xCB, data[3]))
        return _bus_entry((first, second))
    return _bus_entry((first,))


# The maskable interrupt response. DOC: UM0080 pp. 12-13 (Figure 9: the acknowledge
# is an M1 cycle with IORQ instead of MREQ, PC on the bus, two automatic wait states,
# then the refresh address) and pp. 19-20 (IM 0 and IM 1 take two T-states more than
# the RST they perform; IM 2 makes a call through the table at I:v); 13 and 19
# T-states (Young 5.2, and step()). After the acknowledge the response is shaped
# as RST is in the corpus (SST ff.json: one T-state with ir held, then the pushes,
# PC high first): HYPOTHESIS, by the manual's "restart" wording; nothing observes
# that T-state's address on a real unit here. IM 2's vector reads follow the pushes,
# as step() makes them (the order is an emulator-derived claim: superzazu/z80
# cross-check, docs/validation.md).
_ACKNOWLEDGE = BusCycle("acknowledge", 3, "pc")
_RESPONSE_PUSHES = (
    BusCycle("internal", 6, "ir"),
    BusCycle("write", 8, "sp-1"),
    BusCycle("write", 11, "sp-2"),
)
_IM1 = BusTiming((_ACKNOWLEDGE, *_RESPONSE_PUSHES), (13,))
_IM2 = BusTiming(
    (_ACKNOWLEDGE, *_RESPONSE_PUSHES, BusCycle("read", 14, "i:v"), BusCycle("read", 17, "i:v+1")),
    (19,),
)

# The NMI response. DOC: UM0080 p. 14 (Figure 10: an ordinary M1 fetch at PC whose
# byte is ignored, then the refresh address) and p. 19 (it "functions as if it had
# recycled a restart instruction"); 11 T-states (Young 5.1, and step()). The rest
# is RST's corpus shape: HYPOTHESIS, as for the maskable response.
_NMI = BusTiming(
    (
        BusCycle("fetch", 1, "pc"),
        BusCycle("internal", 4, "ir"),
        BusCycle("write", 6, "sp-1"),
        BusCycle("write", 9, "sp-2"),
    ),
    (11,),
)

# One halted step. DOC: UM0080 p. 14 ("Each cycle in the HALT state is a normal M1
# (fetch) cycle except that the data received from the memory is ignored") and p. 15
# (Figure 11 note: "The HALT instruction is repeated"); Young 5.4 (the PC is not
# increased while halted). So the fetch is at the HALT opcode's address, which is
# pc-1 here: step() has already moved pc past it, the address the response pushes.
# Provisional: MAME's z80 (OBSERVED, BSD-3, read for facts) fetches at pc instead,
# the byte after the HALT. The two differ on the bus only, and only where the HALT
# is the last byte of a contended region; a hardware test that separates them
# decides (docs/validation.md).
_HALTED = BusTiming((BusCycle("fetch", 1, "pc-1"),), (4,))

# RESET as step() models it: 3 T-states, no bus cycle (docs/interrupt-lifecycle.md).
_RESET = BusTiming((), (3,))


def interrupt_timing(mode: int) -> BusTiming:
    """The maskable interrupt response's bus timing in interrupt mode ``mode`` (0, 1 or 2).

    IM 0 is the response to an RST byte, the only one this core accepts in IM 0:
    the same cycles as IM 1.
    """
    if mode in (0, 1):
        return _IM1
    if mode == 2:
        return _IM2
    raise ValueError(f"interrupt mode must be 0, 1 or 2, not {mode!r}")


def nmi_timing() -> BusTiming:
    """The NMI response's bus timing."""
    return _NMI


def halt_timing() -> BusTiming:
    """The bus timing of one halted step: an M1 cycle whose byte is ignored."""
    return _HALTED


def next_step_timing(cpu: Z80CPU, data: Sequence[int]) -> BusTiming:
    """The bus timing of the step ``cpu.step()`` will take next, if nothing changes first.

    ``data`` is the bytes at the CPU's PC, as for :func:`bus_timing`, and is
    looked at only when the step is an instruction. Chooses by
    ``cpu.next_step_kind`` and, for the maskable response, ``cpu.im``.
    """
    kind = cpu.next_step_kind
    if kind == "instruction":
        return bus_timing(data)
    if kind == "halted":
        return _HALTED
    if kind == "interrupt":
        return interrupt_timing(cpu.im)
    if kind == "nmi":
        return _NMI
    return _RESET
