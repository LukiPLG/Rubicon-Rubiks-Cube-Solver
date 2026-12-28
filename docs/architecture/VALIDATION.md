# Validation regime for the cube robot

Proposal researched on **2026-11-12**. This document defines a staged testing
workflow; the hardware runner and proposed runtime tests are not implemented.
It follows the [architecture](README.md), [calibration ownership](PLACEMENT.md),
[Pi boundaries](RPI_CALIBRATION.md), and [physical risks](CALIBRATION.md).

The repository [working agreement](../../AGENTS.md) and [validation/operator
review flow](../validation/WORKFLOW.md) govern execution now. When unresolved
physical uncertainty affects an action, report it and initiate operator review;
stop dependent hardware actions until the review authorizes a concrete next step.
Independent offline work and non-disruptive exploratory camera observation can
continue. Unverified freshness limits what an image can prove; it does not by
itself prevent a safe-mode test or mean that a motion is unsafe. Assess safety
readiness separately using the applicable procedure and operator observations.
The test layers below supply evidence for that flow; they do not override the
review gate.

Use a **hardware-driven development loop**, with the robot connected during most
sessions and camera observations available to the development agent. Run focused
software checks before bounded tests of the affected hardware interface. Hardware-
facing code can also be implemented and tested offline before commissioning; keep
its physical validation pending rather than treating the implementation as
forbidden. Require independent physical observations before calling an actuator,
scan, or solve hardware-qualified. A passing simulator,
`ACK`, `DONE`, legal cube, or final move/inverse sequence establishes a different
and narrower claim than correct physical execution.

The default setup is a persistent, initially attended bench. The agent can request
test scenarios, inspect correlated camera frames and measurements, and use the
results to choose the next software change. The camera interface and observation
limits are specified in [the agent bench design](AGENT_BENCH.md). Camera access
does not itself establish that unattended motion is qualified. Suggested repetition
counts below are starting commissioning workloads, not demonstrated reliability
or universal engineering tolerances.

## 1. Evidence already available

The following checks were run successfully during this review:

| Existing check | Result | What it establishes |
| --- | --- | --- |
| `python3 -m unittest discover -s tests/scan_coverage -v` | 14 tests passed | Independent move-fixture agreement, ideal coverage/restoration, and reconstruction from the fixed scan configuration |
| `python3 -m unittest discover -s tests/gripper_alignment -v` | 11 tests passed | Sticker-preserving macros and mathematical reachability, including four side grippers upward with U/D unrestricted |
| `sh tests/motor_driver/run.sh` | Native suite passed | Actual driver/sketch behavior against fake Arduino I/O: pulses, pins, direction signals, ramps, pairs, validation, serial controls |

No physical device was opened, flashed, reset, or moved. Arduino CLI was not
available here, so an AVR firmware build was not performed. The Pi application,
production UART protocol, and ESP camera server remain proposed components.
The exported nine-sticker scan remains `SIMULATION_ONLY`: 12 scan commands,
13 captures, and 12 restoration commands.

