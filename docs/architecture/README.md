# Rubik's cube robot: proposed class and communication design

This is a design proposal, not a description of fully implemented software.
It incorporates the six existing motors, a fixed camera, and centers covered by
motor grippers. Scanning uses face turns only.

The [abstract Pi core](../../RPI/README.md) is now implemented: immutable cube and
move types, legality validation, solver integration, scrambling, logical plan
compilation and gripper alignment. Device communication, vision, runtime scanning
and physical execution below remain proposed.

The preferred camera faces one corner, with only that corner and the three
incident edges used for sampling. The experiment includes nine-, six- and
four-sticker variants of this view; it does not assume three full faces visible.

The [detailed calibration and architectural risk assessment](CALIBRATION.md)
defines the measurements, acceptance evidence and configuration dependencies
needed to validate these assumptions.

The [validation regime](VALIDATION.md) proposes component, software integration,
actual-board, loaded-motion and complete-workflow tests, with hardware fixtures,
fault injection, acceptance evidence and change-based regression selection.
The [persistent agent bench design](AGENT_BENCH.md) makes connected hardware and
agent-visible camera evidence part of the everyday edit/test loop.
The [working validation flow](../validation/WORKFLOW.md), required by the root
[AGENTS.md](../../AGENTS.md), makes uncertainty an operator-review gate before
dependent hardware actions or a physical correctness claim.

See [calibration placement and enforcement](PLACEMENT.md) for component ownership
and [the executed scan-coverage experiment](SCAN_COVERAGE.md) for conditional
coverage results and reproducible listings.

The current [Pi calibration boundary](RPI_CALIBRATION.md) uses a canonical
logical cube, an offline-generated fixed scan configuration, and a motor binding
injected only into `CommandTransmitter`. This supersedes the earlier runtime
scan-planning and upstream motor-mapping proposal.

## 1. Existing code and proposed responsibilities

| Device | Existing code | Proposed additions |
| --- | --- | --- |
| Arduino | `Assets/Kod/Arduino_Motor_Test/MotorDriver.h` and `.cpp`: `MotorDriver`, `beginMotor`, `moveMotor`, `moveMotorPair`; test sketch has `MotorPair` and six pin assignments | Framing, integrity checking, typed command parsing, interpreter, motor controller, execution replies |
| Raspberry Pi | `RPI/domain`, `RPI/solver`, `RPI/planning`: abstract cube processing; see [core API](../../RPI/README.md) | Scanning, image interpretation, reliable UART client and hardware executor |
| ESP32 | No implementation found | HTTP camera server capturing a fresh picture for each request |

`Arduino_main.ino` is currently empty. `Arduino_Sample.ino` is a reference
single-motor example. The existing motor API consists of a struct and free
functions; it does not need to be rewritten as a class. `MotorController` wraps it.

## 2. Class diagram: Raspberry Pi

Arrows labelled “uses” are dependencies. Diamonds indicate owned state.
This diagram includes implemented abstract-core classes and proposed integration
classes. The [core API](../../RPI/README.md) identifies concrete Python signatures;
the diagram uses language-neutral names. Data contracts appear in section 5.

