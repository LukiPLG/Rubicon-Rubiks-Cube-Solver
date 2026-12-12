# Where calibration belongs

This placement refines the [architecture](README.md) and
[risk assessment](CALIBRATION.md). These are proposed application modules;
the repository implements the motor driver/test, offline experiments, and the
[abstract Pi core](../../RPI/README.md), not the complete runtime below.

Place knowledge with the component that uses it, and enforce constraints at the
last component able to prevent an invalid action. Keep one versioned commissioning
bundle as the source for deployment; the MCU/ESP report the configuration they
actually loaded. The Pi compares this effective configuration with its bundle.
Mirrored metadata is read-only, not a second editable source of truth.

The [placement diagram](calibration-placement.mmd) shows these boundaries and
the configuration identities returned by the embedded devices.

The [revised Pi calibration contract](RPI_CALIBRATION.md) adopts a fixed,
offline-generated logical scan. Only the transmitter receives motor bindings.
The table below reflects that boundary.

Physical harness release also needs `GripperAlignmentPlanner`, consuming logical
face offsets and a calibrated allowed release-target set. Motor bindings remain
private to the transmitter. The actual mechanism requires four sides upward
and leaves U/D free; this removes the mathematical obstruction for arbitrary
hand-scrambled insertion. See [release-pose reachability](GRIPPER_ALIGNMENT.md).

## Responsibility and enforcement

| Point | Authoritative runtime placement | Data and consumers | Enforcement that lowers risk |
| --- | --- | --- | --- |
| Motor-to-face mapping | Pi: private `MotorBinding` injected into `CommandTransmitter` | Bijection of logical face to motor ID; registration version | Transmitter rejects missing/duplicate bindings before dispatch. All upstream commands remain logical; no planner or scanner receives the binding. |
| Electrical direction and step conversion | Arduino `MotorCalibration`, used only by `MotorController`/driver | Per-motor pin mapping, reversal, pulse conversion, ramp/profile; effective profile ID reported to Pi | MCU checks motor/angle/profile compatibility before pulses. Only the Pi transmitter holds the calibrated logical-clockwise-to-signed-API mapping; validate the composed behavior to avoid double reversal. |
| Physical opposite pairs | Arduino `MotorController` | Allowed physical pair IDs and measured `PairCapability`; read-only mirror inside Pi transmitter | Logical grouping can use abstract opposite faces; transmitter checks physical support; MCU independently rejects disallowed pairs. Keep pair optimization disabled until measured. |
| Cube color scheme and insertion orientation | Pi `AssemblyRegistration`, loaded at session registration | Color-to-logical-face map, cube/mount identity, hidden-center labels | Require a registered mount before interpreting/solving. Keep raw measured colors separate from logical labels. |
| Gripper reference pose | Private Pi motion adapter inside transmitter; any sensor readings originate on MCU | Known/unknown per shaft, offsets, registration method | The adapter updates physical offsets from completed commands; executor retains only logical state. Unknown or fractional pose blocks pose-dependent scanning until supported recovery. MCU also enforces any local motion constraints it can evaluate. |
| Geometric camera calibration | Pi `CameraModule`/`FaceInterpreter` | Image dimensions/transforms, regions, current facelet positions, tolerances | Validate image/profile identity and image registration before classifying. ESP reports settings but does not assign cube positions. |
| Gripper occlusion and clearance model | Offline generator qualification plus camera sample map; physical restrictions enforced by transmitter/MCU | Valid samples by capture pose; permitted paths/poses | Start with a conservative always-clear mask if adequate. Check full motion clearance, not only endpoints. Runtime loads qualified capture samples; it does not regenerate the scan or bypass local MCU restrictions. |
| Coverage and restoration | Offline generator; Pi `ScanConfiguration` loader and `ScanAssembler` | Offline permutation model and witnesses; fixed capture maps and logical-move ledger at runtime | Refuse incomplete/stale plans; preserve capture boundaries during optimization. Scan reconstruction must not depend on Kociemba producing a solution. |
| Color model and quality thresholds | Pi `FaceInterpreter`/observation fusion | Photometric profile, per-color evidence, rejected samples | Return UNKNOWN/conflicts rather than forced labels. `CubeValidator` checks legality independently; legality is not evidence of correct sampling. |
| Sensor exposure, buffering and freshness | ESP `CameraServer`/`CameraDriver` | Sensor settings and acquisition-policy ID, capture evidence/status, request correlation | Server obtains a verified post-request frame or returns failure. This guarantee cannot be implemented solely in the Pi HTTP client. |
| Mechanical settling and exclusive capture | Pi `AlgorithmExecutor` plus `CubeReadout` | Settling policy by completed move/profile; robot revision | Executor grants an idle capture barrier after completion and settling. Hold a motion lock through image acquisition; reject images from other revisions. |
| Pulse execution bound | Arduino motion profile; Pi `CommandTransmitter` uses reported bound | Maximum command duration and protocol margin | Derive timeouts from effective profiles; do not use the mechanical-settle delay as a serial timeout. |
| Duplicate protection and reset | Arduino `ExecutionState` plus Pi `CommandTransmitter` | Session ID, sequence, last payload/result | MCU suppresses duplicates; Pi never converts a missing reply into a new movement ID. A reset invalidates prediction rather than silently resuming. |
| Physical state trust and recovery | Pi `AlgorithmExecutor`/`RobotState`; application selects the supported recovery workflow | Distinct protocol/session state, PREDICTED/OBSERVED/UNKNOWN physical trust, observation revision | A HELLO or DONE cannot mark physical pose observed. Cancel dependent plans after uncertain motion; require manual registration/rescan or validated sensing. |
| Compatibility and invalidation | Pi `CalibrationRegistry` at the composition boundary | Immutable `CalibrationBundle`, dependency IDs, evidence/validation status | Check dependencies when constructing services and at plan/image boundaries. Change active profiles only while idle; invalidate affected artifacts. |

