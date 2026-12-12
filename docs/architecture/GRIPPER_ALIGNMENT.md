# Physical gripper alignment while restoring the stickers

The U-shaped motor harnesses must reach release orientations. This is a physical
face-turn winding problem, not a change of camera/view coordinates. A sequence
can temporarily disturb the cube, restore every sticker, and still change shaft
angles modulo 360 degrees. The original suggestion that this always required
disengaging a gripper was too restrictive.

## Actual mechanism: four side grippers constrained, U/D free

The clarified mechanism requires only R, F, L and B to finish upward. U and D
have no release-direction constraint. **This removes the parity obstruction:**
the alignment operation is mathematically implementable for every ordinary
solved cube with known quarter-aligned side-gripper offsets, including cubes
scrambled by hand before insertion.

The release target is:

```text
U: any   R: up   F: up   D: any   L: up   B: up
```

There are 16 full target vectors, containing both parities. A free U or D shaft
can absorb whichever quarter-turn parity the side corrections require. In fact,
one unconstrained face is enough; two provide additional freedom for shorter
plans. Do not physically turn U alone to fix parity: select a complete
sticker-preserving macro sequence that changes it together with the necessary
side offsets.

The offline prototype's
`GripperAlignmentPlanner.plan_side_release({"R": r, "F": f, "L": l, "B": b})`
implements this logical policy. It requires only the four side offsets,
measured in quarter turns relative to each calibrated upward reference. U/D
zeroes are arbitrary computational references, not required measurements.
The returned result contains logical moves and the four required final offsets;
it does not claim particular absolute final U/D shaft positions.

The [implemented Pi core](../../RPI/README.md) exposes this as
`GripperAlignmentPlanner.plan(cube, LogicalFaceOffsets) -> MoveSequence`.
`LogicalFaceOffsets.from_mapping` can supply only R/F/L/B; U/D remain unknown.
The core reuses the verified macro basis with its own domain types and is tested
against the independent numerical fixture. It has no dependency on experiment
modules and performs no physical execution.

Verification covers all 256 side-offset combinations with independent sticker
replay, then all 4096 combinations including arbitrary U/D starting angles.
Every case restores all stickers and ends with R/F/L/B upward. Already-up side
grippers need no moves, regardless of U/D. **Eleven alignment tests passed.**

This is a mathematical and software result. Motor direction calibration,
quarter-turn accuracy, trajectory clearance and actual withdrawal still require
hardware qualification. U/D registration may still be needed for pose-dependent
camera visibility or mechanical constraints, even though release planning does
not require it. The fixed scan configuration remains unchanged.

## Verified example

Execute the following block twice:

```text
R L U2 R' L' U
```

After all 12 commands, every sticker is back in its original position and the U
shaft has accumulated a 180-degree change modulo 360. All other shaft offsets
are unchanged. This preserves an arbitrary starting arrangement, so a solved
cube is solved again at the end. Intermediate arrangements are disturbed.
This is a simulation-verified sequence, not a mechanically qualified routine.

## Reachability limitation

Let each logical face offset be an integer quarter-turn count modulo four.
For a sticker-preserving sequence, the sum of its six offset changes must be even.

Each 90-degree face turn is an odd permutation of the four corners on that face.
A 180-degree turn is even. Restoring all corners requires an even total corner
permutation, hence an even total number of quarter turns. Signed angle choices
and motor direction reversals do not change this parity restriction.

Consequently:

- Rotating one shaft by 180 degrees while restoring all stickers is possible.
- Quarter-turn corrections on pairs of shafts can be possible.
- Rotating just one shaft by 90 or 270 degrees while restoring all stickers is
  impossible using only coupled face turns.

The prototype constructs a verified macro basis and reaches exactly all **2048
even-sum vectors out of 4096** possible six-face offset vectors. Every basis
macro is checked against the independent published facelet-permutation fixture,
not only against the geometry code used to generate cube moves. This establishes
sufficiency as well as the parity-based impossibility condition within the
ideal unconstrained face-turn model.