```mermaid
classDiagram
direction TB
class RobotApplication {
  +scan() CubeState
  +solve()
  +scramble(seed, length)
  +alignForRelease()
}
class CubeReadout {
  +scan(configuration) CubeState
  +restoreCompletedPrefix()
}
class OfflineScanGenerator {
  <<offline tool>>
  +generate(viewMap) ScanConfiguration
  +verifyCoverageAndRestoration()
}
class ScanConfiguration {
  +logicalSteps
  +captureSampleRoutes
  +restoreMoves
  +logicalViewContractId
}
class ScanAssembler {
  +labels[54]
  +merge(observation, configuredRoutes)
}
class CameraModule {
  +capture(context) ImageFrame
  +interpret(frame) FaceObservation
}
class CameraViewMap {
  +sampleToLogicalFacelet
  +faceLocalOrientation
}
class EspCameraClient {
  +getCapture(requestId) ImageFrame
}
class FaceInterpreter {
  +classify(frame, cameraCalibration) FaceObservation
}
class CubeValidator {
  +validate(state) ValidationResult
}
class RubiksSolver {
  +generateSolution(state) MoveSequence
}
class KociembaAdapter {
  +solve(facelets54) MoveSequence
}
class Scrambler {
  +generate(seed, length) MoveSequence
}
class SideRotationPlanner {
  +compileLogical(sequence) LogicalPlan
}
class AlgorithmExecutor {
  +execute(logicalPlan)
}
class GripperAlignmentPlanner {
  +plan(logicalOffsets, allowedTargets) MoveSequence
}
class LogicalFaceOffsets {
  +quarterTurnsByFace[6]
  +known
}
class RobotState {
  +predictedCube : CubeState
  +completedLogicalMoves
  +trust
}
class CommandTransmitter {
  +execute(logicalCommand) LogicalResult
  +queryStatus(commandId) LogicalResult
}
class MotorBinding {
  +faceToMotor
  +apiAngleSigns
  +physicalProfileId
}
class UartTransport {
  +write(frame)
  +readFrame(timeout) bytes
}
class FrameCodec {
  +encode(message) bytes
  +decode(frame) Message
}
RobotApplication --> CubeReadout
RobotApplication --> RubiksSolver
RobotApplication --> Scrambler
RobotApplication --> SideRotationPlanner
RobotApplication --> AlgorithmExecutor
RobotApplication --> GripperAlignmentPlanner
GripperAlignmentPlanner --> LogicalFaceOffsets
AlgorithmExecutor *-- LogicalFaceOffsets
OfflineScanGenerator ..> ScanConfiguration : produces offline
OfflineScanGenerator --> CameraViewMap
CubeReadout --> ScanConfiguration : loads fixed listing
CubeReadout *-- ScanAssembler
CubeReadout --> CameraModule
CubeReadout --> AlgorithmExecutor
CubeReadout --> CubeValidator
CameraModule *-- EspCameraClient
CameraModule *-- FaceInterpreter
CameraModule --> CameraViewMap
RubiksSolver --> CubeValidator
RubiksSolver --> KociembaAdapter
AlgorithmExecutor *-- RobotState
AlgorithmExecutor --> CommandTransmitter : logical commands only
CommandTransmitter *-- MotorBinding : injected only here
CommandTransmitter *-- UartTransport
CommandTransmitter --> FrameCodec
```

The solver, scrambler and fixed scanner all produce logical face commands.
`AlgorithmExecutor` records completed logical moves and delegates dispatch to
`CommandTransmitter`. Only the transmitter knows the motor binding and converts
a logical command such as `R'` to a motor ID and signed API angle.

`SideRotationPlanner`, if retained, generates only logical face-turn listings.
`OfflineScanGenerator` runs before deployment, not in the runtime scan path.
`CubeReadout` loads a fixed `ScanConfiguration`, and `ScanAssembler` merges
observations using its precomputed initial-facelet routes.

“Bring a side upward” cannot mean a rigid-body rotation with this hardware.
Face turns bring selected stickers into visible positions. Image normalization
is separate from physical motion.

If “upward” refers to aligning the grippers themselves, keep a separate
logical face-offset state. Sticker-preserving algorithms can change shaft
orientations after restoring the cube; the cube may be disturbed during them.
`GripperAlignmentPlanner` generates such logical sequences. Only even-total
quarter-turn corrections are possible. The actual mechanism constrains only the
four side grippers, leaving U/D free; that target set is reachable for every
quarter-aligned offset state, including hand-scrambled insertion. See the verified
[alignment and alternative release-pose assessment](GRIPPER_ALIGNMENT.md).

Optional grouping of opposite logical faces can remain hardware-independent.
Physical pair availability, conversion and fallback belong inside the transmitter;
Arduino independently validates physical pair commands. Capture boundaries in
the fixed scan configuration must be preserved.

There is no whole-cube orientation tracker in this version: the motor-mounted
cube reference frame stays fixed. The offline tool tracks sticker
permutations and compiles the capture mappings. A true whole-cube orientation class would be needed only if a
regripping or rigid-body rotation mechanism were added.

## 3. Class diagram: Arduino and ESP32

