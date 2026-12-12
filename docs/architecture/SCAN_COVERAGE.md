# Executed scan coverage experiment

Run on 2026-11-11. This is an **offline simulation**, not a hardware scan.
All six center positions are excluded from observation and coverage targets.
The results address observability under supplied masks and ideal face turns.

The preferred physical arrangement is now a camera facing one vertex and seeing
the three incident cube edges, with only that corner visible. Model this as the
UFR corner plus the UR, UF and FR edge cubies. It is narrower than the original
`three_face_rings` baseline, which assumed all 24 non-center positions on three
faces visible. That baseline's six-command result does not apply to this view.

Three variants cover uncertainty about how many sticker surfaces are readable:

| Preferred corner view | Readable positions | Coverage | Scan + restore | Captures |
| --- | --- | --- | --- | --- |
| All surfaces of nearest corner/edges | 3 corner stickers + 6 edge stickers | 48/48 | 12 + 12 | 13 |
| One readable surface per edge | 3 corner stickers + 3 edge stickers | 48/48 | 15 + 15 | 16 |
| One readable surface per visible cubie | 1 corner sticker + 3 edge stickers | 48/48 | 29 + 29 | 30 |

These variants are exact supplied masks, not a geometric camera projection.
The samples are fixed **positions**; face turns bring different initial cubies
into those positions. The model does not assume that the same original corner
remains the only observable corner throughout scanning.

## Results

| Hypothetical case | Corner stickers | Edge stickers | Scan commands | Restore commands | Captures | Arrangement and gripper poses restored |
| --- | --- | --- | --- | --- | --- | --- |
| `front_ring` | 24/24 | 24/24 | 21 | 21 | 22 | Yes |
| `two_face_rings` | 24/24 | 24/24 | 14 | 14 | 15 | Yes |
| `three_face_rings` | 24/24 | 24/24 | 6 | 6 | 7 | Yes |
| `corner_view_nine_stickers` | 24/24 | 24/24 | 12 | 12 | 13 | Yes |
| `corner_view_six_stickers` | 24/24 | 24/24 | 15 | 15 | 16 | Yes |
| `corner_view_four_stickers` | 24/24 | 24/24 | 29 | 29 | 30 | Yes |
| `one_corner_one_edge` | 24/24 | 24/24 | 40 | 40 | 41 | Yes |
| `corners_only` | 24/24 | 0/24 | 13 | 13 | 14 | Yes |
| `edges_only` | 0/24 | 24/24 | 22 | 22 | 23 | Yes |
| `front_ring_front_turns_only` | 4/24 | 4/24 | 0 | 0 | 1 | Yes |
| `front_ring_no_turns` | 4/24 | 4/24 | 0 | 0 | 1 | Yes |
| `covered_centers_only` | 0/24 | 0/24 | 0 | 0 | 0 | Yes |
| `pose_gated_minimal_view` | 24/24 | 24/24 | 63 | 63 | 64 | Yes |

- `front_ring`: all F1..F9 except F5 visible, regardless of gripper pose.
- `two_face_rings`: F and R rings visible. `three_face_rings`: F, R and U rings.
- `corner_view_nine_stickers`: UFR = U9,R1,F3; UR = U6,R2;
  UF = U8,F2; FR = F6,R4. No other corner cubie is sampled.
- `corner_view_six_stickers`: U9,R1,F3 plus U6,F2,R4.
- `corner_view_four_stickers`: F3 plus U6,F2,R4.
- `one_corner_one_edge`: just F1 and F2 always visible.
- `corners_only`: F1,F3,F7,F9; `edges_only`: F2,F4,F6,F8.
- `front_ring_front_turns_only`: only F, F2, F' are permitted. Turning that face
  cannot improve identity coverage beyond its original eight stickers, so the
  planner correctly produces no additional movements.
- `covered_centers_only`: mathematical center sample F5 is ignored; no usable
  non-center data. It does not assume a physically visible center.
- `pose_gated_minimal_view`: synthetic changing occlusion. F1 is usable only at
  F-gripper offset 0; F2 only at offset 1. They are never visible simultaneously.
  All starting gripper offsets are registered at zero in these default cases.

A command is one single-face turn, including a half turn. Restore movements
are the reversed scan sequence with each move inverted. Captures include the
initial observation when usable; no pictures are needed during restoration.
No simultaneous motor-pair optimization is used. These counts are **not claimed
minimum lengths**. A deterministic greedy planner chooses paths to newly visible
sticker identities; different heuristics can change the counts.

## What this establishes

1. With all six faces available for ideal turns, a fixed center-covered face view
   is sufficient to observe 48/48 initial movable sticker identities.
2. A single fixed corner sample plus a single fixed edge sample also suffices in
   this model. Reachability was checked for all **576 corner/edge sample pairs**,
   not just F1/F2. This does not include arbitrary mechanical clearance limits.
3. Corner-only or edge-only views are fundamentally incomplete under face turns.
   Negative cases report unreachable initial identities, rather than treating a
   finite unsuccessful random walk as proof of impossibility.
4. More visible positions reduced scan movement for the tested listings. Looking
   toward a cube corner is therefore a candidate physical camera arrangement,
   conditional on actual gripper obstruction, sampling resolution and lighting.
