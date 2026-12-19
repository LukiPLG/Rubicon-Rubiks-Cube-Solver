# Abstract cube processing

This package implements the hardware-independent part of the
[robot architecture](../docs/architecture/README.md). Python 3.9 or newer is
required. The domain, planning and solver modules described here operate offline.
The communication adapter is described in the [UART interface](../docs/architecture/UART_PROTOCOL.md).
It does not establish physical-state registration or hardware qualification.

From the repository root:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -e '.[test,solver]'
.venv/bin/python -m pytest tests/core -q
```

The `solver` extra installs the optional, pinned `kociemba` backend. The core
model, validators, scramble and alignment planners use only the standard library.
Without the extra, ordinary model tests still run; the two real-backend tests
are explicitly skipped. Run them explicitly when checking solver integration:

```sh
.venv/bin/python -m pytest tests/core -m solver -q
```

## Use

```python
from RPI.domain import Cube, CubeValidator, LogicalFaceOffsets, MoveSequence
from RPI.solver import RubiksSolver, Scrambler
from RPI.planning import GripperAlignmentPlanner, SideRotationPlanner

cube = Cube.solved()
scramble = Scrambler(seed=42, length=25).record(cube)
scrambled = scramble.moves.transform(cube)
CubeValidator().require_valid(scrambled)

solution = RubiksSolver().plan(scrambled)
solved = scrambled.apply(solution)
assert solved.is_solved

# Example of hand-scrambled insertion with side offsets registered as upward.
# This explicit input is a mathematical assumption, not a hardware measurement.
inserted_offsets = LogicalFaceOffsets.from_mapping({"R": 0, "F": 0, "L": 0, "B": 0})
after_solution = inserted_offsets.after(solution)
release = GripperAlignmentPlanner().plan(solved, after_solution)
assert solved.apply(release).is_solved
assert after_solution.after(release).sides_aligned
assert after_solution.after(release)["U"] is None