```mermaid
classDiagram
direction LR
namespace Arduino {
  class UartReceiver {
    +poll()
    +readBoundedLine() bytes
    +send(reply)
  }
  class FrameCodec {
    +verifyCRC(frame) bool
    +parse(frame) Message
    +encode(reply) bytes
  }
  class CommandInterpreter {
    +validate(message) ValidationResult
    +dispatch(command)
  }
  class ExecutionState {
    +sessionId
    +lastSequence
    +lastPayload
    +lastResult
  }
  class MotorController {
    +execute(singleOrPair) CommandResult
    +isOpposite(a, b) bool
  }
  class MotorDriver {
    <<existing struct>>
    +uint8 pulsePin
    +uint8 directionPin
    +bool reverseDirection
  }
  class MotorDriverFunctions {
    <<existing free functions>>
    +beginMotor(driver)
    +moveMotor(driver, angle) bool
    +moveMotorPair(a, angleA, b, angleB) bool
  }
}
namespace ESP32 {
  class CameraServer {
    +getCapture(requestId) HttpResponse
  }
  class CameraDriver {
    +captureJpeg() JpegBuffer
    +release(buffer)
  }
}
UartReceiver --> FrameCodec : uses
UartReceiver --> CommandInterpreter : delivers valid messages
CommandInterpreter *-- ExecutionState
CommandInterpreter --> MotorController : uses
MotorController "1" o-- "6" MotorDriver
MotorController --> MotorDriverFunctions : uses
MotorDriverFunctions --> MotorDriver : takes configuration
CameraServer --> CameraDriver : uses
```

Use bounded buffers and fixed-size records on Arduino. Keep cube state,
photographs, solution listings and scan plans on the Pi. Arduino receives one
single-motor or opposite-pair command at a time. Validate angles, motor IDs,
configured opposite pairing and pin assignments before sending any pulses.

Motor numbers in the repository are **not yet associated with cube faces**.
The opposite-pair table also contains unassigned entries. Do not guess these
assignments from the array order.

The current motor calls block until pulses finish. A first version can receive
one command, validate and ACK it, execute it, then send DONE. The Pi must wait
for completion before sending another command. Live STATUS processing during
motion or an immediate STOP would require a nonblocking motor implementation;
neither is promised by this design's first version.

## 4. Scanning with face turns and covered centers

The 48 non-center stickers must be observed; all six center labels are supplied
by configuration. Centers do not move under face turns. A gripper does not make
their identities unnecessary: their color assignments define how camera colors
map to the solver's `U/R/F/D/L/B` labels. Record this mapping when mounting the
cube and recalibrate after changing its insertion orientation or color scheme.

The camera may see several strips or faces. Calibrate a list of visible sticker
positions and image regions, excluding occluded centers and grippers. Do not
assume a complete unobstructed 3×3 image is available.
If rotating grippers change visibility, use a conservative mask valid at every
capture pose or a pose-dependent `VisibilityModel`; a fixed sample list is only
valid when those samples remain unobstructed.

1. Load a fixed scan configuration qualified against the canonical cube convention
   and auxiliary logical camera-view map.
2. For each configured capture step, execute its prescribed logical moves through
   the transmitter and wait for completion and settling.
3. Capture and classify the configured sample IDs while holding the robot idle.
4. Merge each sample into its precomputed initial-facelet target. Reject conflicts
   or retry the same settled capture; do not generate replacement moves at runtime.
5. Execute the configured restoration listing. On a known completed prefix, use
   the inverse of that logical prefix rather than the full-list restoration.
6. Insert the registered center labels and validate the complete 54-facelet state.

The cube may be temporarily scrambled while scanning, including when it started
solved. The inverse sequence restores its starting arrangement if every motor
move completed correctly. If it must stay solved throughout, this six-face-turn
mechanism cannot meet that requirement for scanning unseen stickers.

The offline generator must **simulate and prove coverage** of all 48 movable initial
positions for the actual visible sample mask, then prove that the complete
scan-and-inverse sequence is the identity permutation. A capture labelled
“read face R” is insufficient: the visible stickers can originate on many faces.
The offline experiment now provides verified conditional scan listings. No
working physical scan sequence is claimed: camera visibility, clearance and
gripper occlusion have not yet been measured.

On classification failure with known completed moves, the inverse sequence can
restore the starting arrangement. On uncertain execution, do not guess which
inverse moves to run: mark the state unsynchronized and require recovery.