5. Pose-dependent visibility can be represented without pretending that gripper
   occlusion is static. The supplied pose-gated example is synthetic, not a
   measurement of the actual grippers.
6. Every generated scan/restore listing returns all 54 distinct facelet identities
   and registered gripper offsets to their starting state in simulation.

## Method and independent checks

The model constructs facelets using integer 3D positions and outward normals in
URFDLB order. Clockwise turns rotate positions and normals by -90 degrees about
the outward face axis. It tracks distinct **initial sticker identities**, not just
six colors. This prevents same-color repeats from hiding missing coverage.

For each mask, exact reverse breadth-first search computes a path from each
initial sticker position to a usable sample. The search includes gripper offsets
referenced by visibility rules; unrelated offsets are projected out. The planner
combines these routes, records observations at each movement boundary, and emits
a per-sticker first-observation witness plus the inverse restoration listing.

The six geometric quarter-turn permutations were checked in full against the
published numerical [Kociemba facelet move definitions](https://www.kociemba.org/math/CubeDefs.htm).
The local numerical fixture records its source, retrieval date and source hash.
A separate replay uses those reference permutations to verify all observations
and restoration, including **20 legal scrambled initial states**. Other checks
cover invariant sticker types/centers, inverse moves, four-turn identity,
opposite-turn commutativity, invalid inputs, pose gates, and rejection of a
corrupted observation certificate. The preferred nine-sticker mask is also
checked to occupy exactly one corner and its three incident edge cubies.
**14 tests passed** on the updated run, including independent replay for the
three preferred-view variants from the same 20 scrambled initial states.

This establishes consistency with an independent mathematical reference. It does
not independently establish camera coordinates or physical rotation direction.

## Fixed runtime configuration

The [exported logical scan configuration](../../config/scan/ufr-corner.simulated.json)
contains the nine-sticker listing, 13 capture steps with precomputed sample-to-
initial-facelet maps, and 12 inverse restoration moves. It has no motor bindings.
It is marked SIMULATION_ONLY and still requires physical commissioning.
A separate test reconstructs a scrambled starting state by executing only these
configured steps/maps against the independent reference permutations.
See [Pi calibration boundaries](RPI_CALIBRATION.md).

## Reproduction and artifacts

From the repository root:

```sh
python3 -m unittest discover -s tests/scan_coverage -v
python3 experiments/scan_coverage/scan_coverage.py
```

- [Experiment implementation](../../experiments/scan_coverage/scan_coverage.py)
- [Independent checks](../../tests/scan_coverage/test_scan_coverage.py)
- [Published-move numerical fixture](../../tests/scan_coverage/kociemba_reference.json)
- [Full results, capture steps, witnesses and restoration listings](scan-coverage-results.json)

To test measured or alternative masks, supply a JSON list with `--cases`:

```json
[
  {
    "name": "measured_camera_mask",
    "samples": ["F1", "F2"],
    "allowed_moves": ["U", "U2", "U'", "R", "R2", "R'", "F", "F2", "F'",
                      "D", "D2", "D'", "L", "L2", "L'", "B", "B2", "B'"],
    "start_pose": [0, 0, 0, 0, 0, 0]
  }
]
```

```sh
python3 experiments/scan_coverage/scan_coverage.py --cases /path/to/masks.json --output /path/to/results.json
```

The sample labels above are examples, not measured calibration. For conditional
visibility, replace a sample string with a record such as
`{"slot":"F1","requires_pose":{"F":[0,2]}}`.
All listed pose requirements must hold for that sample to be usable.
An omitted `allowed_moves` means all 18 face turns; an empty list means no turns.

The experiment supports fixed permitted move lists and pose-dependent image
visibility. It does **not** support pose-dependent movement prohibitions or
continuous-path collision checking; add those before assessing a constrained
mechanism. It does not model camera projection, gripper dimensions, missed steps,
color classification, frame freshness or communications. The exact measured
mask and allowable motions remain necessary to validate this robot.

## Example complete listings

These are logical face turns in the documented reference frame, not motor IDs.
Do not send them to uncalibrated hardware. Capture at the initial pose and after
all scan moves for these static-mask cases; then restore without capturing.

### `corner_view_nine_stickers` (preferred arrangement)

Scan:

```text
U2 R2 F2 U' U2 R L U2 L U2 B2 U
```

Restore:

```text
U' B2 U2 L' U2 L' R' U2 U F2 R2 U2
```

### `front_ring`

Scan:

```text
U' L U' L U' L R R U U2 R D L U' U2 R2 R' L2 D2 L' U'
```

Restore:

```text
U L D2 L2 R R2 U2 U L' D' R' U2 U' R' R' L' U L' U L' U
```

### `three_face_rings`

Scan:

```text
U2 D2 R2 L2 F2 B2
```

Restore:

```text
B2 F2 L2 R2 D2 U2
```

### `one_corner_one_edge`

Scan:

```text
F2 U F' U F2 U L2 U' F R2 U F' L' F R' U F' F' R U F' U R F' L2 U' F R U F' L' F B2 U2 F' L' U' B R' U
```

Restore:

```text
U' R B' U L F U2 B2 F' L F U' R' F' U L2 F R' U' F U' R' F F U' R F' L F U' R2 F' U L2 U' F2 U' F U' F2
```
