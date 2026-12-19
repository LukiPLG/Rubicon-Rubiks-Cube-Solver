#!/usr/bin/env python3
"""Send face rotations to the robot."""
import argparse
from contextlib import contextmanager, nullcontext
import fcntl
import json
import os
from pathlib import Path
import secrets
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from RPI.communication.link import ExperimentalLink, MotionUncertain, ProtocolError
from RPI.domain import Face

PORT = '/dev/serial/by-id/usb-Arduino__www.arduino.cc__0043_1453630343035181D040-if00'
BENCH_LOCK = '/tmp/rubicon-agent-bench.lock'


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
            self.__binding = {face: (motor, None) for face, motor in
                              {'R': 1, 'B': 2, 'F': 3, 'D': 4, 'L': 5, 'U': 6}.items()}
            return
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
               logical=False, preview=False, controller_factory=None, port=PORT):
        """Send signed motor angles, or return the command in preview mode."""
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
            if logical:
                if sign is None:
                    raise ValueError(f'clockwise direction for {item.value} is unknown')
                degrees *= sign
            command.extend((motor, degrees))
        command = tuple(command)
        if preview:
            return command
        with (controller_factory or (lambda: _open_serial(port)))() as controller:
            return controller.send_batch((command,))


@contextmanager
def _open_serial(port):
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
            link = ExperimentalLink(_RecordingPort(device, trace))
            link.open_session()
            try:
                yield link
            except KeyboardInterrupt:
                link.stop()
                raise
            except MotionUncertain:
                # Preserve the open port until the operator explicitly releases it;
                # a lost reply does not establish whether the motor moved.
                print(f'Move completion is unknown. Trace: {trace_path}. Inspect the robot; press Enter to close the connection.',
                      file=sys.stderr, flush=True)
                input()
                raise
    finally:
        os.close(fd)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--face', required=True, choices=list('URFDLB'))
    parser.add_argument('--angle', required=True, type=int, choices=(-90, 90, 180),
                        help='signed motor-driver angle')
    parser.add_argument('--opposite-face', choices=list('URFDLB'))
    parser.add_argument('--opposite-angle', type=int, choices=(-90, 90, 180))
    parser.add_argument('--port', default=PORT)
    parser.add_argument('--preview', action='store_true')
    parser.add_argument('--interactive', action='store_true', help='send more moves in the same session')
    args = parser.parse_args(argv)
    transmitter = CommandTransmitter()
    try:
        command = transmitter.rotate(args.face, args.angle, args.opposite_face, args.opposite_angle,
                                     preview=True)
        if args.preview:
            print(json.dumps({'motor_command': command}))
            return
        with _open_serial(args.port) as controller:
            controller.send_batch((command,))
            print('Command completed.', flush=True)
            while args.interactive:
                line = input('face angle [opposite-face opposite-angle], or quit: ').strip()
                if line.lower() == 'quit':
                    break
                if line.lower() == 'stop':
                    controller.stop()
                    break
                parts = line.split()
                if len(parts) not in (2, 4):
                    raise ValueError('enter a face and angle, optionally followed by an opposite face and angle')
                other, other_angle = (parts[2], int(parts[3])) if len(parts) == 4 else (None, None)
                transmitter.rotate(parts[0], int(parts[1]), other, other_angle,
                                   controller_factory=lambda: nullcontext(controller))
                print('Command completed.', flush=True)
    except (RuntimeError, ProtocolError, ValueError, OSError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
