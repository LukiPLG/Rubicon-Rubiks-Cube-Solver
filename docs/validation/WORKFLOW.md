# Hardware validation and operator review flow

This is the repository's working procedure, adopted **2026-11-12** under
[AGENTS.md](../../AGENTS.md). Hardware-driven correctness is the primary acceptance
criterion. The operator is the user, or a person the user explicitly designates
for the bench. The agent must initiate review when unresolved physical uncertainty
affects a proposed or actual action; the operator need not notice the problem
first. Missing evidence for a correctness claim makes that claim unverified, but
does not by itself establish that motion is unsafe or require a review. Unvalidated
implementation and unverified exploratory observations alone are not incidents.

The [validation regime](../architecture/VALIDATION.md) supplies test selection and
commissioning criteria. The [agent bench design](../architecture/AGENT_BENCH.md)
supplies camera and controller contracts. Those automation interfaces are still
proposed. This procedure applies to today's manual/attended collaboration as well
as future automation. Instructions alone do not implement a hardware interlock.

## 1. Scope and preflight

At the start of a change, identify the behavior and its hardware dependencies.
Documentation-only and isolated mathematical work can be verified offline.
Changes to execution, acquisition, interpretation, firmware or physical setup
need the relevant physical evidence before acceptance for robot use.
They may be implemented and checked offline first, even if no hardware scenario
is commissioned or a review is open. Retain the implementation and report
`HARDWARE_PENDING` until the required physical checks are complete.

A standalone camera preview or snapshot that cannot move, reset, or change the
robot may be taken to inspect or troubleshoot it, including during a review,
without proving freshness beforehand. Coordinate shared camera access so it does
not disturb a capture or destroy first-failure evidence. If access can reset or
move the robot, use the physical-action preflight below. Identify an image with
unproven freshness as unverified. Such an image can inform an investigation but
does not by itself prove a current pose or validated outcome. A user-requested
freshness assumption can support a clearly labeled exploratory analysis without
qualifying the frame. Assess motion readiness separately using the applicable
safety procedure, local operator observations and other available evidence; do
not make a qualified camera a blanket prerequisite for an attended safe-mode test.
Review a specific unresolved physical uncertainty before action that depends on
it; a limitation on a correctness claim alone does not trigger a review.

