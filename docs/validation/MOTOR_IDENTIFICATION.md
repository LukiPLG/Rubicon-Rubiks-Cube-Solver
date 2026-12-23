# Motor identification record and review

The operator has now explicitly confirmed actuator verification for the current
profile in chat. The scan accepts the operator's `COMMISSIONED` status. This
records operator verification without an independently measured hardware pass.
Scan geometry and the starting pose remain separate requirements.

## Current operator report

In the current chat, the operator reported that the actuator direction signs
are correct, stated that the actuators had been commissioned, and requested
that the actuator profile be commissioned. The current profile contains six
direction signs and its status is `COMMISSIONED`. The scope, candidate and
physical evidence behind that commissioning have not yet been provided here;
the profile is not marked `BENCH_VERIFIED` by this report. In particular, the
status and the operator's satisfaction do not by themselves resolve the prior
binding or Up-motor mismatch. Review remains open pending the operator's current
inspection and the relevant commissioning evidence.

When asked about the earlier binding and Up-motor mismatch in the current chat,
the operator replied, “I confirm those issues have been resolved.” This records
the operator's report; it did not include the current cube/gripper position,
local stop arrangement, or the measurements and candidate identities used to
resolve the earlier issues. Those details and the scan-specific commissioning
remain outstanding before a dependent hardware action.

**Review open:** the operator reported that the cube is wobbly and motors
almost always bind around 45 degrees. The present cube, gripper, driver-inhibit,
and bench-ownership states are not established. Do not start the motor test,
open the Arduino serial port, flash, reset, or attempt recovery motion. Use only
the established local stop/inhibit procedure, if one exists. A manual kill switch
was reported, but its qualification and current state have not been established.

On 2026-12-12, the operator reported in this chat that the kill switch disables
the whole system and that no motors are currently turned. The operator said the
labels should be followed, is obtaining a replacement cube, and explicitly asked
that motor tests not be run for now. This report does not establish the switch's
current position, independent shaft/gripper observations, clearance, or mechanical
qualification. Review remains open; permission to run
offline protocol tests is not authorization for physical action.

Later on 2026-12-12, the operator provided the face assignments in the table
below. They are stored in the [uncommissioned robot profile](../../config/actuator.rubik-rpi.json).
The assignments have not been independently checked against the robot or its
canonical U/F frame; all clockwise direction signs remain unknown. Logical
clockwise turns cannot be used until the relevant signs are established.

The operator subsequently requested a script for commissioning a face rotation
with the cube removed. They report the grippers have clearance for 90, -90 and
180 degree turns and that they can observe a marked gripper and operate the kill
switch. They requested any face, including coordinated opposing-face pairs, and
identified the six-motor test as the known-good motor-operation reference. The
actual driver model, microstep setting, measured timing/limits and physically
qualified pair capability were not specified. These reports do not establish
clearance of every actual path or qualify the candidate firmware. The prior review
remains open; a concrete one-command scenario must be reviewed before operation.
The current [face-rotation interface](../architecture/UART_PROTOCOL.md) uses
signed motor-driver angles. The operator-provided mapping and pair behavior
remain physically unverified. The later unloaded diagnostic and the open Up
mismatch are documented in the [run record](../../validation/runs/20261212-up-motor-1/record.md).

## Historical sequence and wiring clues

The six-motor test is absent from this checkout. Its historical source is
available at Git revision `539124d`, file
`Assets/Kod/Arduino_Motor_Test/Arduino_Motor_Test.ino`. The first section ran
M1 through M6, each using +90, -90, +180, +180 degrees, before subsequent
multi-motor sequences. This is historical code behavior, not an authorized or
safe identification procedure for the current machine. It automatically starts
after reset. Opening the serial port can reset the Arduino.

The motor numbers below follow that source's left-to-right schematic convention;
the actual wiring, driver identity, face, direction, and physical state have not
been verified. The schematic says DRV8825 while the historical source calls the
drivers DM556. The drawing shows USB between the Pi and Arduino Uno; the installed
connections are not yet verified.

| Test order | Historical name | Arduino STEP | Arduino DIR | Operator-provided face |
| --- | --- | --- | --- | --- |
| 1 | M1 | D2 | D8 | R — Right |
| 2 | M2 | D3 | D9 | B — Back |
| 3 | M3 | D4 | D10 | F — Front |
| 4 | M4 | D5 | D11 | D — Down |
| 5 | M5 | D6 | D12 | L — Left |
| 6 | M6 | D7 | D13 | U — Up |

The [schematic](../../Dokumentacja/Schemat%20Elektryczny%20Po%C5%82%C4%85cze%C5%84.png)
is a design reference, not evidence that the actual wiring matches it. The
operator can inspect labels and trace wiring without energizing or moving the
machine. Record the observed physical position, evidence, driver model and
confidence separately; do not infer a face orientation or reversal from order.

## Review before any diagnostic movement

The next independent step is a local, non-motion inspection of the current cube,
grippers, wiring, mechanism and switch, and a plan to eliminate the binding. A
future movement diagnostic requires a separately reviewed scenario with exclusive
bench ownership, qualified local inhibition, verified safe mechanics and clearance,
a known starting position, a single bounded command, independent pre/post
observations and a local operator. The direction, angle, limits and stop criteria
must be measured and agreed before any command. The historical multi-move test is
not that scenario. Acknowledgement or a shaft turn alone cannot prove a face turn.
See [the workflow](WORKFLOW.md) and [review template](REVIEW_TEMPLATE.md).
