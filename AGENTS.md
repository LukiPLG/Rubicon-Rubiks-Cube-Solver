# Repository working agreement

## Primary rule: hardware correctness

Hardware-driven correctness is the primary acceptance criterion for this robot.
Assume hardware is connected during most sessions and collaborate with the
operator through the current chat. Use camera observations and independent
measurements throughout development. Passing software tests or receiving
`ACK`/`DONE` does not establish that the physical cube moved correctly.

**Whenever hardware-oriented correctness is uncertain, report it immediately,
initiate operator review, and stop dependent hardware actions until the review
authorizes a concrete next step.** Do not silently guess, compensate, retry motion,
or claim success. This is the operator's explicit repository policy.

Read [the validation flow](docs/validation/WORKFLOW.md) before hardware-affecting
work. It defines review triggers, evidence, recovery and completion. Use the
[review template](docs/validation/REVIEW_TEMPLATE.md) when a review is required.
These working rules apply now; the bench controller and automated hardware test
interfaces described in the architecture remain proposed until implemented.

## Start each task

- Inspect the working tree; preserve existing work. Identify the affected logical,
  camera, actuator, firmware, calibration and mechanical contracts.
- Distinguish offline-only work from changes that need physical evidence. Read
  the relevant [validation regime](docs/architecture/VALIDATION.md),
  [agent bench design](docs/architecture/AGENT_BENCH.md), and calibration documents.
- Check any open review, last known physical state, candidate/configuration
  identity, and whether the intended scenario has actually been commissioned.
  Do not inherit a trusted pose or qualification from an unrelated session/build.
- Before hardware interaction, state the bounded scenario, preconditions,
  expected observations, limits and stop conditions. Existing authorization for
  that commissioned scope persists; routine checks within it need no new approval.

## Work and validate

- Use focused software checks, then the smallest relevant commissioned hardware
  scenario on the actual candidate. Keep exhaustive algorithms and fault
  exploration offline. Use the change-impact table in the validation regime.
- Acquire exclusive bench ownership before control, reset, flashing or scan
  acquisition. Inspect fresh, correlated pre/post images and required intermediate
  evidence; a feed URL or an image the agent has not inspected is not validation.
- Keep pulse completion, predicted cube state, observed physical agreement and
  camera visibility separate. Hidden, stale or ambiguous required evidence is
  unverified. A shaft observation alone does not prove a layer turn.
- Use measured profiles and tolerances. Preserve capture boundaries and exact
  completed-command identities. Never invent motor-face assignments, direction,
  opposite pairs, settle times, clearance or recovery moves.
- Do not bypass ownership, motion inhibition, budgets, capture locks or limits.
  Never weaken an assertion, calibration requirement or evidence requirement to
  make a failing hardware run pass.

## Mandatory operator review

Trigger review for unexpected motion/sticker displacement, slip, binding,
possible collision, uncertain completion/reset, unknown required pose, profile
mismatch, missing/stale/occluded required camera evidence, conflicting measurements,
or any other unresolved doubt affecting a physical action or correctness claim.
New or changed physical behavior outside commissioned coverage also needs review
of its concrete diagnostic/commissioning plan before execution.

1. Stop dispatching dependent commands. Use only the existing qualified local
   stop/inhibit procedure; AI/video latency is not emergency protection. If no
   such control is available, tell the operator promptly and request local help.
2. Preserve first-failure evidence and record what is known, predicted and unknown.
   Avoid reset, reflash, power cycling, inverse moves or cleanup that would move
   the robot or destroy evidence before the review permits it. The qualified
   local stop/inhibit procedure takes priority over evidence preservation.
3. Present expected versus observed behavior, evidence links, affected physical
   state, and a bounded proposed next step. Ask for the specific operator check
   or decision in the current chat; use an input tool when available.
4. Wait for the response before dependent hardware work. Silence, elapsed time,
   old approval or a green software suite does not resolve a new uncertainty.
   Continue independent offline analysis, tests and fix preparation as useful.
5. Record the operator's actual response and its scope. Permission to diagnose
   is not a physical PASS. Re-establish required state with fresh evidence and
   complete the agreed validation before resolving the review.

Do not ask for approval of ordinary offline edits or already authorized,
commissioned scenarios without new uncertainty. Documentation and algorithm-only
work can finish with their actual software/documentation evidence; hardware
integration remains pending where applicable.

## Completion and handoff

For hardware-affecting work, record the exact candidate and configuration,
scenario, raw traces/images/measurements, result, open reviews, and final bench
state as described in the validation flow. Report software and physical
validation separately. Use `HARDWARE_PENDING` when required physical evidence is
missing, and `REVIEW_REQUIRED` while an uncertainty review remains open. Claim
`HARDWARE_VALIDATED` only within the tested scope with required evidence and all
associated reviews resolved. Never invent an operator decision or hardware run.

Current offline checks, from the repository root:

```sh
sh tests/motor_driver/run.sh
python3 -m unittest discover -s tests/scan_coverage -v
python3 -m unittest discover -s tests/gripper_alignment -v
```

Run the checks appropriate to the change. Markdown-only changes need link and
consistency checks; these suites do not supply physical qualification.

## Code Review Rules

Flag changes that allow motion after uncertainty, treat `DONE` or a partial view
as physical proof, bypass operator review, lose first-failure evidence, or label
missing hardware checks as passed. Preserve the architectural boundaries:
`MotorBinding` belongs only in `CommandTransmitter`; scan generation stays
offline; four-side release constrains R/F/L/B and leaves U/D unrestricted.
