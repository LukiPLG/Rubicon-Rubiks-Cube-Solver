# Pi–Arduino motor interface

The receiver accepts single motor commands and coordinated opposite-face pairs.
The [actuator profile](../../config/actuator.rubik-rpi.json) contains the
operator-provided mapping and signs. The operator reports that the current
cube and grippers were physically tested; see the scoped
[motor review](../validation/MOTOR_IDENTIFICATION.md). Signed angles are
driver angles. Establish the current state and commissioned scope before any
hardware action.

## Offline preview

```sh
python3 tools/rotate-face.py --move U 90 --move R 90 L -90 --preview
```

Each `--move` specifies one face and angle, optionally followed by its opposite
and angle. Commands execute in order. A pair uses one coordinated command.
The single-move `--face U --angle 90` syntax remains available. The Python
`CommandTransmitter.send_batch(moves, controller=link)` interface translates
and validates face commands before dispatch. `ArduinoLink.send_batch` accepts
motor/angle tuples and returns commands with completed pulse execution.

## Shared connection

On a commissioned bench, the link owner can be started with an operator terminal.
Opening the serial port can reset the Uno. Follow the
[validation workflow](../validation/WORKFLOW.md) before starting it.

```sh
python3 tools/arduino-link.py --socket /path/to/private/link.sock --secure
```

Clients use the same socket, including applications using `SocketLink`:

```sh
python3 tools/rotate-face.py --socket /path/to/private/link.sock --move U 90 --move R 90
```

Secure mode prompts the owner terminal before each motor command. A refusal
ends the batch and reports the completed prefix. A missing terminal response
refuses the command. The owner processes requests serially. Use a private
directory with restricted permissions and restrict serial-device access to the
owner account when enforcing this policy across applications. Applications with
direct device access can open their own connection. Secure mode provides operator
confirmation and requires the separate physical safety controls described in
the validation workflow.

## Post-turn safe mode

Use `--safe` to pause after each completed pulse command, including the final
command. Inspect the actual cube and accept with `y` only after confirming the
turn. If the turn needs assistance, keep the prompt open while following the
local operator procedure. Any other response or EOF stops the batch and
invalidates the link for further dispatch. No automatic recovery is attempted.
A missing completion also blocks dispatch. Paired moves have one checkpoint
covering both faces.

```sh
python3 tools/rotate-face.py --safe --move U 90 --move R 90
```

For a shared owner, enable `--safe` on the owner to require acceptance for every
client. A client can also request it for its own batch with `--safe`. The
prompt appears in the owner's terminal. `--secure` adds confirmation before
dispatch independently of post-turn acceptance.

```sh
python3 tools/arduino-link.py --socket /path/to/private/link.sock --safe --secure
```

Python applications can use the importable transmitter and supply their own
operator acceptance callback. Return exactly `True` to continue. The callback
runs after pulse completion while the batch holds the link lock.

```python
from RPI.communication.transmitter import CommandTransmitter, open_serial

def accept(command):
    return input(f"Inspect motor command {command}. Accept? [y/N] ").strip().lower() == "y"

# Open only under the commissioned hardware procedure.
with open_serial() as link:
    CommandTransmitter().send_batch(
        [("U", 90), ("R", 90)], controller=link, safe=True, accept=accept
    )
```

A rejection raises `TurnNotAccepted`, a subclass of `MotionUncertain`. The CLI exits with a nonzero status. Its `completed` field includes pulse
completions, including the unaccepted turn, and `command` identifies that
turn. Physical state needs operator review before further motion.

Without `--socket`, the rotation CLI opens its own serial session. The
cooperative bench lock prevents concurrent cooperating owners. Serial traces
are stored under `~/.local/state/rubicon/`. Use `--interactive` for additional
moves on a direct session.

## Firmware and transport

The flash script accepts an optional device path and requires Arduino Builder
and avrdude on the Pi.

```sh
./tools/flash-arduino.sh --port /dev/your-device
```

Flashing requires the same hardware review and exclusive ownership as other
hardware interaction. The receiver has no per-reset command counter. It latches
a software stop and validates commands and opposite pairs.

Frames are ASCII `body*CCCC\n` with CRC-16/CCITT-FALSE. Session and sequence
identifiers suppress identical duplicates within a session. The host sends one
command at a time and stops dispatch on uncertain completion. Reset discards
the duplicate cache. ACK/DONE reports pulse execution and supplies no physical
confirmation. The `!` software stop is unqualified and cannot replace local
inhibition.

Run the offline checks with `python3 -m unittest discover -s tests/uart -v`.
