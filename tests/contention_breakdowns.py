# SPDX-License-Identifier: MIT
"""The ZX Spectrum contention breakdowns, by opcode: what the bus timing is compared with.

Two published per-instruction breakdowns place every T-state at which a 48K
Spectrum's ULA can stall the Z80, in the notation ``source:n`` ("test the
address, wait if contended, then run n T-states"; ``x k`` repeats an entry,
``[...]`` holds the entries a conditional or repeating instruction makes only
when it jumps or repeats, ``IO`` is a 4-T-state I/O cycle):

* **FAQ48**: the comp.sys.sinclair FAQ, "16K/48K ZX Spectrum Reference", v1.1.5
  (FAQ Maintenance Group), table "Instruction / Breakdown". Its timings were
  compiled from work on real machines; it counts the T-states after an opcode
  fetch as part of the fetch (``pc:6``).
* **Wiki**: the Sinclair Wiki's "Contended memory" article (CC BY-SA 4.0, revision
  1840, 1 January 2018), "Instruction breakdown", its "ULA" column: FAQ48's
  table with the internal T-states after a fetch given their own address, ``ir``.

Facts only: each row below re-states one published row's timing as data, keyed
by the opcodes it covers; no text is copied. Both say "the values for the
registers ... are relative to the starting value of the register", as
z80_python.timing's sources are, and "the replacement of HL by either IX or IY
does not affect the timings, except for the addition of an initial pc:4 for the
DD or FD prefix; similarly, a DD or FD prefix on an instruction which does not
involve HL just adds an initial pc:4": :func:`rows` applies that rule to every
DD/FD instruction without a row of its own. ``ii+n`` is ``ix+d`` or ``iy+d``.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator

_ALO = range(0x80, 0xC0)


def _keys(*groups: list[tuple[int, ...]]) -> tuple[tuple[int, ...], ...]:
    return tuple(key for group in groups for key in group)


def _plain(*opcodes: int) -> list[tuple[int, ...]]:
    return [(op,) for op in opcodes]


def _pre(prefix: int, *opcodes: int) -> list[tuple[int, ...]]:
    return [(prefix, op) for op in opcodes]


def _index(*opcodes: int) -> list[tuple[int, ...]]:
    return [(prefix, op) for prefix in (0xDD, 0xFD) for op in opcodes]


def _index_cb(*opcodes: int) -> list[tuple[int, ...]]:
    return [(prefix, 0xCB, op) for prefix in (0xDD, 0xFD) for op in opcodes]


_LD_R_R = [op for op in range(0x40, 0x80) if op != 0x76 and op & 7 != 6 and (op >> 3) & 7 != 6]
_ALO_R = [op for op in _ALO if op & 7 != 6]
_ALO_HL = [op for op in _ALO if op & 7 == 6]
_LD_R_HL = [op for op in range(0x46, 0x80, 8) if op != 0x76]
_LD_HL_R = [op for op in range(0x70, 0x78) if op != 0x76]
_CB_R = [op for op in range(0x100) if op & 7 != 6]
_CB_BIT_HL = list(range(0x46, 0x80, 8))
_CB_RMW_HL = [op for op in range(0x06, 0x100, 8) if not 0x40 <= op < 0x80]
_ED_UNDEFINED = [
    op
    for op in range(0x100)
    if not (0x40 <= op < 0x80 or op in (0xA0, 0xA1, 0xA2, 0xA3, 0xA8, 0xA9, 0xAA, 0xAB))
    and not (0xB0 <= op <= 0xBB and op & 7 <= 3)
]

#: (row, opcode keys, FAQ48, Wiki ULA column). A key is the opcode bytes without
#: operands or displacement, as z80_python.timing's tables key them.
ROWS: tuple[tuple[str, tuple[tuple[int, ...], ...], str, str], ...] = (
    (
        "NOP, LD r,r', alo A,r, INC/DEC r, EXX, EX AF,AF', EX DE,HL, DAA, CPL, CCF, SCF, "
        "DI, EI, RLA, RRA, RLCA, RRCA, JP (HL)",
        _keys(
            _plain(0x00, *_LD_R_R, *_ALO_R),
            _plain(0x04, 0x0C, 0x14, 0x1C, 0x24, 0x2C, 0x3C, 0x05, 0x0D, 0x15, 0x1D, 0x25),
            _plain(0x2D, 0x3D, 0xD9, 0x08, 0xEB, 0x27, 0x2F, 0x3F, 0x37, 0xF3, 0xFB, 0x17),
            _plain(0x1F, 0x07, 0x0F, 0xE9),
        ),
        "pc:4",
        "pc:4",
    ),
    (
        "NOPD (an ED no-op), sro r, BIT/SET/RES b,r, NEG, IM 0/1/2",
        _keys(
            _pre(0xCB, *_CB_R),
            _pre(0xED, 0x44, 0x4C, 0x54, 0x5C, 0x64, 0x6C, 0x74, 0x7C),
            _pre(0xED, 0x46, 0x4E, 0x56, 0x5E, 0x66, 0x6E, 0x76, 0x7E),
            _pre(0xED, 0x77, 0x7F, *_ED_UNDEFINED),
        ),
        "pc:4,pc+1:4",
        "pc:4,pc+1:4",
    ),
    (
        "LD A,I, LD A,R, LD I,A, LD R,A",
        _keys(_pre(0xED, 0x57, 0x5F, 0x47, 0x4F)),
        "pc:4,pc+1:5",
        "pc:4,pc+1:4,ir:1",
    ),
    (
        "INC/DEC dd, LD SP,HL",
        _keys(_plain(0x03, 0x13, 0x23, 0x33, 0x0B, 0x1B, 0x2B, 0x3B, 0xF9)),
        "pc:6",
        "pc:4,ir:1 x 2",
    ),
    ("ADD HL,dd", _keys(_plain(0x09, 0x19, 0x29, 0x39)), "pc:11", "pc:4,ir:1 x 7"),
    (
        "ADC HL,dd, SBC HL,dd",
        _keys(_pre(0xED, 0x4A, 0x5A, 0x6A, 0x7A, 0x42, 0x52, 0x62, 0x72)),
        "pc:4,pc+1:11",
        "pc:4,pc+1:4,ir:1 x 7",
    ),
    (
        "LD r,n, alo A,n",
        _keys(_plain(0x06, 0x0E, 0x16, 0x1E, 0x26, 0x2E, 0x3E), _plain(*range(0xC6, 0x100, 8))),
        "pc:4,pc+1:3",
        "pc:4,pc+1:3",
    ),
    ("LD A,(BC), LD (BC),A", _keys(_plain(0x0A, 0x02)), "pc:4,bc:3", "pc:4,bc:3"),
    ("LD A,(DE), LD (DE),A", _keys(_plain(0x1A, 0x12)), "pc:4,de:3", "pc:4,de:3"),
    (
        "LD r,(HL), LD (HL),r, alo A,(HL)",
        _keys(_plain(*_LD_R_HL, *_LD_HL_R, *_ALO_HL)),
        "pc:4,hl:3",
        "pc:4,hl:3",
    ),
    (
        "LD r,(ii+n), LD (ii+n),r, alo A,(ii+n)",
        _keys(_index(*_LD_R_HL, *_LD_HL_R, *_ALO_HL)),
        "pc:4,pc+1:4,pc+2:3,pc+2:1 x 5,ii+n:3",
        "pc:4,pc+1:4,pc+2:3,pc+2:1 x 5,ii+n:3",
    ),
    (
        "BIT b,(HL)",
        _keys(_pre(0xCB, *_CB_BIT_HL)),
        "pc:4,pc+1:4,hl:3,hl:1",
        "pc:4,pc+1:4,hl:3,hl:1",
    ),
    (
        "BIT b,(ii+n)",
        _keys(_index_cb(*range(0x40, 0x80))),
        "pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3,ii+n:1",
        "pc:4,pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3,ii+n:1",
    ),
    (
        "LD dd,nn, JP nn, JP cc,nn",
        _keys(_plain(0x01, 0x11, 0x21, 0x31, 0xC3, *range(0xC2, 0x100, 8))),
        "pc:4,pc+1:3,pc+2:3",
        "pc:4,pc+1:3,pc+2:3",
    ),
    ("LD (HL),n", _keys(_plain(0x36)), "pc:4,pc+1:3,hl:3", "pc:4,pc+1:3,hl:3"),
    (
        "LD (ii+n),n",
        _keys(_index(0x36)),
        "pc:4,pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3",
        "pc:4,pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3",
    ),
    (
        "LD A,(nn), LD (nn),A",
        _keys(_plain(0x3A, 0x32)),
        "pc:4,pc+1:3,pc+2:3,nn:3",
        "pc:4,pc+1:3,pc+2:3,nn:3",
    ),
    (
        "LD HL,(nn), LD (nn),HL",
        _keys(_plain(0x2A, 0x22)),
        "pc:4,pc+1:3,pc+2:3,nn:3,nn+1:3",
        "pc:4,pc+1:3,pc+2:3,nn:3,nn+1:3",
    ),
    (
        "LD dd,(nn), LD (nn),dd",
        _keys(_pre(0xED, 0x4B, 0x5B, 0x6B, 0x7B, 0x43, 0x53, 0x63, 0x73)),
        "pc:4,pc+1:4,pc+2:3,pc+3:3,nn:3,nn+1:3",
        "pc:4,pc+1:4,pc+2:3,pc+3:3,nn:3,nn+1:3",
    ),
    (
        "INC/DEC (HL)",
        _keys(_plain(0x34, 0x35)),
        "pc:4,hl:3,hl:1,hl(write):3",
        "pc:4,hl:3,hl:1,hl(write):3",
    ),
    (
        "SET/RES b,(HL), sro (HL)",
        _keys(_pre(0xCB, *_CB_RMW_HL)),
        "pc:4,pc+1:4,hl:3,hl:1,hl(write):3",
        "pc:4,pc+1:4,hl:3,hl:1,hl(write):3",
    ),
    (
        "INC/DEC (ii+n)",
        _keys(_index(0x34, 0x35)),
        "pc:4,pc+1:4,pc+2:3,pc+2:1 x 5,ii+n:3,ii+n:1,ii+n(write):3",
        "pc:4,pc+1:4,pc+2:3,pc+2:1 x 5,ii+n:3,ii+n:1,ii+n(write):3",
    ),
    (
        "SET/RES b,(ii+n), sro (ii+n)",
        _keys(_index_cb(*range(0x00, 0x40), *range(0x80, 0x100))),
        "pc:4,pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3,ii+n:1,ii+n(write):3",
        "pc:4,pc+1:4,pc+2:3,pc+3:3,pc+3:1 x 2,ii+n:3,ii+n:1,ii+n(write):3",
    ),
    (
        "POP dd, RET",
        _keys(_plain(0xC1, 0xD1, 0xE1, 0xF1, 0xC9)),
        "pc:4,sp:3,sp+1:3",
        "pc:4,sp:3,sp+1:3",
    ),
    (
        "RETI, RETN",
        _keys(_pre(0xED, 0x4D, 0x45, 0x55, 0x5D, 0x65, 0x6D, 0x75, 0x7D)),
        "pc:4,pc+1:4,sp:3,sp+1:3",
        "pc:4,pc+1:4,sp:3,sp+1:3",
    ),
    (
        "RET cc",
        _keys(_plain(*range(0xC0, 0x100, 8))),
        "pc:5,[sp:3,sp+1:3]",
        "pc:4,ir:1,[sp:3,sp+1:3]",
    ),
    (
        "PUSH dd, RST n",
        _keys(_plain(0xC5, 0xD5, 0xE5, 0xF5, *range(0xC7, 0x100, 8))),
        "pc:5,sp-1:3,sp-2:3",
        "pc:4,ir:1,sp-1:3,sp-2:3",
    ),
    (
        "CALL nn, CALL cc,nn",
        _keys(_plain(0xCD, *range(0xC4, 0x100, 8))),
        "pc:4,pc+1:3,pc+2:3,[pc+2:1,sp-1:3,sp-2:3]",
        "pc:4,pc+1:3,pc+2:3,[pc+2:1,sp-1:3,sp-2:3]",
    ),
    (
        "JR n, JR cc,n",
        _keys(_plain(0x18, 0x20, 0x28, 0x30, 0x38)),
        "pc:4,pc+1:3,[pc+1:1 x 5]",
        "pc:4,pc+1:3,[pc+1:1 x 5]",
    ),
    ("DJNZ n", _keys(_plain(0x10)), "pc:5,pc+1:3,[pc+1:1 x 5]", "pc:4,ir:1,pc+1:3,[pc+1:1 x 5]"),
    (
        "RLD, RRD",
        _keys(_pre(0xED, 0x6F, 0x67)),
        "pc:4,pc+1:4,hl:3,hl:1 x 4,hl(write):3",
        "pc:4,pc+1:4,hl:3,hl:1 x 4,hl(write):3",
    ),
    ("IN A,(n), OUT (n),A", _keys(_plain(0xDB, 0xD3)), "pc:4,pc+1:3,IO", "pc:4,pc+1:3,IO"),
    (
        "IN r,(C), OUT (C),r",
        _keys(_pre(0xED, *range(0x40, 0x80, 8), *range(0x41, 0x80, 8))),
        "pc:4,pc+1:4,IO",
        "pc:4,pc+1:4,IO",
    ),
    (
        "EX (SP),HL",
        _keys(_plain(0xE3)),
        "pc:4,sp:3,sp+1:4,sp(write):3,sp+1(write):3,sp+1(write):1 x 2",
        "pc:4,sp:3,sp+1:3,sp+1:1,sp+1(write):3,sp(write):3,sp(write):1 x 2",
    ),
    (
        "LDI, LDIR, LDD, LDDR",
        _keys(_pre(0xED, 0xA0, 0xB0, 0xA8, 0xB8)),
        "pc:4,pc+1:4,hl:3,de:3,de:1 x 2,[de:1 x 5]",
        "pc:4,pc+1:4,hl:3,de:3,de:1 x 2,[de:1 x 5]",
    ),
    (
        "CPI, CPIR, CPD, CPDR",
        _keys(_pre(0xED, 0xA1, 0xB1, 0xA9, 0xB9)),
        "pc:4,pc+1:4,hl:3,hl:1 x 5,[hl:1 x 5]",
        "pc:4,pc+1:4,hl:3,hl:1 x 5,[hl:1 x 5]",
    ),
    (
        "INI, INIR, IND, INDR",
        _keys(_pre(0xED, 0xA2, 0xB2, 0xAA, 0xBA)),
        "pc:4,pc+1:5,IO,hl:3,[hl:1 x 5]",
        "pc:4,pc+1:4,ir:1,IO,hl:3,[hl:1 x 5]",
    ),
    (
        "OUTI, OTIR, OUTD, OTDR",
        _keys(_pre(0xED, 0xA3, 0xB3, 0xAB, 0xBB)),
        "pc:4,pc+1:5,hl:3,IO,[hl:1 x 5]",
        "pc:4,pc+1:4,ir:1,hl:3,IO,[bc:1 x 5]",
    ),
)


def _shift(notation: str) -> str:
    """A row's notation with an initial ``pc:4`` for a DD/FD prefix and every ``pc`` one on."""
    entries = []
    for entry in notation.split(","):
        bracket = "[" if entry.startswith("[") else ""
        body = entry.lstrip("[")
        if body.startswith("pc:") or body.startswith("pc+"):
            source, rest = body.split(":", 1)
            offset = int(source[3:]) if source != "pc" else 0
            body = f"pc+{offset + 1}:{rest}"
        entries.append(bracket + body)
    return "pc:4," + ",".join(entries)


def rows(table_keys: Iterable[tuple[int, ...]]) -> Iterator[tuple[str, tuple[int, ...], str, str]]:
    """``(row, key, FAQ48, Wiki)`` for every key a row covers, the prefix rule included.

    ``table_keys`` are the keys of z80_python's access table: every DD/FD key there
    without a row of its own (and not DD/FD CB, nor HALT) takes the row of the
    instruction it prefixes, by the prefix rule.
    """
    by_key: dict[tuple[int, ...], tuple[str, str, str]] = {}
    for row, keys, faq, wiki in ROWS:
        for key in keys:
            assert key not in by_key, key
            by_key[key] = (row, faq, wiki)
    for key in table_keys:
        if key[0] in (0xDD, 0xFD) and len(key) == 2 and key not in by_key and key[1] != 0x76:
            row, faq, wiki = by_key[(key[1],)]
            by_key[key] = (f"DD/FD prefix + {row}", _shift(faq), _shift(wiki))
    for key, (row, faq, wiki) in by_key.items():
        yield row, key, faq, wiki
