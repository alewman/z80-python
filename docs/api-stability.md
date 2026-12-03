# Public API stability

`z80-python` uses semantic versioning for the public names exported from the
package root and listed in each public module's `__all__`.

## Public contracts

The supported surface includes:

- `Z80CPU`, its constructor `Z80CPU(read_byte, write_byte, *, read_port=None,
  write_port=None)` (the embedding contract in
  [start-here](start-here.md#the-embedding-contract)), `Flags`, and flag
  constants;
- `CPUState` capture and restoration;
- `Instruction` and disassembly functions;
- `DebugSession`, its protocols, enums, and immutable result values, including
  access tracking (`track_accesses=`, `StepRecord.accesses`, `Access`),
  watchpoints (`add_watchpoint`, `StopReason.WATCHPOINT`, `RunResult.hits`) and
  `next_boundary`;
- the `python -m z80_python` command line and `console.parse_number`;
- `z80_python.conformance`: `Manifest` and its parts, `ConformanceHost`,
  `trace_manifest`, `diff_manifest`, the manifest JSON form, and the command line;
- `CommandDebugger` and command result/error values;
- `z80_python.timing`: `instruction_timing`, `InstructionTiming` and
  `AccessTiming`, where in an instruction each of its accesses falls; and,
  added without changing those, `bus_timing`, `interrupt_timing`, `nmi_timing`,
  `halt_timing`, `next_step_timing`, `BusTiming` and `BusCycle` (every T-state
  of a step placed, with the source of its address: the source names, the
  cycle kinds and the `t` convention are part of the contract), and
  `Z80CPU.next_step_kind`; and
- trace comparison values and functions.

The package ships a `py.typed` marker so these annotations are available to static
type checkers. Public dataclass field names, enum values, function signatures, and
documented behavior follow semantic-versioning compatibility rules.

Public immutable values validate their field types and ranges when constructed.
`DebugTarget` is a runtime-checkable structural protocol, so machine hosts need not
inherit a debugger-specific base class.

## Not public

Underscore-prefixed modules, methods, attributes, and helpers are implementation
details. Directly writable legacy CPU register attributes remain supported, but
new integrations should prefer immutable values at API boundaries. JSON dictionaries
produced by methods explicitly documented as versioned evidence are public; an
arbitrary `dataclasses.asdict()` result is not automatically a permanent save-file
format.

## Compatibility policy

- Patch releases fix defects without intentional public incompatibilities.
- Minor releases may add fields or APIs while preserving existing consumers.
- Breaking public changes require a major release and migration notes, with
  one exception: before 1.0, a minor release may break the public surface
  when `CHANGELOG.md` says so under a **Breaking** heading with the
  migration. 0.4.0 does this once, for the callable embedding contract.
- Hardware-fidelity claims remain bounded by the validation and lifecycle scope;
  API stability does not expand those claims.

Development snapshots use a `.dev0` version and are not release promises. Version
0.3.0 is the first PyPI release containing the complete lifecycle, state,
disassembly, debugging, and trace-comparison contracts described here.