Before automating serial access, address the current test sketch's
`RUN_ON_STARTUP = true`. It starts motion 2.5 seconds after reset; its README
also warns that opening Serial Monitor can reset the Uno. Automation needs an
idle-on-boot image and a separately controlled motion enable. Setting DTR in
software alone is insufficient: pySerial documents possible RTS/DTR activation
and glitches when a port opens. [pySerial API](https://pyserial.readthedocs.io/en/latest/pyserial_api.html)

## 2. Five levels, with distinct claims

| Level | Real components | Test boundary and primary oracle | Cadence / gate |
| --- | --- | --- | --- |
| **L0: component checks** | Cube mathematics, validators, planners, codecs, actual C++ driver with fake I/O | Independent permutations, protocol vectors, labelled expected results | Every edit; required before merge |
| **L1: software integration and replay** | Pi application modules together; host-compiled MCU parser/interpreter where available | Fake external UART/camera endpoints, controlled clock, independently annotated image corpus | Every relevant edit; required before merge |
| **L2: device integration without robot motion** | Candidate Arduino firmware and ESP camera firmware on their actual boards; Pi runtime on actual Pi when implemented | Motion physically inhibited; independent PUL/DIR observation, real serial/network behavior, optical freshness fixture | During development of firmware/transport/camera changes; required before hardware promotion |
| **L3: loaded motion and scan integration** | Actual cube, six motors, camera, power supply, and candidate software | Layer-angle/sticker observations independent of commanded steps; exact scan ground truth; agent-visible before/after evidence | Focused checks for changes affecting motion, vision or scanning; preflight each bench session |
| **L4: complete operation and endurance** | Entire deployed system | Independently inspected solved cube, release pose, recovery behavior, operational metrics | Short affected workflows during development; full acceptance/endurance before release or after relevant physical changes |

L2 is hardware-in-the-loop for electronics; it does not qualify mechanical
motion. L3 qualifies particular measured profiles and trajectories. L4 verifies
the user workflow. Keep these statuses separate in reports. Commission each
capability progressively before using it in the daily loop; after commissioning,
select focused hardware checks by change impact instead of rerunning the whole
campaign after every edit.

```mermaid
flowchart LR
    A[Candidate change] --> B[Focused L0 and L1 checks]
    B --> C[Select affected commissioned scenario]
    C --> D[L2: board or camera check]
    C --> E[L3: observed turn or scan]
    C --> F[L4: short complete workflow]
    D --> G[Metrics, agent camera evidence and report]
    E --> G
    F --> G
    G --> H{Physical correctness established?}
    H -->|Yes| J[Record scoped acceptance]
    J --> A
    H -->|Evidence missing| U[Report outcome unverified]
    H -->|Physical doubt affects next action| R[Stop dependent actions and initiate operator review]
    R --> K[Scoped operator decision, fresh evidence and revalidation]
    K --> H
    G --> I[Offline replay and regression fixtures]
```

Use **pytest** to orchestrate new Python integration and hardware tests. Retain
the existing unittest and native C++ tests. Pytest supports labelled selection
and fixtures with setup/teardown, making it suitable for explicit device
sessions and test isolation. The levels and hardware gates here are project
recommendations, not guarantees provided by pytest.
[Markers](https://docs.pytest.org/en/stable/example/markers.html),
[fixtures](https://docs.pytest.org/en/stable/how-to/fixtures.html)

Start with a small pytest runner using pySerial, an HTTP client, and structured
reports. **Add labgrid when a shared/network bench needs resource reservation,
power/reset control, or multiple targets.** Labgrid provides resources, drivers,
pytest integration, and a coordinator/exporter/client arrangement; its remote
workflow acquires and releases a named place. It still needs robot-specific
fixtures, motion limits, and observations.
[Overview](https://labgrid.readthedocs.io/en/latest/overview.html),
[distributed setup](https://labgrid.readthedocs.io/en/latest/getting_started.html)

## 3. Tests at the architectural seams

Run real application code through its public interfaces. Replace devices at
`UartTransport` and `EspCameraClient`, rather than mocking every internal
class. Keep `MotorBinding` private to `CommandTransmitter`. Keep scan generation
offline: integration tests must exercise the fixed listing and configured maps,
not substitute a new runtime scan planner.

| Integration | Required assertions | Independent evidence |
| --- | --- | --- |
| Cube model → solver → executor | Solve known legal states; applying returned moves reaches solved state. Reject illegal input and plans for old revisions. | Published move fixtures; do not verify a solution only with the solver that produced it. |
| Logical command → transmitter → MCU | Correct face/sign composition, one outstanding motion, one ledger update per completion, pair capability checks on both sides | Wire vectors plus real parser/pulse output; later an asymmetric physical fixture |
| Offline scan → runtime loader/assembler | Exact capture order; 48 initial movable stickers reconstructed; centers from registration; full and prefix restoration; corrupt/stale configuration rejected | Existing independent permutation fixture plus manually annotated scan captures |
| Executor → capture barrier → camera | Wait for DONE and measured settling, hold motion exclusion throughout acquisition, reject old revisions/profiles/requests | Controlled scheduling in L1; optical stimulus and real logs in L2/L3 |
| Interpreter → assembler → validator | UNKNOWN and conflicts preserved; low confidence cannot silently become a forced legal cube | Held-out labelled photos and intentionally incorrect but legal-looking reconstructions |
| Solver → alignment → release | Sticker state restored; R/F/L/B reach release pose; U/D are free; unknown side offsets block alignment | Independent replay plus actual layer/shaft pose and withdrawal checks |
| Configuration → composition boundary | Reject incompatible effective device profiles; invalidate only affected evidence | Hand-edited mismatch fixtures and real device-reported configuration |

Use a deterministic virtual clock for L1 timeout tests. Parameterize shared
protocol scenarios across a host MCU harness and actual firmware when possible.
Retain device-only scenarios for boot, timing, buffering, and resets. A serial
loopback proves the transport can echo bytes; it does not prove MCU behavior.

### Essential fault scenarios

| Injected condition | Expected behavior |
| --- | --- |
| Bad CRC, malformed field, wrong motor/angle, oversized or truncated frame | No motion; bounded memory and resynchronization at a valid frame. Exercise the proposed 96-byte limit and inter-byte timeout. |
| Split/coalesced serial reads | Parse the same frames regardless of chunking. |
| Lost ACK or DONE; delayed/duplicated reply | Query/retry using the original identity within the same live session; physical pulse count occurs once and the logical ledger advances once. |
| Same session/sequence with different payload; older sequence | Reject without pulses. Repeating HELLO for the current session must preserve deduplication. |
| MCU reset, serial unplug, or interrupted move | Invalidate dependent cube/pose prediction; cancel remaining commands; re-establish communication and require physical recovery. No replay across a lost cache. |
| Camera timeout, 503, corrupt JPEG, wrong dimensions, wrong request/profile, late response | Bounded retry of the same settled capture with a new request ID, or explicit failure; do not advance the scan. |
| Stale but sharp frame; concurrent capture and motion | Reject stale association; enforce the capture lock. A fresh request ID alone must not pass the test. |
| Classification failure after a known completed scan prefix | Restore exactly that prefix if execution remains trusted, including failures during restoration. |
| Motion completion becomes uncertain | Enter UNKNOWN; do not attempt an inferred inverse or automatic solve. |
| Calibration change while active; stale solution/image | Refuse the change until idle or invalidate dependent work according to the declared contract. |

Perform destructive timing/reset fault injection first in L1, then L2 with
motion inhibited. Loaded interruption tests belong to a separately qualified,
attended L3 procedure. Blocking motion in the present design means STATUS can
only be relied on after the conservative maximum move duration plus margin.
A software STOP cannot be an immediate abort for the existing blocking driver.

Hypothesis stateful testing is a useful later addition for protocol/executor
action sequences: send, lose reply, retry, reset, capture, recover. It generates
combinations of actions against invariants; keep those generated sequences
offline rather than allowing unbounded randomized movement on hardware.
[Stateful testing](https://hypothesis.readthedocs.io/en/latest/stateful.html)

## 4. A hardware fixture that an AI developer can use

Treat the robot as one exclusive resource. A bench controller on the development
machine or a small lab computer owns serial, reset/power controls, camera access,
and evidence capture. Test code requests named scenarios; it must not bypass the
controller by opening a second serial port or sending ad hoc motor commands.
The controller must own its interfaces for this separation to be enforceable.

Minimum equipment/procedure for the first bench:

- The actual Arduino/DM556 assembly, ESP camera, and eventual Pi; record stable
  device identities rather than assuming `/dev/ttyUSB0` or an IP is identity.
- A rigid camera/light mount and a registered cube. Use a separate labelled,
  asymmetric reference for mapping and scan ground truth.
- An independent way to observe actual layer displacement: attended reference
  images/angle marks initially, with an agent-visible observation camera from the
  first motion tests; calibrated marker tracking or encoders as needed.
  A shaft encoder alone cannot establish that a slipping coupling turned a layer.
- A logic analyzer or equivalent qualified fixture to count pulses and measure
  timings. Firmware logs alone cannot demonstrate absence of extra pulses.
- An independent means to inhibit/stop drive power suitable for the mechanism,
  operated locally during initial attended tests. Stopping may leave fractional
  angles: treat cube and shaft state as unknown afterward.

Every test declares: required capabilities, initial cube/shaft conditions,
candidate firmware/profile IDs, permitted moves/pairs, maximum commands and
duration, acceptance limits, and observation method. Profiles must be measured;
do not invent a universal speed, settle delay, or angular tolerance.

The fixture lifecycle should be:

1. Acquire the whole-bench lock; reject concurrent application/test sessions.
2. With motion inhibited, verify identity and the idle-on-boot image. Flash only
   when needed; record the binary hash, build flags, and reported effective IDs.
3. Establish the protocol session and verify compatible profiles. A handshake
   establishes communication; it does not establish physical pose.
4. Register/measure the initial cube and required shaft poses. Confirm the test's
   qualified motion envelope and local enable before loaded execution.
5. Obtain a correlated pre-test camera observation, then execute a bounded
   scenario while recording raw I/O, measurements, and images. Acquire a settled
   post-test observation before permitting a dependent scenario.
6. Assess the explicit oracle and publish the evidence to the agent. Keep the
   automatic measurement result, agent interpretation, and unverified claims
   distinct. Save evidence before any recovery action.
7. Restore only when the exact completed prefix and physical conditions support
   it. On uncertainty, stop dependent dispatch, use the qualified local inhibition
   procedure, preserve evidence and initiate operator review. Do not continue the
   next test or attempt recovery until the review scopes and authorizes it.
8. Close sessions, leave drive inhibited, publish the result, and release the lock.

Register cleanup as resources are acquired so partial fixture setup also cleans
up. A pytest finalizer is useful for ordinary cleanup, but cannot guarantee a
stop after process crash, host loss, or a blocked MCU. Future unattended use
requires an independent, validated supervisor with a lease/watchdog and a
mechanism-appropriate stop; current unattended loaded testing is not qualified.

## 5. Concrete commissioning campaign

Run these stages in order. Each stage records evidence and qualifies the
specific tested configuration. A failure stops promotion; it becomes a fixture
for the lower-level regression suite where possible.

| Stage | Starting workload | Acceptance / evidence |
| --- | --- | --- |
| A. Boot and electronics | Reset, reconnect, and power-cycle boards with motion inhibited; execute valid and invalid protocol vectors | No spontaneous pulses at boot/connect; correct framing/rejection/deduplication; real pulse widths, direction setup, counts and duration fit the approved electrical/profile limits |
| B. Six single-face mappings | Observe each face's +90, -90, +180 and -180 result individually; qualify first on a suitable fixture, then loaded | Bijective face mapping and correct signed physical turn in the canonical frame, using an asymmetric reference. Wrong direction must fail even if its inverse would cancel it. |
| C. Loaded repeatability | Initially 20 measured turns per motor per signed angle, then bounded mixed sequences under cold and warm operating conditions | Every observed layer turn fits a clearance-derived angular tolerance and observation uncertainty; no slip, binding or collision. Measure intermediate turns as well as final restoration. |
| D. Camera/lighting/settling | Label actual ROIs and all usable capture poses; collect separate calibration and held-out capture sessions | Correct pixel-to-facelet assignment, confusion/rejection counts by color and pose; measured settling bound with margin. Reject blur, occlusion and ambiguous samples. |
| E. Frame freshness | Initially 100 captures with varied idle intervals and queue pressure, plus injected stale responses | Each accepted exposure follows the local acquisition barrier; any stale injected frame is detected. Preserve timing and optical-stimulus evidence. |
| F. Fixed scan | Ground-truth scans of a solved and several asymmetric scrambled states; initially 10 repeats of one registered state | All 48 initial movable labels agree exactly with independent ground truth, centers agree with registration, and the physical starting arrangement/required shaft pose is restored. Check actual sample visibility at all 13 capture boundaries. |
| G. Solve and release | Initially 20 seeded scramble workflows plus at least 5 independently hand-scrambled insertions | Correct scan, independently verified solved state, four side grippers upward, and actual withdrawal possible. Record the alignment sequence's full trajectory; U/D release angles are unrestricted. |
| H. Recovery and endurance | Required faults followed by documented recovery; longer campaigns across sessions and operating conditions | No uncorrelated/repeated movement, silent state promotion, or unknown-pose continuation. Count outcomes before retries; retain all failures. |

Pair motion is a separate optional qualification after C. Test only actual
opposite pairs, both signs, all allowed quarter/half combinations, and both
assignments of the half turn. Observe both layers, power behavior, clearance,
and settling. Leave pairing disabled until these checks pass; preserve single
move fallback and fixed scan capture boundaries.

### Ground truth and camera freshness

These requirements govern evidence used for commissioning and physical
validation, not permission to acquire an exploratory image. A snapshot with
unproven freshness remains useful for inspection when labeled accordingly; it
does not by itself establish current pose or a physical pass. A qualified camera
is not a blanket prerequisite for motion: establish the relevant safety
preconditions by the applicable procedure and available independent observations.
See the [working procedure](../validation/WORKFLOW.md#1-scope-and-preflight).

Create two complementary datasets:

- **Identity/geometry data:** unique sticker IDs or independently annotated
  reference patterns. Verify which initial sticker each configured sample sees.
  Inspect all faces outside the robot when needed; the production classifier
  and same camera map cannot be their own ground truth.
- **Production appearance data:** normal colored stickers under intended lighting,
  poses, exposure and tolerances. Split by capture session/cube/conditions, not
  adjacent patches from the same frame, to reduce calibration/test leakage.

Measure complete reconstructed-cube accuracy and wrong accepted classifications,
not just average color accuracy. Report rejected scans separately. Cube legality
can detect some errors but cannot prove that a legal reconstruction is correct.
Repeated scans using the same wrong ROI map are not independent confirmation.

Espressif documents continuous acquisition and queued frames with multiple frame
buffers. The frame timestamp is documented as first-DMA-buffer time since boot,
which is not by itself a specification of exposure start. Therefore neither a
new HTTP request nor a newer timestamp alone establishes the project's freshness
contract. Pin the camera-driver version, implement a bounded acquisition policy,
and validate its timing with an independent optical event.
[Driver documentation](https://github.com/espressif/esp32-camera),
[frame structure](https://github.com/espressif/esp32-camera/blob/master/driver/include/esp_camera.h)

For example, a bench-controlled visible marker changes at the camera server's
request barrier and carries an unpredictable per-request pattern. Capture its
transition timing independently and inspect the returned frame for the expected
pattern. Validate exposure/readout timing, allowing for rolling readout; discard
transition frames and require the qualified acquisition margin. A static LED or
checking that two JPEG hashes differ is insufficient. The optical fixture
qualifies the policy; production firmware enforces that policy on every capture.

## 6. Acceptance criteria and confidence

Write criteria before collecting acceptance data. A commissioning record needs
measured limits for layer-angle error, observation uncertainty, settle time,
maximum execution/acquisition duration, environmental envelope, and scan error
and rejection budgets. Unknown limits mean **not yet qualified**, not a pass.

For each promoted candidate require:

- All relevant deterministic component, contract and software integration checks
  pass, including expected fault outcomes.
- Zero observed extra pulses on rejection/deduplication scenarios; zero silent
  reconstruction errors in the acceptance set; zero unhandled uncertainty.
- Exact ground-truth agreement for accepted complete scans, verified physical
  solve/release results, and errors/timings inside measured limits.
- Explicit counts for attempted, accepted, rejected, recovered, failed and
  unverified runs. An unobserved physical result is UNVERIFIED, not PASS.
- Sufficient retained evidence for another person to reproduce and assess the
  claim. A report with missing required observations cannot promote hardware.

Regression detection and statistical reliability are separate goals. For zero
failures in N independent, representative trials, the one-sided 95% binomial
upper bound on failure probability is `1 - 0.05^(1/N)`. This follows by setting
the probability of zero failures, `(1-p)^N`, to 0.05. Exact binomial methods are
appropriate near zero observed failures.
[NIST exact confidence limits](https://www.itl.nist.gov/div898/software/dataplot/refman2/auxillar/exacbici.htm)

| Zero-failure trials | 95% upper bound on failure probability per trial |
| --- | --- |
| 100 | about 2.95% |
| 1,000 | about 0.30% |
| 2,995 | about 0.10% |

Choose the unit before testing: a turn, a complete scan, or a complete solve.
For a target below 1% complete-workflow failure, 299 independent representative
workflows with zero failures would meet this particular bound. These are
calculations, not claims about this robot. Correlated turns in one session,
repeated identical scrambles, unobserved intermediate errors, and changing
profiles do not establish the assumptions. Do not pool fundamentally different
operating conditions without justification. If a workflow has M turns, the
union bound gives at most `M * p_turn` for any turn error when each turn has that
failure bound; scan/solve reliability still needs direct workflow evidence.

## 7. Development loop and CI

An AI developer should have deterministic commands and machine-readable reports.
The workflow is the same for a person or an AI:

1. Declare which behavior/contracts the change affects and add a regression
   scenario using an independently specified expected result.
2. Run the focused L0/L1 checks and replay relevant recorded hardware failures.
   Compile candidate firmware for its actual target when changed, using pinned
   board cores/toolchains and library versions.
3. Select the hardware subset from the change-impact table below and run the
   smallest relevant commissioned scenario on the connected bench. Algorithm-only
   work can remain offline until integration into the robot.
4. Inspect correlated pre/post frames, intermediate evidence, metrics and the
   terminal state through the agent observation interface. Require the result for
   the exact candidate and compatible physical setup before accepting a hardware
   change. If the bench is unexpectedly unavailable, record **hardware pending**.
5. Whenever unresolved physical uncertainty affects an action, report it and open an
   operator review using the working flow. Stop dependent hardware actions; keep
   independent offline diagnosis/fix preparation going. After a scoped decision
   and fresh evidence resolve the concern, rerun affected validation. Preserve
   first failures and convert them into minimized offline regressions.

Keep golden expected states, labelled datasets, and acceptance limits reviewable.
A patch that changes behavior and weakens its acceptance test requires separate
justification. The bench supervisor's motion envelope must not be editable by
the candidate process being tested. Firmware, fixtures, and expected values
should not all be derived from the same newly generated implementation.

Suggested new layout, alongside the existing suites:

```text
tests/
  contracts/               wire vectors, compatibility, MCU host harness
  integration/             Pi workflows, faults, virtual clock, replay
  vision/                  held-out images and complete-scan assertions
  hil/
    conftest.py            lazy device fixtures and exclusive ownership
    test_electronics.py    no-motion board/protocol checks
    test_camera.py         settings, buffers, optical freshness checks
    test_motion.py         observed loaded single/pair turns
    test_scan.py           exact reconstruction and physical restoration
    test_workflow.py       solve, alignment, release and recovery
  fixtures/                immutable expected states and small replay cases
tools/bench/               bounded controller and report/evidence collector
  observation/             camera acquisition, frame metadata and agent evidence
calibration/evidence/      measured limits and qualification manifests
```

Register orthogonal markers such as `hil`, `motion`, `commissioning`, and `soak`.
Test collection, imports, and the default command must never open a device.
Require explicit bench selection and a motion option for tests that move.
Markers alone are not a motion interlock. A selected hardware suite with missing
devices/capabilities must fail or report unavailable; it must not silently fall
back to a simulator. No eligible tests must also fail the promotion gate.

An illustrative CLI contract to implement later (these commands do not exist
yet):

```sh
python3 tools/bench/run.py offline
python3 tools/bench/run.py observe --bench cube-01
python3 tools/bench/run.py electronics --bench cube-01 --require-hardware
python3 tools/bench/run.py smoke --bench cube-01 --require-hardware --allow-motion
python3 tools/bench/run.py acceptance --bench cube-01 --require-hardware --allow-motion
```

Keep hardware access out of ordinary CI jobs. A dedicated bench worker can run
the selected artifact under exclusive ownership; a self-hosted runner is one
deployment option for accessing local hardware. Bench availability and physical
readiness remain separate from a successful software build.
[GitHub self-hosted runners](https://docs.github.com/en/actions/concepts/runners/self-hosted-runners)

With the persistent bench, make the focused hardware check part of the normal
edit/test loop, while its qualified operating conditions hold. Compile/flash only
changed firmware; reuse commissioned hardware and test fixtures across software
iterations. Longer campaigns remain separate from the frequent small checks.
Parallelize offline checks; serialize motion, flashing and scan acquisition on
this robot. Observation recording may continue concurrently through the single
bench owner, provided its measured resource load does not disturb acquisition or
execution timing. The agent must not open competing camera/control sessions.

### Change-impact selection

| Changed part | Minimum affected checks |
| --- | --- |
| Solver implementation or logical planner | L0 independent replay and L1 workflows; a loaded solve smoke before robot promotion |
| Cube convention or facelet permutations | Independent model checks; regenerate dependent scan maps; repeat mapping, scans and complete workflow |
| UART codec, sequence cache, executor or recovery | L1 faults and actual-board L2 vectors; loaded smoke and recovery cases that depend on the change |
| Pin wiring, motor binding or reversal | Actual single-face/asymmetric-pattern checks plus scan/solve smoke; retain logical scan certificate if its contracts are unchanged |
| Microstepping, coupling, supply or speed/ramp | Pulse/profile checks, loaded accuracy, duration and settling; enabled pairs and longer endurance campaign |
| Camera driver, frame buffers or capture settings | Real-camera acquisition/freshness, geometry and classification checks; complete scan smoke |
| Lighting or color model | Held-out appearance data and full-scan accuracy/rejection; geometry/coverage may remain valid if usable samples are unchanged |
| Camera/gripper geometry, usable samples or allowed paths | Re-measure view/clearance, regenerate scan if needed, requalify actual captures/restoration and release trajectories |
| ROI polygons with unchanged named sample positions | Revalidate geometry/classification and scan smoke; mathematical scan routes need not be regenerated |
| Alignment macros or release target policy | Independent sticker/offset replay and actual trajectory/withdrawal qualification |

Changes to test fixtures or acceptance criteria also trigger checks for the
behaviors those fixtures judge. The table is a minimum; interface changes can
require broader integration checks. Keep a dependency graph rather than one
global calibration hash that invalidates unrelated logical work.

## 8. Reports that support iteration

Produce a concise `summary.json` plus JUnit XML and an evidence directory per
run. Record at least:

- Run/scenario IDs; source commit plus dirty/untracked source manifest; candidate
  binary hashes; toolchain and dependency versions; test/harness version.
- Bench/device/cube identities; effective firmware/profile IDs; distinct motor,
  camera, logical-view, scan and mount-registration contracts; their dependency
  relationships; operating conditions and starting physical observations.
- Seed **and actual move listing**; allowed move budget; raw TX/RX with local
  monotonic times, session/sequence IDs and resets; requested and completed moves.
- Original JPEGs and metadata, ROI overlays, per-sample scores and labels,
  ground-truth references, pulse traces and external physical observations.
- Agent-visible before/after frames and recording segments, observation-camera
  calibration and visibility, deterministic visual measurements, and the agent's
  separate interpretation with references to the exact evidence it inspected.
- Measured limits/results; attempts, retries and rejections; first failure;
  predicted/observed/unknown state transitions; recovery and final bench status.

Tag evidence as simulated, actual-board, or observed-mechanical. A useful failure
names the seam, for example: `scan step 7: sample F6 mapped to initial U8;
ground truth R; predicted F; frame and wire trace attached`. Upload large media
as artifacts with content hashes; retain small approved regressions in the repo.

Before each loaded session run a short preflight: compatible profiles, registered
cube/pose, correct single-face direction observations, and one known-state scan
when implemented. Do full commissioning after relevant physical changes.

## 9. First implementation increments

1. **Make the current software baseline one command.** Wrap the three existing
   suites and a reproducible target firmware build; add a report that clearly
   states there is no physical evidence yet.
2. **Create the safe bench entry point.** Idle-on-boot firmware, independent
   motion inhibition, exclusive ownership, known-pose registration, bounded
   scenarios, and raw I/O/evidence collection. Add the observation-camera bridge
   here so the agent can inspect the robot from the first hardware iteration.
3. **Implement UART with its test harness.** Share real parser/interpreter code
   between host and MCU builds; add corruption, duplicate, lost-reply and reset
   tests before relying on robot movement.
4. **Commission one face, then all six.** Establish independent physical mapping,
   accuracy and clearance before full scan motion; keep pairs disabled.
5. **Implement and qualify fresh captures and replay.** Collect annotated images
   and failure cases; verify the view and fixed scan on the actual mechanism.
6. **Add complete solve/release acceptance and longer reliability evidence.**
   Start with attended operation; introduce remote unattended motion only after
   the independent stop/supervisor and recovery conditions are validated.

