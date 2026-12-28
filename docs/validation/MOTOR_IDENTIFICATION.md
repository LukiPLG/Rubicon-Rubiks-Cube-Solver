# Motor identification record and review

## Latest operator report — 2026-12-28

The operator reports that the bench was physically verified, that a single turn
was verified in a bench experiment, and that the code was verified at the
current repository revision with the profiles in this checkout. The operator
also states that the lab agreed on safe mode as its procedure for testing motion
scripts. The operator asks for the physical concerns in the repository to be
resolved.

At the time of this report, the checkout was based on commit
`02c03483dda690d7d4bff6f8491793f4382ccb57`; the actuator profile SHA-256 was
`2ef3d7e0baea2069b4fb9159be3eba08cb1a77f8c7387520bc9ac9af983c56c9`, and the
motor port configuration SHA-256 was
`a26211e1f8a56454e667f01c9986ff6ff5487cdbde5500466cb89e64eb0b4360`.
The actuator profile currently has status `BENCH_VERIFIED` despite its ID and
source text retaining an older uncommissioned description. Those values identify
the files seen here; they do not establish the identity of the installed firmware.

In response to a question about the earlier binding and Up-motor mismatch, the
operator confirmed that the current cube and grippers were tested using the
rotate-face script and were confirmed to move okay. The operator states that safe
mode was added as a precaution until extensive testing can be done. Together
with the earlier explicit report that both issues were resolved, this closes the
specific historical review **RESOLVED on the basis of the operator's reported
checks**. This checkout does not contain the raw images, measurements or run
trace from those checks; their precise coverage and the installed firmware
identity are not documented here. No new hardware interaction was performed for
this update.

This resolution is limited to the reported checks. The present cube/gripper pose,
bench ownership and local inhibit state still need to be established for a new
physical run. A complete manual-scan-to-solve sequence is a separate workflow;
its hardware validation remains `HARDWARE_PENDING`. Safe mode pauses for physical
acceptance after each turn but does not by itself establish a physical pass.

## Earlier operator reports and review history

In an earlier chat, the operator reported that the actuator direction signs
are correct, stated that the actuators had been commissioned, and requested
that the actuator profile be commissioned. At that time the profile contained six
direction signs and its status was reported as `COMMISSIONED`. The scope, candidate and
physical evidence behind that commissioning have not yet been provided here;
the profile is not marked `BENCH_VERIFIED` by this report. In particular, the
status and the operator's satisfaction do not by themselves resolve the prior
binding or Up-motor mismatch. At that time the review remained open pending the
operator's inspection and commissioning evidence; see the later resolution above.

When asked about the earlier binding and Up-motor mismatch in that chat,
the operator replied, “I confirm those issues have been resolved.” This records
the operator's report; it did not include the current cube/gripper position,
local stop arrangement, or the measurements and candidate identities used to
resolve the earlier issues. Those details and the scan-specific commissioning
remain outstanding before a dependent hardware action.

**Historical review trigger:** the operator reported that the cube was wobbly and motors
almost always bind around 45 degrees. The present cube, gripper, driver-inhibit,
and bench-ownership states were not established at that time. The instruction was not to start the motor test,
open the Arduino serial port, flash, reset, or attempt recovery motion. Use only
the established local stop/inhibit procedure, if one exists. A manual kill switch
was reported, but its qualification and current state have not been established.

On 2026-12-12, the operator reported in this chat that the kill switch disables
the whole system and that no motors are currently turned. The operator said the
labels should be followed, is obtaining a replacement cube, and explicitly asked
that motor tests not be run for now. This report does not establish the switch's
current position, independent shaft/gripper observations, clearance, or mechanical
qualification. The review was open at that point; see the later resolution above.

Later on 2026-12-12, the operator provided the face assignments in the table
below. They are stored in the [robot profile](../../config/actuator.rubik-rpi.json).
At that earlier point the assignments had not been independently checked against
the robot or its canonical U/F frame and the clockwise signs were unknown. See
the latest operator report above for subsequent verification information.

The operator subsequently requested a script for commissioning a face rotation
with the cube removed. They report the grippers have clearance for 90, -90 and
180 degree turns and that they can observe a marked gripper and operate the kill
switch. They requested any face, including coordinated opposing-face pairs, and
identified the six-motor test as the known-good motor-operation reference. The
actual driver model, microstep setting, measured timing/limits and physically
qualified pair capability were not specified. These reports do not establish
clearance of every actual path or qualify the candidate firmware. The prior review
was still open at that point; see the later resolution above.
The current [face-rotation interface](../architecture/UART_PROTOCOL.md) uses
signed motor-driver angles. The operator-provided mapping and pair behavior
were physically unverified at that point. A prior reference to the unloaded
diagnostic's run record points to a file absent from this checkout.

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

## Preconditions for future physical work

For a future run establish the current cube, gripper, ownership and inhibit
states, candidate identities and the commissioned scenario before opening serial
or moving. A new or changed physical behavior outside commissioned coverage
requires review of its concrete plan. Use independent observations and stop for
unexpected behavior or uncertainty. An acknowledgment or shaft turn alone cannot
prove a face turn. See [the workflow](WORKFLOW.md) and
[review template](REVIEW_TEMPLATE.md).