## Consequence for hand-scrambled insertion

This section describes the earlier, stricter hypothetical requirement of six
fixed release angles. It is not an obstruction for the actual U/D-free mechanism.

The robot is intended to accept cubes scrambled by hand. If all six grippers
start at their single required release angle, an arbitrary inserted scramble
cannot always finish both solved and back at those exact angles.

Counterexample: apply a U turn to a solved cube before insertion, then insert it
with all shafts at their release angles. Solving with U' leaves U offset by 270
degrees. Any alternative solution has the same total turn parity, so an
identity-sticker correction cannot return all six shafts to their initial angles.
A different ordinary solver or longer algorithm cannot fix this restriction.

This differs from a robot that first scrambles a solved cube while starting at
the release pose: the inverse scramble is then a known solution restoring both.

## Alternative release poses

A single changed fixed release arrangement merely changes which states can be
released. To cover all quarter-aligned solved states, the mechanism must allow
release targets of **both total quarter-turn parities**.

| Mechanically allowed targets | Covers all offset vectors mathematically? |
| --- | --- |
| One fixed all-up target | No; only one parity class |
| Each gripper independently up or down, 0 or 180 degrees | No; every target still has the same parity |
| All-up OR all six grippers turned 90 degrees | No; six quarter turns is even |
| All-up OR one specified gripper turned 90 degrees with the other five up | Yes, in the ideal face-turn model |
| R/F/L/B upward, U/D unrestricted (actual mechanism) | Yes; all 4096 starting offset vectors verified |

The last choice is a sufficient two-target set. It does not require every
gripper to accept two release directions. A sideways target is only useful if
the actual mechanism permits cube withdrawal in that pose. This document does
not establish that physical clearance.

Alternatively, a gripper that can retract/disengage and reorient without turning
the cube can break the coupled-turn restriction. Allowing a 180-degree release
symmetry alone does not.

## Component boundary

Add a logical `GripperAlignmentPlanner` between ordinary solving and release.
It accepts per-logical-face offset errors and a set of mechanically validated
release targets. It returns a logical `MoveSequence` or an explicit unreachable
result. It has no motor IDs, pin numbers or electrical direction flags.

`LogicalFaceOffsets` is separate from `CubeState`: stickers and face-turn winding
are different state variables. Update winding from completed logical moves and
register its initial relationship to the physical shafts through the transmitter's
motion adapter. Unknown or partially completed motion invalidates that knowledge.
Only the transmitter continues to consume the physical motor binding.

The release workflow is:

```text
scan → ordinary solve → select reachable allowed release target
     → execute sticker-preserving alignment → verify release conditions
```

The alignment sequence is a normal series of face commands: intermediate cube
states and completion events must still be tracked. Do not claim physical
alignment from a successful mathematical plan alone; pulse completion still
does not detect slip. Qualify clearance throughout these sequences and the
actual withdrawal path for every allowed target.

## Prototype and experiment

- [Logical planner prototype](../../experiments/gripper_alignment/gripper_alignment.py)
- [Independent checks](../../tests/gripper_alignment/test_gripper_alignment.py)
- [Recorded macros, examples and coverage](gripper-alignment-results.json)

```sh
python3 -m unittest discover -s tests/gripper_alignment -v
python3 experiments/gripper_alignment/gripper_alignment.py
```

Eleven tests passed. They check every library macro using the independent
Kociemba numeric fixture, all 4096 fixed-target offset cases, arbitrary-target
examples preserving a scrambled arrangement, unknown-pose rejection, and the
hand-scramble counterexample. Allowing all-up OR F turned 90 degrees covered
**4096/4096** starting offset vectors. Up/down-only and all-six-sideways target
sets correctly reject the odd class.
The actual four-side release policy also covers all 4096 starting vectors,
without registering U/D shaft zeroes for release planning.

The planner minimizes command count only within its verified macro library,
not across all possible cube algorithms. It is a mathematical prototype with
no hardware-control, collision, sensor or mechanical-release guarantee.