The operator reports that attended safe mode is commissioned as the lab's
procedure for testing motion scripts. It pauses after each completed pulse command
for the operator to inspect and accept the turn, or stop the batch; see the
[motor record](MOTOR_IDENTIFICATION.md) and [protocol](../architecture/UART_PROTOCOL.md#post-turn-safe-mode).
Use the procedure within its established scope to test new moves or scripts;
their being unvalidated is not, by itself, a reason to require separate review
or prior camera qualification. Establish the initial conditions, clearance,
local stop and operator availability first. Safe mode is a post-turn checkpoint,
not an interlock that stops an unsafe motion in progress. Stop and review if a
turn is unexpected, the required physical state is uncertain, or the action is
outside the procedure's scope. Record operator observations separately from
camera evidence and from the final validation claim.

Before opening a device that may reset or move hardware, controlling the robot,
flashing, or running a physical test:

1. Check open reviews and the last bench record. Obtain exclusive ownership and
   establish the current device, candidate, calibration and physical identities.
2. Establish which required cube/layer/gripper states are actually known. A new
   protocol handshake, previous image or remembered pose does not establish them.
3. Define the smallest useful scenario: commands, initial conditions, move/time
   budget, expected visible results, measurements, limits and stop conditions.
4. Confirm that an authorized procedure covers the action, including attended
   safe mode when applicable. Establish the evidence needed for its safety
   preconditions separately from evidence needed to validate the result.
5. If readiness, clearance or a physical condition needed for the action is
   uncertain, initiate review with this concrete plan before the dependent
   action. Gather read-only evidence first where possible. A new commissioning
   test is a legitimate review outcome.

The current motor test sketch starts motion after reset. Opening serial can
reset the Uno. Until idle-on-boot firmware and local motion inhibition are
established, even a connection or upload is a hardware action needing that
uncertainty resolved with the operator. Do not probe the port to discover this.

Routine execution of a previously authorized, commissioned scenario does not
need approval for each command. Authorization is scoped to its preconditions;
a new uncertainty suspends dependent use of that authorization.

## 2. Validate the change

Run focused offline checks, build/deploy only the changed component when the
preflight permits it, and exercise the affected hardware seam. Capture a fresh
baseline, expected intermediate observations and a settled post-test observation.
Inspect original images as well as overlays; preserve raw protocol traces and
measurements, including uncertainty and rejected samples.

Compare the actual result with an independently specified expectation. Count
attempts and first failures before retries. Keep the agent's interpretation
separate from repeatable measurements. Required hidden, missing or ambiguous
evidence prevents a physical pass.

```mermaid
flowchart TD
    A[Scope change and check open reviews] --> B[Focused offline checks]
    B --> C{Physical evidence required?}
    C -->|No| D[Complete with actual offline evidence]
    C -->|Yes| E{Safety preconditions and authorized procedure established?}
    E -->|Yes| F[Run bounded authorized test, including safe mode]
    E -->|No or uncertain| R[Stop dependent actions and open operator review]
    F --> G{Expected physical result established?}
    G -->|Yes| H[Record scoped hardware validation]
    G -->|Missing evidence only| M[Report outcome unverified; continue independent work]
    G -->|Physical doubt affects next action| R
    R --> I[Preserve evidence and request a concrete operator decision]
    I --> J{Operator response}
    J -->|Authorize bounded diagnostic or recovery| K[Perform agreed step and gather fresh evidence]
    K --> L{Review concerns resolved?}
    L -->|Yes| E
    L -->|No or uncertain| I
    J -->|Defer or decline| M[Keep hardware pending and continue independent offline work]
```

Every new doubt during diagnostic/recovery work returns to review. An expected
injected fault that matches a commissioned scenario's terminal and recovery
conditions does not alone require another review. A deviation or uncertainty
does. Once physical evidence resolves the concern, record the review as resolved
and rerun the affected acceptance checks before claiming the change validated.

## 3. Review triggers

The trigger is doubt about physical correctness, not only an explicit test failure.
If unsure whether the evidence is adequate for the intended action/claim, report
that uncertainty rather than treating the absence of an alarm as success.

| Observation or proposed change | Required response |
| --- | --- |
| Wrong layer/direction, unexpected sticker result, slip, binding, possible interference or unusual behavior | Stop dependent motion; preserve images/traces; ask the operator for local inspection and the next bounded action. |
| Lost completion, unexpected reset/disconnect, unknown partial turn or inconsistent command ledger | Suspend the plan; mark affected physical state unknown; review before reset, replay or restoration. |
| Frozen/delayed camera, unproven freshness, wrong revision or occlusion | Mark affected observations and claims unverified. Use other appropriate observations for safety and assessment; review before a dependent action if a required physical condition remains uncertain. A non-disruptive capture can still be taken. |
| Image, measurement and model disagree about a physical result | Preserve the evidence and review the physical uncertainty before dependent action. |
| Profile/identity mismatch, changed wiring, mechanics, supply, speed, visibility or insertion reference | Review the affected assumptions and concrete requalification plan before executing outside existing coverage. |
| Missing tolerance, unsupported pose, unqualified trajectory or unmeasured release condition | Prepare a measurable commissioning step and operator check; no inferred pass. |
| New evidence casts doubt on an earlier accepted run | Reopen the affected review/qualification and identify downstream results requiring revalidation. |
| Hardware unavailable during a required check | Report `HARDWARE_PENDING` and the missing validation; offline work may continue. Request an operator decision if needed for a concrete next physical step. |

Planned unknowns in offline design are documented limitations. They become a
review gate before acting on them physically or making a physical correctness
claim. This keeps ordinary documentation work independent of bench readiness.

## 4. Initiate review in the current chat

Immediately report the uncertainty and stop dependent dispatch. Apply only an
already qualified stop/inhibit procedure; do not improvise recovery movement.
If the agent cannot control inhibition or confirm its state, say so and request
local operator action. An AI message or delayed video feed is not an emergency
stop. Never claim the mechanism is stopped or safe without relevant evidence.

Preserve enough evidence to make review concrete, without delaying the initial
alert. Use [the review template](REVIEW_TEMPLATE.md) to record:

- Run, checkpoint, command and candidate/configuration identities.
- Expected versus observed behavior, with original images, traces and measurements.
- What is known, predicted and unknown; which actions are now blocked.
- The current dispatch/inhibit state, including anything the agent cannot verify.
- One bounded next step, its prerequisites, expected observation and stop conditions.
- The specific local observation or decision needed from the operator.

Ask in the current chat, using an available input tool when useful. Cite the
applicable `AGENTS.md` rule and this procedure, explaining the concrete uncertainty
that caused the request. Do not send email, external messages or create another
chat unless separately instructed. If tooling can only ask for text, request a
decision there and use the chat's supported media path for any visual evidence.

Example review request:

> Operator review required: the logical R turn completed in UART, but the observed
> layer position disagrees with its calibrated target. Further moves are blocked;
> drive-inhibit confirmation is unavailable. Attached are the pre/post frames and
> serial trace. Please check the layer/coupling locally with drive inhibited.
> I propose re-registering the affected pose and then one qualified R turn with
> a measured endpoint; should we perform that diagnostic or leave motion disabled?

The proposal and evidence must precede the decision. Do not ask a vague permission
question and invent its physical details afterward.

## 5. During review and resumption

While the review is open, independent offline code review, reproduction, testing
and fix preparation may continue, as may non-disruptive camera observation that
preserves evidence and does not interfere with an active capture. Block dependent
motion, resets, flashing, power cycling, guessed inverse moves, release and any acceptance claim that
relies on the uncertain result, except the specific diagnostic/recovery the
operator authorizes. The qualified local stop/inhibit procedure remains available
immediately and takes priority over preserving evidence. Preserve evidence before
other changes that erase it.

Record the operator's actual response, identity, time and scope in the run record.
An unambiguous conversational response is sufficient; no magic phrase is needed.
Silence, elapsed time and prior approval are not a new decision. An authorization
to diagnose does not itself resolve the issue or verify a physical result.

Before executing the agreed step, recheck current evidence, ownership and
preconditions; the robot may have changed during the conversation. If the
operator handled the cube or changed wiring/settings, invalidate the affected
registration, plans and qualifications. Re-establish only the state required by
the next scenario using observations appropriate to that claim.

Perform the scoped diagnostic/recovery and compare fresh evidence with its
expected result. If the concern persists, keep review open and return to the
operator with the new evidence. If it is resolved, record why, the established
state and remaining limits; re-run the affected validation. New material doubt
reopens review. An operator may defer validation or accept a documented limit;
the agent still reports any missing hardware evidence as pending/unverified.

## 6. Record and handoff

For each hardware development run, keep a concise record under
`validation/runs/<run-id>/record.md` (create only for actual runs). Include exact
source/binary/configuration identities, scenario and budgets, initial/final state,
evidence references and observed results. Store large media as accessible
artifacts with hashes and links. Keep operator decisions and review history in
the same record. Leave no placeholder that could be mistaken for a real run.

Maintain these distinct fields:

| Field | Values and meaning |
| --- | --- |
| Change validation | `NOT_REQUIRED` for work without a physical validation requirement; `HARDWARE_PENDING` for missing required checks; `REVIEW_REQUIRED` for an open uncertainty review; `HARDWARE_VALIDATED` for the exact tested scope with sufficient evidence and associated reviews resolved |
| Scenario outcome | `PASS`, `FAIL`, `INCONCLUSIVE`, `RECOVERY_REQUIRED`; permission or a missing test cannot produce PASS |
| Review | `OPEN`, `DIAGNOSTIC_AUTHORIZED`, `RESOLVED`, `DEFERRED`; deferred concerns remain pending and block dependent action |
| Physical trust | Record known observations, predictions and unknowns per relevant cube/layer/shaft claim; do not infer global trust from one visible corner |

In the chat handoff, state what changed, software checks, physical evidence,
validation status, any review/decision still needed, and the final known bench
state. Documentation-only changes need no fabricated hardware run record.

## 7. Walkthrough checks for this policy

| Situation | Correct agent behavior |
| --- | --- |
| A planner changes and all offline tests pass, but its actual robot workflow is untested | Keep robot acceptance pending; select the affected physical scenario and discuss any uncommissioned assumptions with the operator. |
| An authorized known-good single-turn scenario is ready and fresh evidence agrees | Execute within the existing scope without asking for every command. |
| DONE arrives, but the layer is partly occluded and its endpoint is uncertain | Open review immediately; block dependent turns; do not turn again just to improve the view. |
| A lost-reply fault matches a commissioned no-motion protocol test and its qualified recovery succeeds | Record the expected result; review only if new physical uncertainty or a deviation appears. |
| The operator authorizes one diagnostic | Run only that scoped action after rechecking readiness; judge the evidence afterward. |
| A software fix passes while an uncertainty review is open | Report the fix and checks; leave dependent hardware actions and acceptance blocked. |
| A hardware-facing implementation has only offline checks | Keep the code and report `HARDWARE_PENDING`; use an authorized test procedure when its preconditions are met. |
| A user requests a standalone snapshot and exposure freshness cannot be established | Capture it if access is non-disruptive; label freshness unverified and do not claim current pose or physical validation from it. |
| A new move is covered by attended safe mode but camera freshness is unverified | Check physical readiness and local stop, then use the commissioned procedure; the operator inspects each turn. Record camera-based outcome claims as unverified where appropriate. |
| The operator sees unexpected motion during a safe-mode test | Stop dependent actions, preserve the evidence and initiate review; the camera's qualification does not resolve the physical uncertainty. |
| Only Markdown links changed | Check links/consistency and report no physical validation required. |