## 5. Data structures

These are language-neutral records; `?` denotes an optional value. They do not
imply that all records are serialized or sent to every device.

| Record | Fields | Purpose / location |
| --- | --- | --- |
| `Face` | enum `U,R,F,D,L,B` | Logical face identity, independent of Arduino pins |
| `FaceletIndex` | integer `0..53` | Position in canonical facelet ordering |
| `LogicalMove` | `face: Face`, `quarterTurns: 1,2,3` | `1` clockwise looking directly at that face; `3` inverse; Pi |
| `MoveSequence` | ordered `LogicalMove[]` | Solver, scrambler and scanning output; Pi |
| `CubeState` / `Cube` | `labels: Face[54]`, `revision`; validity computed by `CubeValidator` | Canonical starting/predicted arrangement; Pi |
| `AssemblyRegistration` | `colorToFace`, `mountFrameId` | Cube/color reference, without motor IDs; Pi |
| `MotorBinding` | `faceToMotor[6]`, `apiAngleSigns[6]`, `physicalProfileId`, pair capabilities | Injected only into the transmitter; physical pair validation also on Arduino |
| `CameraViewMap` | `sampleId → currentFaceletIndex`, face-local orientation, logical contract ID | Logical observation contract; Pi and offline generation |
| `GripperPose` | `quarterTurnOffset[6]: 0..3`, `knownMask[6]` | Private motion-adapter shaft state; not part of the abstract cube |
| `CameraCalibration` | `id`, `samples[]: {roi, currentFaceletIndex}`, `imageTransform`, `colorModel`, `minConfidence`, `settleMs` | Pixel-to-sticker mapping and color classification; Pi |
| `ScanConfiguration` | cube convention, logical view ID, fixed logical steps, per-capture sample-to-initial maps, restoration, coverage evidence | Generated offline and loaded as configuration; no motor binding |
| `ScanAssembler` | `labels[54]?`, `confidence[54]`, conflicts, fixed capture routes | Reconstruct initial arrangement using precomputed maps; Pi |
| `CaptureContext` | `scanId`, `stepIndex`, `requestId`, `stateRevision`, `calibrationId` | Associate image with an idle robot pose; Pi |
| `ImageFrame` | `requestId`, `captureId`, `jpegBytes`, `width`, `height`, `receivedAt`, `context` | ESP image plus metadata attached on Pi |
| `FaceObservation` | `captureId`, `samples[]: {currentFaceletIndex, color, confidence}` | Visible stickers only; centers excluded; Pi |
| `MotorMove` | `motorId: 1..6`, `angleDegrees: -180,-90,90,180` | Private transmitter wire record; Pi → Arduino |
| `Command` | tagged union `Move(MotorMove)` or `Pair(MotorMove, MotorMove)` | Pair must contain physically opposite motors |
| `PlannedCommand` | `logicalMoves[]`, `expectedRevision` | Private transmitter record; upstream identity remains logical |
| `CommandPlan` | `planId`, `startRevision`, cube convention, ordered logical commands | Reject a solution planned for an old cube state |
| `ProtocolEnvelope` | `version`, `sessionId`, `sequence`, `messageType`, `payload`, `crc16` | UART framing and correlation; Pi ↔ Arduino |
| `CommandResult` | `sessionId`, `sequence`, `phase`, `errorCode?` | Accepted, done, rejected, failed or uncertain |
| `ExecutionState` | `sessionId?`, `lastSequence`, `lastPayload`, `lastResult` | Duplicate suppression; Arduino RAM |
| `ScrambleRecord` | `seed`, `generatorVersion`, `moves` | Repeatable scramble; Pi; random-move scrambling, no uniform-random-state claim |

`RobotState` is owned by the executor and remains logical. It updates predicted
cube state and the completed logical-move ledger after reported completion.
`ScanAssembler` uses configured sample routes without runtime permutation planning.
After restoration and validation, install the reconstructed starting state.
Keep revisions monotonic even when the arrangement returns to its starting value.

Only `CommandTransmitter` consumes face-to-motor assignments and signed-angle
calibration. Its private motion adapter handles physical pose readiness and
checks compatibility with Arduino settings. Validate the composed direction
behavior so that Pi sign conversion and Arduino reversal are not applied twice.
The camera adapter independently registers image geometry against the same
canonical cube frame. See [Pi calibration](RPI_CALIBRATION.md).

