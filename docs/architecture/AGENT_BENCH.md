# Persistent hardware bench with camera observations for the agent

Design proposal updated **2026-11-12**, following the user's clarification that
hardware is connected during most development sessions and the agent should use
a camera feed for validation. This extends the [validation regime](VALIDATION.md);
the controller, camera bridge and tool interfaces below are not implemented.

The [repository working agreement](../../AGENTS.md) and [operator review
flow](../validation/WORKFLOW.md) apply immediately: when unresolved physical
uncertainty affects an action, report it, stop dependent hardware actions and
initiate review in the current chat. Continue independent offline work and non-disruptive
exploratory camera observation while awaiting the operator's decision. A snapshot
of unverified freshness is not itself a review incident or proof of current state.

## 1. Normal development loop

Use the robot and an authorized procedure to answer hardware questions during
everyday development. The operator-commissioned attended safe-mode procedure
supports testing motion scripts within its scope. Keep mathematics, algorithm
exploration, exhaustive properties and large fault campaigns offline. The
following describes the proposed instrumented bench loop; the existing attended
procedure does not require the proposed observation interface:

1. Change one behavior and run its focused software checks.
2. Build/deploy the changed component; record the exact candidate identity.
3. Acquire the bench and check the required cube/shaft conditions and operating
   envelope using evidence appropriate to the scenario.
4. Run a short named scenario with a move/time budget through the bench controller.
5. Collect settled post-test images, intermediate recording, serial trace and
   deterministic measurements. The agent inspects the actual returned evidence.
6. Accept the tested behavior only when required evidence establishes it. If
   the physical result is uncertain, preserve first-failure evidence and review
   before any action that depends on resolving that uncertainty. Missing evidence
   for a claim alone leaves it unverified.

Start with single commands and inspected checkpoints. Expand to short sequences,
scans and solve/release workflows as each capability is commissioned. Hardware
availability makes feedback frequent; it does not require the complete endurance
suite after each edit.

Example: after changing direction conversion, test one visible logical quarter
turn against an asymmetric reference and observe the layer and gripper separately.
Check the measured displacement and expected visible sticker change before
restoring. A turn followed by its inverse could conceal a wrong direction.

## 2. Camera arrangement

Recommend **two camera roles** from the start:

| Role | View and consumer | Evidence it supplies |
| --- | --- | --- |
| Production scan camera | Existing planned ESP corner view; consumed by the Pi scan application | Actual sticker samples, acquisition behavior, image geometry, classification |
| Bench observation camera | Rigid wide view of the cube, grippers and relevant mechanism; frames delivered to the development agent and measurement code | Before/after motion, visible shaft/layer alignment, gross interference, startup behavior and test context |

A separate observation camera is a recommendation, not an existing hardware fact.
The production camera can provide the initial agent view, but the architecture's
narrow UFR view cannot establish unseen gripper poses or whole-cube solvedness.
Use additional angles, mirrors, temporary measurements or attended inspection
for required observations it cannot cover. Record those checks as unverified
until the evidence exists; a second camera also needs a measured visibility map.

Mount an asymmetric reference on the fixed frame, and distinguish observations
of grippers from observations of the actual cube layers. Markers on a shaft alone
cannot detect slip between shaft and cube. Keep added markers away from production
color-sampling regions and clear of mechanical paths; qualify the test fixture's
effect on the mechanism and images.

