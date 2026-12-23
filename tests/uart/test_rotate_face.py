import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from contextlib import contextmanager
from unittest import mock

from RPI.communication.frame import decode, encode
from RPI.communication import transmitter as transmitter_module

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('rotate_face', ROOT / 'tools/rotate-face.py')
rotate_face = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rotate_face)


class RotateFaceTest(unittest.TestCase):
    def test_faces_and_pairs(self):
        transmitter = rotate_face.CommandTransmitter()
        for face, motor in {'R': 1, 'B': 2, 'F': 3, 'D': 4, 'L': 5, 'U': 6}.items():
            sign = json.loads((ROOT / 'config/actuator.rubik-rpi.json').read_text())['faces'][face]['clockwise_sign']
            self.assertEqual(transmitter.rotate(face, 90, preview=True), (motor, 90 * sign))
        self.assertEqual(transmitter.rotate('R', 180, 'L', -90, preview=True), (1, -180, 5, 90))
        for args in (('R', 45), ('R', 90, 'F', -90), ('R', 90, 'L', None)):
            with self.assertRaises(ValueError):
                transmitter.rotate(*args, preview=True)

    def test_single_and_pair_are_each_one_command(self):
        sent = []
        class FakeController:
            def send_batch(self, commands):
                sent.extend(commands)
                return commands
        @contextmanager
        def controller():
            yield FakeController()
        transmitter = rotate_face.CommandTransmitter()
        transmitter.rotate('U', 90, controller_factory=controller)
        transmitter.rotate('R', 180, 'L', -90, controller_factory=controller)
        self.assertEqual(sent, [(6, -90), (1, -180, 5, 90)])

    def test_preview_needs_no_device(self):
        result = subprocess.run([sys.executable, str(ROOT / 'tools/rotate-face.py'),
                                 '--face', 'U', '--angle', '90', '--preview'],
                                check=True, capture_output=True, text=True)
        self.assertEqual(json.loads(result.stdout), {'motor_command': [6, -90]})

    def test_logical_preview_applies_registered_sign(self):
        profile = {"version": 1, "id": "synthetic", "faces": {
            face: {"motor": i + 1, "clockwise_sign": -1 if face == "U" else 1}
            for i, face in enumerate("URFDLB")}}
        with mock.patch.object(rotate_face, 'CommandTransmitter', return_value=rotate_face.CommandTransmitter(profile)):
            with mock.patch('sys.stdout', new_callable=__import__('io').StringIO) as output:
                rotate_face.main(['--face', 'U', '--angle', '90', '--preview'])
        self.assertEqual(json.loads(output.getvalue()), {'motor_command': [1, -90]})

    def test_interactive_keeps_one_serial_connection(self):
        instances = []
        class FakeSerial:
            def __init__(self, port, baud, timeout, write_timeout, exclusive):
                self.timeout, self.write_timeout = timeout, write_timeout
                self.queue, self.bodies = [], []
                instances.append(self)
            def __enter__(self): return self
            def __exit__(self, *args): pass
            def write(self, data):
                parts = decode(data).split(',')
                self.bodies.append(parts)
                if parts[0] == 'H':
                    self.queue.append(encode(f'H,{parts[1]},1,READY'))
                else:
                    self.queue.extend((encode(f'A,{parts[1]},{parts[2]}'), encode(f'D,{parts[1]},{parts[2]}')))
                return len(data)
            def readline(self, size): return self.queue.pop(0)
            def flush(self): pass
        with tempfile.TemporaryDirectory() as tmp, \
             mock.patch.object(transmitter_module, 'BENCH_LOCK', str(Path(tmp) / 'lock')), \
             mock.patch.object(transmitter_module.Path, 'home', return_value=Path(tmp)), \
             mock.patch.object(transmitter_module.time, 'sleep'), \
             mock.patch.dict(sys.modules, {'serial': types.SimpleNamespace(Serial=FakeSerial)}), \
             mock.patch('builtins.input', side_effect=['R 90 L -90', 'quit']):
            rotate_face.main(['--face', 'U', '--angle', '90', '--port', '/dev/fake', '--interactive'])
        self.assertEqual(len(instances), 1)
        self.assertEqual([x[0] for x in instances[0].bodies], ['H', 'M', 'P'])
        self.assertEqual(instances[0].bodies[2][3:], ['1', '-90', '5', '90'])


if __name__ == '__main__':
    unittest.main()
