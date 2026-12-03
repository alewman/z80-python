# SPDX-License-Identifier: MIT
"""Seed one-line faults into the bus timing and check the tests catch each one.

Each fault is applied to a fresh copy of the repository (the corpus left out),
then the fast timing tests run on the copy; a fault is caught when they fail.
With ``--corpus``, the derivation's ``--check`` also runs on the copy for the
faults in the generated table (one full corpus read each).

    python scripts/seed_timing_faults.py
    python scripts/seed_timing_faults.py --corpus tests/z80_test_vectors/v1
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ["tests/test_bus_timing.py", "tests/test_access_timing.py"]

#: (name, file, text, replacement, whether the generated table changes)
FAULTS = [
    (
        "an internal entry's source (INC BC's second IR T-state shows PC)",
        "src/z80_python/_bus_timing.py",
        '(0x03,): (("fetch", 1, "pc"), ("internal", 4, "ir"), ("internal", 5, "ir"),),',
        '(0x03,): (("fetch", 1, "pc"), ("internal", 4, "ir"), ("internal", 5, "pc"),),',
        True,
    ),
    (
        "an internal entry's source (LDIR's repeat holds HL, not DE)",
        "src/z80_python/_bus_timing.py",
        '("internal", 20, "de"),),\n    (0xED, 0xB1,)',
        '("internal", 20, "hl"),),\n    (0xED, 0xB1,)',
        True,
    ),
    (
        "the acknowledge's wait states: one instead of two",
        "src/z80_python/timing.py",
        '"acknowledge": (-3, 6),',
        '"acknowledge": (-3, 5),',
        False,
    ),
    (
        "the halted M1 cycle's length: 5 T-states",
        "src/z80_python/timing.py",
        '_HALTED = BusTiming((BusCycle("fetch", 1, "pc-1"),), (4,))',
        '_HALTED = BusTiming((BusCycle("fetch", 1, "pc-1"),), (5,))',
        False,
    ),
    (
        "next_step_kind ignores the EI delay",
        "src/z80_python/cpu.py",
        "if self.iff1 and self._ei_delay <= 0 and self._pending_maskable_interrupt is not None:",
        "if self.iff1 and self._pending_maskable_interrupt is not None:",
        False,
    ),
]


def _copy(target: Path) -> None:
    ignore = shutil.ignore_patterns(
        ".git", "z80_test_vectors", "zex", "__pycache__", ".venv*", ".pytest_cache", "reference"
    )
    for name in ("src", "tests", "scripts", "validation", "pyproject.toml"):
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, target / name, ignore=ignore)
        else:
            shutil.copy2(source, target / name)


def _run(
    copy: Path, file: str, text: str, replacement: str, name: str, corpus: Path | None
) -> list[str]:
    """Apply one fault to ``copy`` and return what caught it (empty: missed)."""
    path = copy / file
    source = path.read_text()
    if source.count(text) != 1:
        raise SystemExit(f"{name}: the text to replace is not in {file} exactly once")
    path.write_text(source.replace(text, replacement))
    tests = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-x", "-m", "not slow", "-p", "no:cacheprovider",
         *TESTS],
        cwd=copy, capture_output=True, text=True, check=False,
    )  # fmt: skip
    failed = [line.split()[1] for line in tests.stdout.splitlines() if line.startswith("FAILED")]
    caught = [f"tests ({', '.join(failed) or 'collection'})"] if tests.returncode else []
    if corpus:
        check = subprocess.run(
            [sys.executable, "scripts/derive_access_timing.py", "--check", "--corpus",
             str(corpus.resolve())],
            cwd=copy, capture_output=True, text=True, check=False,
        )  # fmt: skip
        if check.returncode:
            caught.append("derivation --check")
    return caught


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--corpus", type=Path, help="also run the derivation's --check")
    args = parser.parse_args(argv)
    missed = 0
    for name, file, text, replacement, generated in FAULTS:
        with tempfile.TemporaryDirectory(prefix="z80-timing-fault-") as directory:
            copy = Path(directory)
            _copy(copy)
            corpus = args.corpus if generated else None
            caught = _run(copy, file, text, replacement, name, corpus)
        missed += not caught
        print(f"{'caught by ' + ' and '.join(caught) if caught else 'MISSED'}: {name}")
    return 1 if missed else 0


if __name__ == "__main__":
    raise SystemExit(main())