OpenCV provides marker detection and camera calibration that can support repeatable
measurements. Calibrate distortion and view geometry, then validate measurement
error against an independent reference before using angle or pose thresholds.
The use of these tools here is a proposed fixture design, not proof of this
robot's accuracy. [ArUco markers](https://docs.opencv.org/4.x/d5/dae/tutorial_aruco_detection.html),
[camera calibration](https://docs.opencv.org/4.x/dc/dbb/tutorial_py_calibration.html)

| Claim | What the agent's camera can establish |
| --- | --- |
| Correct face and direction | Visible asymmetric layer displacement, with a registered reference and adequate resolution |
| Final angular alignment | Calibrated layer/gripper measurements with stated uncertainty and sufficient visibility |
| Full cube solved | Only faces actually observed; complete certification needs all required faces or a separately validated complete readout |
| All side grippers at release angles | Only grippers observed and registered; hidden ones require another observation |
| No interference throughout a move | Only within qualified views, exposure and temporal coverage; sparse frames cannot certify the full path |
| Correct pulse count/timing | Requires electrical observation; ordinary bench video does not establish this |
| Safe withdrawal | Actual qualified withdrawal procedure; a favorable still image alone is insufficient |

Choose frame rate, exposure and camera placement from the motion being measured.
A normal preview may show the endpoint while missing most of a short move.
Do not infer continuous clearance or a missed-step rate from that preview.

## 3. Deliver evidence to the agent

Provide both a live preview for context and a tool interface that returns
inspectable images/recordings. A stream URL by itself does not establish that the
agent has received or inspected any particular frame. Serve original frames and
separate annotated overlays through the same owner that manages acquisition;
observation must not consume buffers or change settings behind the scan client.
These are proposed evidence-interface requirements, not prerequisites for taking
a non-disruptive exploratory snapshot with today's camera. Label unproven
freshness and do not treat such an image alone as proof of a current physical
condition or validation claim; coordinate access with any active capture. The
operator's commissioned attended safe-mode procedure can assess moves without
making camera freshness a blanket precondition; see the
[working procedure](../validation/WORKFLOW.md#1-scope-and-preflight).

Keep a bounded recording buffer, with pre-command, motion and settled post-command
segments retained for each scenario. Return checkpoint images immediately; fetch
longer recording segments for diagnosis. Measure recording load and transport
latency before relying on simultaneous scan capture and bench recording.

Suggested tool contracts, to implement independently of any specific AI provider:

| Operation | Returned information / behavior |
| --- | --- |
| `bench.status()` | Devices, candidate/profile IDs, bench owner, qualified capabilities, registered physical state, available observation views |
| `bench.observe(...)` | Fresh correlated image set, original/overlay artifact references, visibility and measurement results; no motor motion |
| `bench.run_scenario(name, parameters, budgets)` | A validated named test on the exact candidate; bounded commands, checkpoints, trace and terminal result |
| `bench.get_evidence(run_id, checkpoint)` | Original frames, crop/overlay, metrics, relevant recording segment and raw trace for a completed checkpoint |
| `bench.inhibit_motion()` | Stops further dispatch and requests the independent bench inhibit; report its acknowledged state and mark pose unknown when appropriate |

Each observation should carry: run/scenario/checkpoint IDs, camera identity and
restart identity, frame ID, acquisition-policy/calibration IDs, freshness evidence,
host receipt time, expected robot revision, candidate identity, image dimensions,
visible targets and measurement uncertainty. Relate it to command session/sequence
and the local event timeline. Do not compare timestamps from different device
clocks as if they shared a time base. A host receipt time alone cannot prove when
the image was exposed.

Acquisition must retain the [freshness and capture barrier requirements](VALIDATION.md#ground-truth-and-camera-freshness)
for each view used as evidence. The agent's observation feed must also detect
frozen/replayed frames; a live-looking UI or repeated GET does not establish
freshness. Test feed failure explicitly by freezing, delaying, disconnecting and
replaying observations. Reject old/wrong-revision evidence; keep the result
inconclusive when a required view is unavailable.

## 4. Who judges a test

Give the agent explicit expectations and actual evidence, while keeping three
outputs separate:

- **Measured result:** a repeatable check, such as observed layer angle with
  uncertainty, independently expected visible sticker positions, or pulse count.
- **Agent assessment:** visual interpretation and proposed diagnosis, tied to
  frame IDs/crops. Useful for spotting an obstruction or explaining a mismatch.
- **Unverified conditions:** hidden targets, uncertain image freshness, motion
  between frames, or measurements outside the calibrated view.

The agent must report unresolved physical doubts affecting actions and initiate
operator review. It can propose the next bounded diagnostic test, then execute
only within the review's scope. Missing evidence for an outcome is reported as
unverified; it does not automatically make a separate test unsafe.
Its statement that a video looks correct should not silently replace a missing
measurement or certify hidden parts. During initial commissioning, compare its
assessments and automated visual measurements with labelled cases and attended
inspection. A prompt, model or detector change needs replay against those cases.

Use explicit scenario outcomes: `PASS`, `FAIL`, `INCONCLUSIVE`, and
`RECOVERY_REQUIRED`. Required missing evidence prevents PASS. Keep the protocol
state, physical trust and camera observation state separate: a visible UFR corner
cannot upgrade the entire cube/shaft configuration to observed.

## 5. Bounded autonomy and observation loss

The bench controller owns motion and all device sessions. The agent chooses named
scenarios and parameters within commissioned limits. It cannot bypass ownership,
clear an unknown physical state, increase the supervisor's envelope, or declare a
measurement valid by changing the candidate software alone.

Keep motion inhibited while editing/flashing and recheck the idle-on-boot image
after deployment. If a required camera feed becomes unavailable, stop dispatching
dependent commands. A validated independent supervisor determines whether to
finish the current bounded move or inhibit immediately, according to the mechanism's
qualified policy; then mark any affected pose uncertainty and require recovery.

Do not depend on the AI response time or video latency for collision prevention
or emergency stopping. Those functions require local, independently validated
controls. Initial agent-driven tests can be attended; unattended loaded motion
remains a separate capability to commission.

Keep the bench lease during diagnosis and review so another process cannot move
the robot between the inspected image and the next action. The operator's response
does not prove the physical state: recheck readiness and gather fresh evidence
before resolving the concern. At run end, retain evidence, close the lease, and
leave drive inhibited according to the fixture lifecycle.

## 6. First useful implementation

Implement a small vertical slice: bench ownership, idle-on-boot firmware,
fresh camera snapshots to the agent, raw serial recording, and one bounded
single-face test with an asymmetric visible reference. Show the pre/post images,
measure the actual turn, and report which observations remain unverified.

Add calibrated tracking and multi-view coverage as needed, then extend the same
interface to a fixed scan, solve and four-side release. Keep every failed run as
replayable evidence. A dashboard or continuous preview can help navigation;
correlated images and explicit verdicts make the bench usable for development.
