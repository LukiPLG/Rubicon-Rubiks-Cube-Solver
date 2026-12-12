# Operator review record template

Copy into an actual run's `validation/runs/<run-id>/record.md` when review is
needed. Follow [the workflow](WORKFLOW.md). Empty fields mean unknown/not yet
recorded, never verified. This template is not evidence of an actual test.

## Identity and current status

- Review/run/checkpoint ID:
- Agent and operator:
- Opened at (date/time with timezone):
- Source commit and dirty/untracked source manifest:
- Candidate firmware/software binary identities:
- Bench/device/cube and configuration/calibration identities:
- Scenario, command session/sequence, move/time budget:
- Change validation: `REVIEW_REQUIRED`
- Scenario outcome:
- Review state: `OPEN`

## Immediate report

- Uncertainty or first failure:
- Expected physical behavior and acceptance limit:
- Observed behavior and measurement uncertainty:
- Known observations:
- Predicted but unconfirmed state:
- Unknown cube/layer/shaft conditions:
- Actions now blocked:
- Last dispatched/completed command and outstanding work:
- Dispatch/inhibit state, how established, and anything unverified:
- Local operator action needed immediately, if any:

## Evidence

- Original pre/post images and required intermediate frames/recordings:
- Frame/camera/checkpoint/revision identities and freshness evidence:
- Visibility limits, occlusion or missing evidence:
- Raw UART/device traces, timing and reset information:
- Independent expected result, measurements and relevant calibration:
- Artifact paths/links and hashes:

## Concrete proposed next step

- Specific operator observation or decision requested:
- Named diagnostic/recovery and why it resolves this uncertainty:
- Preconditions and state registration needed:
- Exact permitted commands/actions and limits:
- Expected observation and pass/failure criteria:
- Stop conditions and qualified local stop/inhibit procedure:
- Evidence to collect before any reset, flash, movement or cleanup:
- Pending request location in the current chat:

## Operator response and execution history

Append entries rather than replacing the first failure or an earlier decision.

- Response time, operator identity and actual response:
- Decision scope, conditions, deferred actions and limits:
- Review state after response:
- Preconditions rechecked and candidate/configuration changes since review:
- Agreed action actually performed:
- Fresh evidence and result:
- New/persistent uncertainty and follow-up request, if any:

## Resolution and handoff

- Concern resolved, deferred or still open, and supporting evidence:
- Required physical state re-established and remaining unknowns:
- Affected acceptance checks rerun and their results:
- Final change validation, scenario outcome and review state:
- Final bench ownership, dispatch/inhibit and cube/shaft conditions:
- Regression fixture/fix and qualifications invalidated or restored:
- Next operator/agent action:
