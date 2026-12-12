# Raspberry Pi calibration with a logical cube and a fixed scan

This revision adopts the intended boundaries:

- Processing uses a canonical abstract cube and logical face turns.
- The scan listing is generated and verified offline, then loaded as configuration.
- Only `CommandTransmitter`, including its private motor adapter, receives the
  face-to-motor binding. No planner, scanner, solver or cube model receives it.

The Pi's calibration is consequently concentrated at the camera input and motor
output. Cube mathematics needs correctness checks rather than physical tuning.

The U-shaped harness release requirement adds logical face-turn offsets and a
`GripperAlignmentPlanner`, without exposing motor bindings to processing. Register
the valid release-target set through the motion adapter. The actual policy is
R/F/L/B upward with U/D unrestricted; this spans both quarter-turn parities and
is sufficient for every quarter-aligned offset state. Calibrate only the four
side release references for this operation; U/D pose may still matter to scanning
or clearance. See
[gripper alignment and alternative release poses](GRIPPER_ALIGNMENT.md).

## What remains calibrated

| Item | Placement | Effect on processing |
| --- | --- | --- |
| Face IDs, face-local up/right directions, row ordering, clockwise convention | Versioned cube-model contract | A design invariant. Test move permutations and solver conversion; never tune this to compensate for wiring. |
| Auxiliary camera view map | `CameraViewMap`: sample ID → current logical facelet, with face-local orientation | Register the camera against the canonical cube frame. Seeing UFR does not make three image patches interchangeable; each needs its own labelled orientation. |
| Pixel regions, lens/image transforms and alignment tolerance | Camera adapter / `FaceInterpreter` | Calibrate where each named sample is read. This is independent of motor numbering. |
| Color classification and hidden-center reference | Photometric profile plus mount/color registration, consumed by vision/cube assembly | Measure color discrimination and register color-to-face labels. Covered centers need no ROI but still need logical labels. |
| Fixed scan configuration | Offline generation and qualification; runtime `ScanConfiguration` loader | Verify complete coverage, inverse restoration, capture boundaries and compatibility with the logical view. Runtime does not search for moves. |
| Face-to-motor assignment and direction signs | Private `MotorBinding` injected only into `CommandTransmitter` | Translate logical commands at dispatch. Upstream commands/results retain logical identity. |
| Pulse/step/ramp settings | Arduino driver configuration; transmitter checks effective profile/capabilities | The Pi cube model has no step counts. Hardware qualification is still necessary to trust commanded turns. |
| Motion completion, timing and pose readiness | Transmitter/motion adapter, with conservative settle policy in capture coordination | Expose completion/readiness to the core; keep motor IDs, shaft registration and physical duration bounds private to the adapter. |
| Exposure/buffering freshness | ESP camera implementation, checked through camera adapter metadata | A fixed listing still requires every picture to match its capture boundary. |

`MotorBinding` may be assembled at application startup, but should not be handed
to other services. The composition code knows which dependencies to connect;
the internal processing APIs know only logical faces and moves.

## Three separate configuration contracts

1. **Camera configuration:** stable sample IDs, current logical facelet indices,
   pixel geometry, color calibration and capture settings. Its logical view
   contract is separate from its pixel and photometric profile versions.
2. **Scan configuration:** cube-convention version, logical view contract ID,
   ordered logical moves and capture boundaries, per-capture sample-to-initial-
   facelet maps, restoration moves and offline coverage evidence. It has no motor
   IDs, pins, pulse counts or actuator binding hash.
3. **Actuator configuration:** face-to-motor binding, API-angle signs, physical
   profile/capability compatibility and readiness requirements. Only the
   transmitter/motion adapter consumes it.

This is a separation of dependencies, not necessarily three physical files.
Avoid one global calibration hash that forces a new scan whenever a motor cable
changes. The static scan must depend on its mathematical and observation contracts;
the transmitter independently checks its actual hardware contract.