The solver should receive only a validated logical `CubeState` and return logical
moves. It should not own camera ROIs, UART timeouts, pin numbers, motor zeroes or
calibration recovery. This keeps solver replacement from changing hardware behavior.

## Suggested source boundaries

`RPI/domain`, `RPI/planning` and `RPI/solver` now implement the abstract core.
Other application paths below remain proposed:

```text
RPI/
  domain/                  Face, LogicalMove, CubeState, permutation rules
  calibration/             registry, bundle schemas, registration records
  planning/                logical face listings only; no motor bindings
  scan/                    fixed configuration loader and ScanAssembler
  execution/               AlgorithmExecutor, RobotState, recovery states
  communication/           CommandTransmitter, private MotorBinding/pose,
                           UartTransport, FrameCodec
  vision/                  EspCameraClient, image registration, FaceInterpreter
  solver/                  KociembaAdapter, Scrambler
  application/             composition and scan/solve/scramble workflows
Assets/Kod/Arduino_main/
  MotorController.*        command validation and driver wrapper
  RobotCalibration.h       generated/validated local motion configuration
  CommandInterpreter.*    command dispatch
  Protocol.*               bounded framing, integrity and execution IDs
ESP32/
  CameraServer.*           request handling, local capture barrier
  CameraProfile.h          deployed sensor/acquisition configuration
calibration/
  bundles/                 versioned commissioning source; no invented defaults
  evidence/                measurements, images, conditions, acceptance results
```

Generate the local firmware configuration and Pi-readable metadata from the
same commissioning bundle. Compare effective IDs in READY/INFO on Arduino and
capture metadata on ESP. Physical switch settings still require measurement;
matching file hashes do not establish hardware calibration.

The experiment stays in `experiments/scan_coverage/`, with independent move
fixtures/checks in `tests/scan_coverage/`. It is evidence for an offline scan
configuration generator, not firmware and not an automatic hardware motion routine.

## Order of runtime gates

1. `CalibrationRegistry` loads a compatible validated bundle; MCU and ESP report
   their effective settings and capabilities.
2. `AlgorithmExecutor` registers the mount and gripper pose, establishes a live
   command session, and owns exclusive motion access.
3. The scan configuration loader checks the cube convention, logical view
   contract, fixed capture maps and offline qualification. The transmitter checks
   its own hardware binding and physical readiness independently.
4. For each step, MCU validates commands; executor records completion and waits
   for settling; ESP enforces fresh acquisition while the motion lock is held.
5. Pi validates image association/settings, samples reliable regions, and maps
   observations back through the completed-move ledger.
6. On normal completion, restore the initial arrangement and validate the full
   cube. On uncertain motion, invalidate predictions and enter recovery.

## Physical camera placement implied by the experiment

Software ownership cannot resolve an obstructed view. The
[coverage experiment](SCAN_COVERAGE.md) compares hypothetical masks, not measured
camera positions. Under its ideal turns, one stable corner position plus one
stable edge position is sufficient, so an unobstructed whole face is not required.
More visible positions reduced moves in the tested listings.

The preferred camera faces the UFR corner and sees only that corner and the
three incident edges. Use a nine-position mask at most: U9,R1,F3 on the corner;
U6,R2 on UR; U8,F2 on UF; F6,R4 on FR. If some surfaces are unreadable, the
tested six- and four-position subsets also achieve complete ideal coverage,
with longer listings. Do not substitute the old full-three-face mask for this
restricted view: its six-command scan result is inapplicable.

Register a separate image sampling region for each readable sticker surface,
including the two surfaces of an edge when both are used. Keep sampling regions
inside the colored surface rather than centered on the geometric edge or vertex,
where a sample would mix colors. Keep remote corners and covered centers out of
the mask. The offline generator compiles these sample choices into the fixed scan
configuration; runtime scanning does not choose alternate views or moves.

Check gripper occlusion throughout motion, pixel resolution, focus, reflections
and mounting rigidity. These mask results establish mathematical coverage, not
measured visibility. Use a rigid camera/light mount and validate each intended
sample at the actual capture poses.

The experiment does not model CAD, collisions, optical projection, lighting,
missed steps or UART. Its move counts are witnesses, not minimum-length proofs
or calibrated motor-number commands.
