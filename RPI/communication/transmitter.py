"""Serial ownership and face-to-motor command translation."""
from contextlib import contextmanager
import fcntl
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import time

from RPI.communication.link import ArduinoLink, MotionUncertain, TurnNotAccepted
from RPI.domain import Face

DEFAULT_MOTOR_CONFIG = Path(__file__).resolve().parents[2] / 'config/motor.rubik-rpi.json'
BENCH_LOCK = '/tmp/rubicon-agent-bench.lock'


def motor_port(config_path=DEFAULT_MOTOR_CONFIG):
    """Read the motor controller serial port without opening hardware."""
    config = json.loads(Path(config_path).read_text())
    if not isinstance(config, dict) or type(config.get('version')) is not int or config['version'] != 1:
        raise ValueError('expected a version 1 motor controller configuration')
    port = config.get('port')
    if not isinstance(port, str) or not port.strip():
        raise ValueError('motor controller configuration requires a serial port')
    return port

class _RecordingPort:
    def __init__(self, device, trace):
        self._device, self._trace = device, trace
        self._lock = threading.Lock()
        self.timeout, self.write_timeout = device.timeout, device.write_timeout

    def _record(self, event, data):
        with self._lock:
            self._trace.write(json.dumps({'event': event, 'time': time.time(), 'hex': data.hex()}) + '\n')
            self._trace.flush()
            os.fsync(self._trace.fileno())

    def write(self, data):
        self._record('write_attempt', data)
        count = self._device.write(data)
        self._record('write_result', data[:count])
        return count

    def readline(self, size):
        data = self._device.readline(size)
        self._record('read', data)
        return data

    def flush(self):
        self._device.flush()


class CommandTransmitter:
    # Operator-provided assignments; the actual wiring and directions are unverified.
    def __init__(self, calibration=None):
        if calibration is None:
            calibration = json.loads((Path(__file__).resolve().parents[2] /
                                      'config/actuator.rubik-rpi.json').read_text())
        faces = calibration.get('faces')
        if calibration.get('version') != 1 or not calibration.get('id') or not isinstance(faces, dict) or set(faces) != set('URFDLB'):
            raise ValueError('invalid actuator calibration')
        self.__binding = {}
        for face, entry in faces.items():
            if not isinstance(entry, dict):
                raise ValueError('invalid face mapping')
            motor, sign = entry.get('motor'), entry.get('clockwise_sign')
            if type(motor) is not int or motor not in range(1, 7) or (sign is not None and (type(sign) is not int or sign not in (-1, 1))):
                raise ValueError('invalid motor or direction')
            self.__binding[face] = (motor, sign)
        if len({motor for motor, _ in self.__binding.values()}) != 6:
            raise ValueError('motor assignments must be distinct')

    def rotate(self, face, angle, opposite_face=None, opposite_angle=None, *,
               preview=False, controller_factory=None, port=None, safe=False, accept=None):
        """Send logical face angles, or return the translated command in preview mode."""
        if (opposite_face is None) != (opposite_angle is None):
            raise ValueError('opposite face and angle must be supplied together')
        try:
            first = Face(face)
            second = Face(opposite_face) if opposite_face is not None else None
        except ValueError as exc:
            raise ValueError('face must be one of U, R, F, D, L, B') from exc
        if second is not None and first.opposite != second:
            raise ValueError('paired commands require opposite faces')
        command = []
        for item, degrees in ((first, angle), (second, opposite_angle)):
            if item is None:
                continue
            if type(degrees) is not int or degrees not in (-90, 90, 180):
                raise ValueError('angle must be -90, 90 or 180 degrees')
            motor, sign = self.__binding[item.value]
            if sign is None:
                raise ValueError(f'clockwise direction for {item.value} is unknown')
            degrees *= sign
            command.extend((motor, degrees))
        command = tuple(command)
        if preview:
            return command
        with (controller_factory or (lambda: open_serial(port)))() as controller:
            if safe or accept is not None:
                return controller.send_batch((command,), safe=safe, accept=accept)
            return controller.send_batch((command,))

    def send_batch(self, moves, *, controller, safe=False, accept=None):
        """Translate and validate the entire face batch before dispatch."""
        commands = []
        for move in moves:
            if len(move) not in (2, 4):
                raise ValueError('expected face and angle, optionally with an opposite face and angle')
            commands.append(self.rotate(*move, preview=True))
        if safe or accept is not None:
            return controller.send_batch(commands, safe=safe, accept=accept)
        return controller.send_batch(commands)


@contextmanager
def open_serial(port=None, *, confirm=None, on_uncertain=None):
    if port is None:
        port = motor_port()
    try:
        import serial
    except ImportError as exc:
        raise RuntimeError('install pyserial to control the robot') from exc
    fd = os.open(BENCH_LOCK, os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise RuntimeError('the robot is already in use') from exc
        state = Path.home() / '.local/state/rubicon'
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        trace_path = state / ('serial-' + secrets.token_hex(8) + '.jsonl')
        with trace_path.open('x') as trace, serial.Serial(port, 115200, timeout=5, write_timeout=5, exclusive=True) as device:
            time.sleep(2)  # Uno commonly resets when its serial port opens.
            link = ArduinoLink(_RecordingPort(device, trace), confirm=confirm)
            link.open_session()
            try:
                yield link
            except KeyboardInterrupt:
                link.stop()
                raise
            except TurnNotAccepted:
                raise
            except MotionUncertain:
                # Preserve the open port until the operator explicitly releases it;
                # a lost reply does not establish whether the motor moved.
                print(f'Move completion is unknown. Trace: {trace_path}. Inspect the robot; '
                      + ('use the panel to close the connection.' if on_uncertain is not None
                         else 'press Enter to close the connection.'), file=sys.stderr, flush=True)
                if on_uncertain is not None:
                    on_uncertain(trace_path)
                else:
                    try:
                        input()
                    except EOFError:
                        pass
                raise
    finally:
        os.close(fd)

