# Pi–Arduino motor interface

The receiver uses the motor pins and pulse generation from the historical
six-motor test. The operator-provided face mapping is R=1, B=2, F=3, D=4,
L=5 and U=6; it and the direction signs have not been physically verified.
The last Up test produced an unresolved mismatch, recorded in the
[run record](../../validation/runs/20261212-up-motor-1/record.md).

Build and flash the receiver on the Pi from a checkout containing this version:

```sh
./tools/flash-arduino.sh --limit 6
```

This builds for the Uno and verifies the flash. `--limit` accepts 1–1024. The
Arduino counts each accepted single or coordinated pair as one command, before
starting its pulses. A reset or flash clears the counter. Arduino serial-port
opening commonly resets the Uno, so separate script invocations may each start a
new allowance. Use one interactive session to send several moves under the same
limit. The receiver starts without generating motor pulses and initializes a
motor's pins when it is first commanded. The move limit does not detect binding,
wrong wiring, movement angle or a missed step.

```sh
python3 tools/rotate-face.py --face U --angle 90 --interactive
# At the prompt, for example: R 90 L -90
# Type quit to exit, or stop to request a software stop.
```

Angles are signed driver angles (`-90`, `90`, or `180`), not established cube
clockwise directions. `--preview` prints the motor command without opening a
serial port. The Pi needs `pyserial`; the flash script needs `arduino-builder`
and `avrdude` using the Debian Arduino paths specified by the script. `--port`
selects another serial port. A pair is a single coordinated command; only logical
opposites are accepted. The simultaneous physical motion is unqualified.

## Transport

Frames are printable ASCII `body*CCCC\n`, where the checksum is uppercase
CRC-16/CCITT-FALSE. The receiver rejects corrupt, malformed and oversized
messages. A session has numbered commands; repeated identical commands receive
the cached outcome and are not executed again within that session. The host
sends at most one command at a time, accepts completion when an ACK was lost,
and stops dispatching on an uncertain or missing completion instead of replaying
it. Reset discards the duplicate cache, so it cannot establish whether an earlier
command moved. ACK/DONE reports protocol and pulse progress, not physical motion.

The `!` software stop is polled during pulse generation; it is not a qualified
emergency stop. Its behavior on the actual machine remains unverified. The
normal script uses exclusive serial access and a cooperative bench lock. The
existing physical review and operator workflow still apply to agent hardware
work; software checks do not qualify the robot.

Run `python3 -m unittest discover -s tests/uart -v` for simulated receiver,
move-limit, pair, loss, corruption, and software-stop checks.
