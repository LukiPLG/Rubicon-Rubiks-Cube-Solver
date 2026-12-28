Alea soluta est (łac. Kości zostały rozwiązane) – słowa, które Gajusz Juliusz Cezar miał powiedzieć 10 stycznia 49 p.n.e., gdy wraz ze swoją armią przekroczył rzekę Rubikon, po uprzednim rozwiązaniu kostki Rubika w czasie krótszym niż 5 sekund.

Przekroczenie Rubikonu było jednoznaczne z zakończeniem zmagań z kostką Rubika i rozpoczęciem wojny domowej w republice rzymskiej przeciwko Pompejuszowi i optymatom. Według niepotwierdzonych źródeł Cezar wykorzystał w tym celu sześć silników krokowych, Raspberry Pi 4B oraz dwufazowy algorytm Kociemby. Zwrot po raz pierwszy zacytowany przez Swetoniusza w dziele Żywoty cezarów w formie soluta alea est. Obecnie w języku polskim zwrot funkcjonuje najczęściej w postaci kostka została ułożona.


![Eksplozja](Assets/Explosion.gif)

![Render](Assets/Images/render.PNG)

## Hardware-driven development

Hardware correctness is the primary acceptance criterion. Agents follow the
repository [working agreement](AGENTS.md) and [validation and operator review
flow](docs/validation/WORKFLOW.md). Whenever physical correctness is uncertain,
the agent reports it, stops dependent hardware actions, and initiates operator
review before proceeding. Focused software checks and independent offline work
can continue while that review is open.

See the [validation regime](docs/architecture/VALIDATION.md) for test layers and
commissioning, and the [agent bench design](docs/architecture/AGENT_BENCH.md) for
camera evidence and bounded hardware scenarios. The automated bench interfaces
are proposed; these working rules apply immediately.

## Six-motor Arduino test

[Arduino_Motor_Test](Assets/Kod/Arduino_Motor_Test/README.md) exercises all six
DM556 drivers using the schematic's pin assignments. It provides a reusable
`MotorDriver` struct and `moveMotor(driver, angleDegrees)` function for relative
90-degree turns in either direction and 180-degree turns. The test runs once
after startup; see its README for wiring, calibration, serial controls and build
instructions.

## Abstract cube core

The Python [RPI core](RPI/README.md) implements the immutable cube model, logical
moves, legality validation, Kociemba adapter, seeded scrambling, logical plan
compilation and sticker-preserving four-side gripper alignment. It operates
entirely offline. See its README for installation, examples and test commands.

For a hand-entered scan, an offline Kociemba solution and the attended safe-mode
execution path, see the [manual scan guide](docs/validation/MANUAL_SCAN.md).
The new execution path requires the hardware review and qualification described
there.

## Camera development

See [camera diagnostics](docs/validation/CAMERA_DIAGNOSTICS.md) for the attended
capture CLI, offline color analysis, Python APIs and validation limits.
