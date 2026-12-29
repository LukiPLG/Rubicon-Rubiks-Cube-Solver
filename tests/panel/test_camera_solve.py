import json
from contextlib import contextmanager
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from RPI.domain import Cube, MoveSequence
from tools import solve


class CameraSolveTest(unittest.TestCase):
    def test_camera_result_is_executed_after_explicit_confirmation(self):
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        sent = []
        class Controller:
            def send_batch(self, commands, *, safe, accept):
                sent.append((commands, safe))
                self_accept = accept(commands[0])
                if self_accept is not True:
                    raise AssertionError('turn must be accepted')
        @contextmanager
        def open_fake(port):
            yield Controller()
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            scan = folder / 'scan.json'
            scan.write_text(json.dumps({'source': 'camera', 'status': 'COMPLETE_UNVERIFIED',
                                        'facelets': cube.to_facelets()}))
            out = folder / 'solve'
            with patch.object(solve.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")), \
                 patch('sys.stdin', SimpleNamespace(isatty=lambda: True)), \
                 patch('builtins.input', side_effect=['yes', 'yes', 'yes', 'yes']), \
                 patch('RPI.communication.transmitter.open_serial', open_fake):
                self.assertEqual(solve.main([str(scan), '--safe', '--output-dir', str(out)]), 0)
            events = [json.loads(line) for line in (out / 'events.jsonl').read_text().splitlines()]
        self.assertEqual(len(sent), 1)
        self.assertTrue(sent[0][1])
        self.assertEqual(events[0]['scan_source'], 'camera-initial-state')
        self.assertEqual(events[0]['camera_state_confirmation'], 'operator confirmed')
        self.assertEqual(events[-1]['physical_status'], 'HARDWARE_PENDING')

    def test_unsolved_execution_without_safe_is_rejected(self):
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        with tempfile.TemporaryDirectory() as folder:
            scan = Path(folder) / 'scan.json'
            scan.write_text(json.dumps({'source': 'camera', 'status': 'COMPLETE_UNVERIFIED',
                                        'facelets': cube.to_facelets()}))
            with patch.object(solve.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")), \
                 patch('RPI.communication.transmitter.open_serial') as opened:
                with self.assertRaises(SystemExit):
                    solve.main([str(scan)])
            opened.assert_not_called()

    def test_denied_locked_confirmation_blocks_dispatch(self):
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        from unittest.mock import Mock
        controller = Mock()
        @contextmanager
        def open_fake(port):
            yield controller
        with tempfile.TemporaryDirectory() as folder:
            scan = Path(folder) / 'scan.json'
            scan.write_text(json.dumps({'source': 'camera', 'status': 'COMPLETE_UNVERIFIED',
                                        'facelets': cube.to_facelets()}))
            with patch.object(solve.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")), \
                 patch('sys.stdin', SimpleNamespace(isatty=lambda: True)), \
                 patch('builtins.input', side_effect=['yes', 'yes', 'no']), \
                 patch('RPI.communication.transmitter.open_serial', open_fake):
                with self.assertRaises(SystemExit):
                    solve.main([str(scan), '--safe', '--output-dir', str(Path(folder) / 'out')])
        controller.send_batch.assert_not_called()


if __name__ == '__main__':
    unittest.main()
