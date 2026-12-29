import importlib.util
import io
import json
from contextlib import redirect_stdout
from pathlib import Path
import subprocess
import sys
import tempfile
import types
import unittest
from unittest.mock import patch

from RPI.domain import Cube, MoveSequence
from RPI.communication.transmitter import CommandTransmitter
from RPI.communication.link import MotionUncertain, TurnNotAccepted
from RPI.scan.facelet_format import facelet_grids, facelet_string

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('solve', ROOT / 'tools/solve.py')
manual = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(manual)


def rows(cube):
    return {'source': 'manual', 'status': 'COMPLETE_UNVERIFIED',
            'facelets': facelet_grids(cube.to_facelets()), 'problems': {}, 'evidence': {},
            'freshness': 'UNVERIFIED'}


class ManualScanTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name) / 'scan.json'

    def write(self, data):
        self.path.write_text(json.dumps(data))

    def test_round_trip_and_solver_interface(self):
        cube = Cube.solved().apply(MoveSequence.parse("U R2 F'"))
        self.write(rows(cube))
        calls = []
        def solve(facelets, *, max_depth):
            calls.append((facelets, max_depth))
            return "F R2 U'"
        with patch.dict(sys.modules, {'kociemba': types.SimpleNamespace(solve=solve)}):
            scan, source = manual.load_scan(self.path)
            solution = manual.RubiksSolver().plan(scan)
        self.assertEqual(scan, cube)
        self.assertEqual(source, 'manual')
        self.assertEqual(calls, [(cube.to_facelets(), 24)])
        self.assertTrue(scan.apply(solution).is_solved)

    def test_missing_unknown_and_illegal_inputs_are_rejected(self):
        cases = []
        scan = rows(Cube.solved())
        scan.pop('facelets')
        cases.append(scan)
        scan = rows(Cube.solved())
        scan['facelets']['U'][0] = '?UU'
        cases.append(scan)
        scan = rows(Cube.solved())
        scan['facelets']['U'][0] = 'RRR'
        cases.append(scan)
        scan = rows(Cube.solved())
        del scan['facelets']['B']
        cases.append(scan)
        scan = rows(Cube.solved())
        scan['facelets']['U'] = ['UUU', 'UUU']
        cases.append(scan)
        scan = rows(Cube.solved())
        scan['facelets']['U'][1] = 'URU'
        cases.append(scan)
        for scan in cases:
            with self.subTest(scan=scan):
                self.write(scan)
                with self.assertRaises(ValueError):
                    manual.load_scan(self.path)

    def test_existing_flat_scan_result_remains_readable(self):
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        self.write({'source': 'manual', 'status': 'COMPLETE_UNVERIFIED',
                    'facelets': cube.to_facelets()})
        self.assertEqual(manual.load_scan(self.path), (cube, 'manual'))

    def test_safe_rejects_unattended_terminal_before_hardware(self):
        self.write(rows(Cube.solved().apply(MoveSequence.parse('U'))))
        # A controlled fake backend is used; execution still requires a terminal.
        fake = Path(self.tmp.name) / 'kociemba.py'
        fake.write_text("def solve(facelets, *, max_depth): return \"U'\"\n")
        import os
        env = dict(os.environ, PYTHONPATH=self.tmp.name)
        result = subprocess.run([sys.executable, str(ROOT / 'tools/solve.py'),
                                 str(self.path), '--safe'], capture_output=True, text=True, env=env)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('requires an attended operator terminal', result.stderr)

    def test_camera_result_requires_explicit_current_state_confirmation(self):
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        self.write({'status': 'COMPLETE_UNVERIFIED', 'facelets': cube.to_facelets()})
        self.assertEqual(manual.load_scan(self.path), (cube, 'camera-initial-state'))
        fake_solver = types.SimpleNamespace(solve=lambda facelets, max_depth: "U'")
        with patch.dict(sys.modules, {'kociemba': fake_solver}), \
             patch.object(sys, 'stdin', types.SimpleNamespace(isatty=lambda: True)), \
             patch('builtins.input', side_effect=['yes', 'no']), \
             patch('RPI.communication.transmitter.open_serial') as opened:
            with self.assertRaises(SystemExit):
                manual.main([str(self.path), '--safe'])
        opened.assert_not_called()
        self.write({'status': 'INCOMPLETE', 'facelets': cube.to_facelets()})
        with self.assertRaises(ValueError):
            manual.load_scan(self.path)

    def test_synthetic_scan_is_offline_only(self):
        scan = rows(Cube.solved())
        scan['source'] = 'synthetic'
        self.write(scan)
        self.assertEqual(manual.load_scan(self.path), (Cube.solved(), 'synthetic'))
        with patch.object(manual, 'run') as run:
            self.assertEqual(manual.main([str(self.path), '--preview']), 0)
            with self.assertRaises(SystemExit) as exc:
                manual.main([str(self.path), '--safe'])
        self.assertEqual(exc.exception.code, 2)
        run.assert_not_called()

    def test_removed_flags_are_rejected(self):
        for flag in ('--execute', '--commissioning'):
            result = subprocess.run([sys.executable, str(ROOT / 'tools/solve.py'),
                                     str(self.path), flag], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('unrecognized arguments', result.stderr)

    def test_safe_preview_does_not_open_hardware(self):
        self.write(rows(Cube.solved().apply(MoveSequence.parse('U'))))
        fake_solver = types.SimpleNamespace(solve=lambda facelets, max_depth: "U'")
        with patch.dict(sys.modules, {'kociemba': fake_solver}), \
             patch.object(manual, 'run') as run:
            self.assertEqual(manual.main([str(self.path), '--safe', '--preview']), 0)
        run.assert_not_called()

    def test_safe_solve_chooses_new_run_directory(self):
        self.write(rows(Cube.solved().apply(MoveSequence.parse('U'))))
        fake_solver = types.SimpleNamespace(solve=lambda facelets, max_depth: "U'")
        with patch.dict(sys.modules, {'kociemba': fake_solver}), \
             patch.object(manual, 'run') as run:
            self.assertEqual(manual.main([str(self.path), '--safe']), 0)
        args = run.call_args.args[0]
        self.assertTrue(args.output_dir.name.startswith('solve-run-'))
        self.assertFalse(args.output_dir.exists())

    def test_manual_example_and_blank_template_use_scan_result_schema(self):
        template = json.loads((ROOT / 'config/manual-scan.template.json').read_text())
        example = ROOT / 'config/manual-scan.example.json'
        self.assertEqual(template['source'], 'manual')
        self.assertEqual(template['status'], 'INCOMPLETE')
        self.assertEqual(set(template['facelets']), set('URFDLB'))
        self.assertTrue(all(rows[1][1] == face for face, rows in template['facelets'].items()))
        cube, source = manual.load_scan(example)
        self.assertEqual(source, 'manual')
        self.assertEqual(cube.to_facelets(), facelet_string(json.loads(example.read_text())['facelets']))
        with self.assertRaises(ValueError):
            manual.load_scan(ROOT / 'config/manual-scan.template.json')

    def test_attended_execution_logs_and_uses_safe_mode_with_fake_link(self):
        from contextlib import contextmanager
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        self.write(rows(cube))
        out = Path(self.tmp.name) / 'run'
        sent = []

        class FakeController:
            def send_batch(self, batch, *, safe, accept):
                sent.append((batch, safe))
                self.assert_safe = safe
                if accept(batch[0]) is not True:
                    raise TurnNotAccepted('not accepted', batch, batch[0])

        @contextmanager
        def fake_open(port):
            yield FakeController()

        fake_solver = types.SimpleNamespace(solve=lambda facelets, max_depth: "U'")
        with patch.dict(sys.modules, {'kociemba': fake_solver}), \
             patch.object(sys, 'stdin', types.SimpleNamespace(isatty=lambda: True)), \
             patch('builtins.input', side_effect=['yes', 'yes']), \
             patch('RPI.communication.transmitter.open_serial', fake_open):
            self.assertEqual(manual.main([str(self.path), '--safe', '--output-dir', str(out)]), 0)
        self.assertEqual(len(sent), 1)
        self.assertIs(sent[0][1], True)
        events = [json.loads(line) for line in (out / 'events.jsonl').read_text().splitlines()]
        self.assertEqual([e['event'] for e in events], ['run_started', 'move_requested',
                         'pulse_completed', 'operator_turn_review', 'sequence_completed'])
        self.assertEqual(events[-1]['physical_status'], 'HARDWARE_PENDING')

    def test_solved_scan_cli_without_backend(self):
        self.write(rows(Cube.solved()))
        result = subprocess.run([sys.executable, str(ROOT / 'tools/solve.py'),
                                 str(self.path)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('(already solved)', result.stdout)

    def test_attended_solver_stops_when_a_turn_is_not_accepted(self):
        cube = Cube.solved().apply(MoveSequence.parse('U R'))
        moves = MoveSequence.parse("R' U'")
        commands, events = [], []

        class FakeController:
            def send_batch(self, batch, *, safe, accept):
                self.assert_safe = safe
                self.assert_batch = batch
                commands.extend(batch)
                if accept(batch[0]) is not True:
                    raise TurnNotAccepted('not accepted', batch, batch[0])

        with self.assertRaises(TurnNotAccepted):
            manual.execute_attended(cube, moves, CommandTransmitter(), FakeController(),
                             events.append, lambda move, predicted: False, True)
        self.assertEqual(len(commands), 1)
        self.assertEqual([e['event'] for e in events],
                         ['move_requested', 'pulse_completed', 'operator_turn_review'])
        self.assertFalse(events[-1]['accepted'])

    def test_attended_solver_requires_acceptance_for_each_turn(self):
        cube = Cube.solved().apply(MoveSequence.parse('U R'))
        moves = MoveSequence.parse("R' U'")
        observed, events = [], []

        class FakeController:
            def send_batch(self, batch, *, safe, accept):
                if safe is not True or len(batch) != 1:
                    raise AssertionError('every turn must use safe mode individually')
                if accept(batch[0]) is not True:
                    raise TurnNotAccepted('not accepted', batch, batch[0])

        def accept(move, predicted):
            observed.append((str(move), predicted))
            return True

        result = manual.execute_attended(cube, moves, CommandTransmitter(), FakeController(),
                                  events.append, accept, True)
        self.assertEqual([move for move, _ in observed], ["R'", "U'"])
        self.assertEqual(observed[0][1], cube.apply(MoveSequence.parse("R'")))
        self.assertTrue(result.is_solved)
        self.assertEqual(sum(event['event'] == 'operator_turn_review' for event in events), 2)

    def test_intended_move_is_printed_before_dispatch(self):
        cube = Cube.solved().apply(MoveSequence.parse('R'))
        output = io.StringIO()

        class FakeController:
            def send_batch(self, batch, *, safe, accept):
                self_output = output.getvalue()
                if "Intended move 1/1: R' (right face, 90° counterclockwise" not in self_output:
                    raise AssertionError('intended move must be printed before dispatch')
                if not safe or not accept(batch[0]):
                    raise AssertionError('safe checkpoint required')

        with redirect_stdout(output):
            manual.execute_attended(cube, MoveSequence.parse("R'"), CommandTransmitter(),
                                    FakeController(), lambda event: None,
                                    lambda move, predicted: True, True)
        from RPI.domain import LogicalMove
        self.assertIn('90° clockwise', manual.describe_move(LogicalMove.parse('F')))
        self.assertIn('180°', manual.describe_move(LogicalMove.parse('U2')))

    def test_attended_solver_rejects_bad_plan_before_dispatch(self):
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        with self.assertRaises(ValueError):
            manual.execute_attended(cube, MoveSequence.parse('R'), CommandTransmitter(),
                             object(), lambda event: self.fail('unexpected record'),
                             lambda *args: self.fail('unexpected acceptance'), True)

    def test_attended_solver_never_retries_uncertain_completion(self):
        cube = Cube.solved().apply(MoveSequence.parse('U R'))
        moves = MoveSequence.parse("R' U'")
        events, calls = [], []

        class FakeController:
            def send_batch(self, batch, *, safe, accept):
                calls.append(batch)
                raise MotionUncertain('completion unknown', (), batch[0])

        with self.assertRaises(MotionUncertain):
            manual.execute_attended(cube, moves, CommandTransmitter(), FakeController(),
                                    events.append, lambda *args: self.fail('uncertain turn accepted'), True)
        self.assertEqual(len(calls), 1)
        self.assertEqual([event['event'] for event in events], ['move_requested'])


if __name__ == '__main__':
    unittest.main()