# A simulation snapshot; transform checks the exact starting labels and revision.
plan = SideRotationPlanner().compile_logical(scrambled, solution)
assert plan.transform(scrambled).is_solved
```

## Public contracts

| Class | Input and output |
| --- | --- |
| `Face`, `FaceletIndex` | Fixed logical directions, face-local rows/columns and canonical positions |
| `LogicalMove` | One face and 1/2/3 clockwise quarter turns; strict notation parsing and inversion |
| `MoveSequence` | Immutable moves; composition, inversion, optional simplification and `transform(Cube) -> Cube` |
| `Cube` / `CubeState` | Immutable 54 labels; `turn(LogicalMove)` and `apply(MoveSequence)` return new cubes |
| `CubeValidator` | `validate(Cube) -> ValidationResult`; `require_valid` raises `InvalidCubeError` |
| `MovePlanner` | Abstract base class: `plan(Cube) -> MoveSequence` |
| `CubeTransformer` | Structural protocol: `transform(Cube) -> Cube` |
| `RubiksSolver` | `plan(Cube)` / `generate_solution(Cube) -> MoveSequence` |
| `KociembaAdapter` | `solve(facelets54) -> MoveSequence`; optional text backend callable injected in constructor |
| `Scrambler` | Seed/length configured in constructor; `plan(Cube)` / `generate(Cube)` or `record(Cube)` |
| `LogicalFaceOffsets` | Six known/unknown logical offsets; `after(MoveSequence)` preserves unknowns |
| `GripperAlignmentPlanner` | `plan(Cube, offsets) -> MoveSequence` for four-side release; explicit `plan_exact` and `plan_to_any` alternatives |
| `SideRotationPlanner` | `compile_logical(Cube, sequence, capture_after=...) -> LogicalPlan` |
| `LogicalPlan` | Immutable start snapshot, moves, capture boundaries; `transform(Cube) -> Cube` rejects stale inputs |

`RubiksSolver` and `Scrambler` implement `MovePlanner`. Alignment requires the
additional offset input because sticker state cannot determine gripper direction.
`MoveSequence` and `LogicalPlan` satisfy `CubeTransformer` without inheritance.
The real `AlgorithmExecutor` remains outside this package's implemented scope;
`transform` only predicts logical results.

## Cube convention and validation

Serialization is exactly `U1..U9 R1..R9 F1..F9 D1..D9 L1..L9 B1..B9`.
`FaceletIndex` uses 0..53; `FaceletIndex.at(face, row, column)` uses 0..2 for rows
and columns. Global axes are x=R, y=U, z=F. Each face exposes its outward
`normal`, local `right`, local `down` and `opposite`. The U face's local bottom
points toward F; the D face's local top points toward F.

The frame stays fixed. A clockwise turn is viewed directly at that face from
outside. Only U/R/F/D/L/B turns and their `2` and `'` suffixes are accepted;
whole-cube, slice and wide-turn notation are outside this robot's move contract.
The [numeric reference](https://www.kociemba.org/math/CubeDefs.htm) fixes facelet
permutations and cubie membership; tests replay it independently of our geometry.

Labels denote logical solved-face identities, not measured RGB values. Covered
centers are still present at indices 4/13/22/31/40/49. Observed colors must be
mapped into this registered frame before constructing solver input. Construction
checks the 54-label shape/alphabet; `CubeValidator` additionally checks fixed
centers, counts, unique cubies, mirrored corners, corner twist, edge flip and
matching permutation parity. Invalid complete states can be represented for
diagnostics. Partial observations belong in the future scan assembler.

Cube equality compares labels, independent of revision. Every `turn` advances
revision once, including a half turn or inverse turn. `apply` advances once per
listed move; an empty sequence preserves the input. No method mutates an input.
Validity is computed rather than stored as a potentially stale flag.

Both the solver and its adapter validate input and replay the returned solution
before accepting it. Solved input returns an empty sequence without loading the
backend. Missing backend raises `SolverUnavailableError`; failed, malformed,
over-budget or ineffective backend output raises `SolverError`. The adapter uses
the backend's [documented facelet and move notation](https://github.com/muodov/kociemba).

## Offsets and plan boundaries

`LogicalFaceOffsets` are separate from `Cube`: a sticker-identity sequence can
change accumulated face-turn offsets. `None` remains unknown after arithmetic.
Neither a predicted offset nor a revision establishes physical state trust.

Release planning requires known R/F/L/B offsets in integer quarter turns relative
to their registered upward references. U/D may be unknown and remain unknown.
The planner restores every individual sticker, including on an already scrambled
cube; intermediate moves disturb it. Four-side release is reachable in every
quarter-aligned case. All-six exact targets retain the even-parity restriction
and reject unreachable requests with `UnreachableAlignment`. Costs are minimal
within the verified macro library, not globally optimal. See the
[alignment analysis](../docs/architecture/GRIPPER_ALIGNMENT.md).

`LogicalPlan.capture_after` records strictly increasing completed-move counts:
0 means before the first move. Compilation preserves every supplied move and
boundary, and does not automatically simplify or pair commands. Optional
`MoveSequence.simplified()` changes intermediate states and must not cross
capture boundaries. Fixed scan generation remains offline; this compiler does
not search for scan coverage or alter the configured listing.

A plan checks its starting labels and revision, including a changed revision
whose labels happen to be identical. A future hardware executor must also check
session identity, configuration compatibility, physical trust, ownership and
operator-review gates. These domain objects do not authorize dispatch.

## Verification scope

Tests cover the independent 54-sticker permutations, legal and impossible states,
real-backend solutions, seeded scrambles, fixed scan routes without regeneration,
stale plans, unknown offsets and exhaustive alignment reachability. The original
experiments remain independent offline evidence.

Hardware integration is **HARDWARE_PENDING**. No physical correctness, clearance,
turn accuracy, camera visibility or withdrawal is established by these checks.
The [validation flow](../docs/validation/WORKFLOW.md) governs later integration.