## Fixed scanning and observation mapping

The auxiliary view map says **which current logical positions the camera samples**.
That alone does not say where their stickers were before scanning. Since the
listing is fixed, generate that second mapping offline for every capture.

For example, if a sample named `upper_right_corner` reads U9, at capture zero
it may represent initial U9; after a turn it can represent a different initial
facelet. Each capture's configuration stores the correct initial target.

Runtime processing is then:

```text
load and validate scan configuration
for each configured step, in its configured order:
    execute its logical moves through CommandTransmitter
    wait for completion and settling
    capture and classify the configured sample IDs
    merge sample colors into the precomputed initial facelet targets
execute the configured restoration sequence
insert registered center labels and validate the reconstructed cube
```

No runtime coverage search or path generation is needed. `ScanAssembler` stores
labels, confidence and conflicts; it need not propagate a 54-element permutation
during scanning when the sample routes are already compiled. The general
`CubeState` still supports logical moves for solving, scrambling and predicted
execution state.

Retrying a picture at the same settled step does not change the listing.
Do not skip a failed movement or silently choose a different turn: later sample
maps would be invalid. After a known completed prefix, restoration can use a
precomputed prefix inverse or invert the completed logical-move ledger. That
is bookkeeping, not scan planning. After uncertain physical motion, stop and
recover rather than applying a guessed inverse.

For pose-dependent occlusion, compile the valid sample set at every configured
capture using registered initial gripper conditions. The motion adapter checks
that those startup conditions and allowed moves are satisfied. It does not
expose motor identities to scan processing. A conservative always-visible mask
can remove this dependency if it still gives complete coverage.

## What changes require redoing which work?

| Change | Required action |
| --- | --- |
| Swap motor IDs/cables but preserve correct logical moves | Recalibrate and verify transmitter binding; the logical scan file stays the same. |
| Change electrical polarity / Arduino reversal | Revalidate the composed logical-clockwise-to-physical behavior in the actuator adapter; no cube-model changes. |
| Move ROI polygons while they still read the same named logical samples | Recalibrate pixel geometry and verify registration; no mathematical scan regeneration. |
| Change lighting/color model | Revalidate classification; no geometric coverage regeneration unless samples become unusable. |
| Change camera view, sample-to-facelet assignments or usable samples | Re-register the view and regenerate/requalify the scan and its sample routes. |
| Remount/reorient the cube | Register the color/frame relationship; if the logical camera view changes, also update view/scan contracts. |
| Change allowed motions, clearance, gripper startup requirements or occlusion | Requalify the fixed listing; regenerate if it no longer works. |
| Change speed/ramp | Requalify physical accuracy, duration bounds and settling; logical coverage can remain unchanged. |
| Change cube indexing/orientation convention | Update all logical consumers/adapters and regenerate the compiled scan. This is a version migration, not physical calibration. |

## Architectural effect

The earlier design gave `SideRotationPlanner` the motor mapping and placed
`ScanPlanner` in the runtime path. Both are revised: planning stays logical,
generation is offline, and physical translation occurs inside `CommandTransmitter`.
`ScanTracker` can become the simpler `ScanAssembler` when compiled sample maps
are present. Physical shaft pose can stay in the motion adapter rather than
the abstract cube data structure.

The major risk reduction is containment: changing motors does not change the
camera reconstruction or solver. The remaining principal risk is verifying that
the camera and actuator adapters both implement the **same canonical frame**.
Use an asymmetric labelled reference and known single turns to check that
integration; internal legality tests alone cannot establish it.

The simulated fixed configuration in
[`ufr-corner.simulated.json`](../../config/scan/ufr-corner.simulated.json) demonstrates
this boundary with the nine-sticker UFR view: 13 capture steps, 12 logical scan
commands and 12 restoration commands. It is simulation-qualified, not physically
commissioned. No production Pi scan executor is implemented by this document.