Canonical serialization is `U1..U9 R1..R9 F1..F9 D1..D9 L1..L9 B1..B9`,
with the facelet orientations defined by the solver's cube net. The six center
positions are zero-based indices `4,13,22,31,40,49`. Camera images must be
normalized to this convention, including mirroring if required; rotating an image
does not imply a physical turn. See the primary implementation's
[facelet definition and cube net](https://github.com/muodov/kociemba/blob/master/kociemba/ckociemba/include/facelet.h).

Validate nine labels of each face including configured centers, unique legal
edge/corner identities, corner twist sum modulo 3, edge flip sum modulo 2, and
matching edge/corner permutation parity. Let the solver adapter perform or
confirm the cubie-level checks. Kociemba describes the relevant cubie identities
and orientation conventions in [The Cubie Level](https://www.kociemba.org/math/cubielevel.htm).

## 6. UART communication contract

Proposed v1: 115200 baud, 8N1, ASCII lines, fixed field order, no whitespace.
Use the UART in both directions: acceptance and execution completion must return
to the Pi. The chosen baud rate matches the existing motor test.

```text
<body>*<CRC16 as four uppercase hex digits>\n
body = 1|<session:8 hex>|<sequence:uint32 decimal>|<type>|<fields...>

HELLO fields: none             # sequence 0; starts a session while idle
READY fields: none             # sequence 0; session established
MOVE fields: motor,angle       # e.g. |2|-90
PAIR fields: motor,angle,motor,angle
ACK fields: none               # accepted, not completed
DONE fields: none              # pulse generation completed
ERR fields: errorCode          # rejected before motion or failed/uncertain
STATUS fields: none            # query the last command using its sequence
STATE fields: phase,errorCode  # IDLE, ACCEPTED, DONE, REJECTED, UNKNOWN
```

Each comma in the field descriptions denotes another `|`-separated field.
For example, the body `1|A1B2C3D4|1|MOVE|2|-90` commands M2 by −90°.
`STATE` uses error code `NONE` when no error applies. HELLO/READY are control
messages, not motor commands.

Use CRC-16/CCITT-FALSE: polynomial `0x1021`, initial value `0xFFFF`, no input
or output reflection, xor-out `0x0000`; check value for ASCII `123456789` is
`0x29B1`. Compute CRC over the body bytes only, excluding `*`, checksum and LF.
Define this once and use identical vectors on both ends.

CRC detects corruption; retransmission provides recovery (ARQ). It is **not
forward error correction (ECC)**. If true ECC is a project requirement, add a
specified error-correcting codec to `FrameCodec` on both devices; it does not
replace framing, sequence numbers or acknowledgements.

Receiver rules:

- Maximum 96 bytes per frame including LF. Reject overflow and discard until
  the next LF. Discard an incomplete line after a configurable 100 ms inter-byte
  gap. Require strict numeric ranges, field counts and CRC before dispatch.
- Start after reset without an active session. The Pi chooses a fresh session ID
  for HELLO. MOVE/PAIR are forbidden until READY. Repeated HELLO with the same
  session is idempotent and must not clear the execution cache. A new session
  starts only while idle and requires the Pi to discard its previous prediction.
- Use monotonically increasing command sequences starting at 1 and only **one
  outstanding motor command**. Do not wrap a sequence within a session.
- Cache the last accepted sequence, its complete payload and result before ACK.
  The same session/sequence/payload returns the cached status and never repeats
  a move. A different payload with the same ID is a conflict; older sequences
  are rejected. Invalid commands produce ERR without motion.
- A corrupt/unparseable frame is discarded; its IDs cannot be trusted. A valid
  but unsupported command can receive a correlated ERR. Typical codes include
  `BAD_VERSION`, `BAD_ANGLE`, `BAD_MOTOR`, `NOT_OPPOSITE`, `SEQ_CONFLICT`,
  `STALE_SEQUENCE`, `NO_SESSION` and `EXECUTION_UNCERTAIN`.
- DONE means pulses finished, not that a sensor verified the actual angle.
  Update the predicted model after DONE and retain that distinction.

On timeout, do not advance the model. After the maximum possible movement time
plus margin, query STATUS for that command. Within the same established session,
retrying the identical command is safe only because duplicate suppression is
retained. A reset loses that cache and can interrupt motion partway: require a
new session and recovery rather than replaying the old movement. This is not an
exactly-once guarantee across power loss. Starting a new session must never
silently resume a previous command plan.

Keep debug logs off the protocol UART, or define a separate framed LOG type.
Do not interleave arbitrary Serial.println messages with protocol lines.

## 7. ESP32 camera communication contract

The ESP32 handles pictures only; it does not need the cube model or solver.

```text
GET /capture?request_id=<opaque Pi-generated ID>

200 OK
Content-Type: image/jpeg
Cache-Control: no-store
X-Request-ID: <echoed ID>
X-Capture-ID: <server-local capture counter>

<fresh JPEG bytes>
```

Capture on each GET, return 503 for capture failure or camera busy, and release
the camera buffer after sending it. A capture ID need only be unique within the
server run; correlate using request ID plus the Pi's scan context. The client
checks the echoed request ID, response status, image decoding, calibrated image
dimensions and timeout. No synchronized device clocks are required.

“Fresh” must mean exposure after a server-local barrier established on request
receipt. Request IDs and HTTP cache headers alone do not establish this: the
camera driver may return a buffered frame. Validate the acquisition policy and
report its identity/freshness status. The calibration assessment details this
requirement and its architectural risk.

The Pi holds the robot idle through capture and image receipt. A retry uses a new
request ID while retaining the same scan step and state revision. Reject stale
responses or observations from another revision/calibration. HTTP transport
failure and low-confidence classification are different errors and can be
retried independently.

## 8. End-to-end sequence

```mermaid
sequenceDiagram
participant App as RobotApplication
participant Scan as CubeReadout + ScanAssembler
participant Cam as CameraModule
participant ESP as ESP32 CameraServer
participant Exec as Executor + UART client
participant MCU as Arduino
participant Solver as KociembaAdapter
App->>Scan: load and execute fixed scan configuration
loop Each configured capture step
  Scan->>Exec: execute prescribed logical moves
  Exec->>MCU: MOVE or PAIR with session, sequence, CRC
  MCU-->>Exec: ACK
  Note over MCU: Send motor pulses
  MCU-->>Exec: DONE
  Exec-->>Scan: confirmed logical moves
  Note over Scan: Record completed logical prefix, then settle
  Scan->>Cam: capture(scan step, revision)
  Cam->>ESP: GET /capture?request_id=...
  ESP-->>Cam: fresh JPEG + correlation headers
  Cam-->>Scan: classified visible sticker samples
  Note over Scan: Merge using precomputed sample-to-initial routes
end
Scan->>Exec: inverse of completed scan moves
Exec->>MCU: restore commands, each awaiting DONE
MCU-->>Exec: completion replies
Exec-->>Scan: restoration complete
Scan-->>App: validated starting CubeState + configured centers
App->>Solver: solve(canonical 54-facelet state)
Solver-->>App: logical MoveSequence
App->>Exec: execute logical solution moves
Note over Exec: Update predicted cube after each DONE
```

## 9. Suggested implementation order and unresolved calibration

1. Map M1–M6 to fixed cube faces; calibrate clockwise signs and opposite pairs.
   Inject motor bindings only into the transmitter; separately register the color scheme and camera view.
2. Implement and check MOVE/PAIR framing, rejection, duplicates and completion
   using the existing driver. Exercise lost ACK/DONE and reset recovery.
3. Implement the facelet permutation model; verify move/inverse identity and
   four quarter-turn identity for every face.
4. Generate the fixed logical scan configuration offline from the visibility mask; verify 48/48
   coverage and restoration in simulation before moving hardware.
5. Add fresh ESP captures, image calibration, classification, merging and full
   cube legality checks. Verify restoration and repeated scans on hardware.
6. Add the Kociemba adapter, solver execution and repeatable scrambles.

The design is ready to guide implementation. The actual scan listing, color
thresholds, motor-face mapping and settling times require the assembled robot.
No firmware behavior or hardware performance is changed by this document.
