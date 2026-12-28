import unittest
import json
from pathlib import Path
from unittest.mock import patch
from RPI.domain import Cube, FaceletIndex, MoveSequence
from RPI.scan.facelet_format import facelet_string
from RPI.scan.executor import (CaptureEvidence, MoveEvidence, OperatorStateCheck,
                               ReviewRequired, execute_scan, execute_scan_and_restore)

PLAN = {'steps': [{'step': 0, 'moves_before_capture': [], 'sample_to_initial_facelet': {'a': 'D1'}},
                  {'step': 1, 'moves_before_capture': [{'face': 'D', 'quarter_turns': 1}],
                   'sample_to_initial_facelet': {'a': 'D3'}}]}

class FakeBench:
    def __init__(self):
        self.calls = []
        self.fresh = True
        self.agreement = True
    def preflight(self, plan):
        self.calls.append('preflight')
    def capture(self, step):
        self.calls.append(f'capture{step}')
        return CaptureEvidence(self.fresh, True, f'frame{step}', {'a': {'color': 'red'}})
    def rotate(self, move, *, safe):
        self.calls.append(f'rotate{move}')
        return MoveEvidence(True, self.agreement, 'move1')

class ExecutorTest(unittest.TestCase):
    def test_orders_blocking_moves_and_captures(self):
        bench, records = FakeBench(), []
        observations = execute_scan(PLAN, bench, records.append)
        self.assertEqual(bench.calls, ['preflight', 'capture0', 'rotateD', 'capture1'])
        self.assertEqual(len(observations), 2)
        self.assertEqual([event['event'] for event in records],
                         ['capture_observed', 'move_requested', 'move_observed', 'capture_observed'])
    def test_unverified_capture_stops_before_motion(self):
        bench, records = FakeBench(), []
        bench.fresh = False
        with self.assertRaises(ReviewRequired):
            execute_scan(PLAN, bench, records.append)
        self.assertEqual(bench.calls, ['preflight', 'capture0'])
        self.assertFalse(records[-1]['fresh_after_barrier'])
    def test_unverified_move_stops_before_capture(self):
        bench, records = FakeBench(), []
        bench.agreement = False
        with self.assertRaises(ReviewRequired):
            execute_scan(PLAN, bench, records.append)
        self.assertEqual(bench.calls, ['preflight', 'capture0', 'rotateD'])
        self.assertFalse(records[-1]['physical_agreement'])

    def test_conflict_blocks_later_moves(self):
        bench, records = FakeBench(), []
        original_capture = bench.capture
        def capture(step):
            result = original_capture(step)
            if step == 1:
                return CaptureEvidence(True, True, 'frame1', {'a': {'color': 'blue'}})
            return result
        bench.capture = capture
        plan = {'steps': [PLAN['steps'][0],
                          {'step': 1, 'moves_before_capture': [], 'sample_to_initial_facelet': {'a': 'D1'}},
                          {'step': 2, 'moves_before_capture': [{'face': 'D', 'quarter_turns': 1}],
                           'sample_to_initial_facelet': {'a': 'D3'}}]}
        with self.assertRaises(ReviewRequired):
            execute_scan(plan, bench, records.append)
        self.assertEqual(bench.calls, ['preflight', 'capture0', 'capture1'])

    def test_safe_prints_move_before_blocking_rotation(self):
        import contextlib
        import io
        bench, records, output = FakeBench(), [], io.StringIO()
        original_rotate = bench.rotate
        def rotate(move, *, safe):
            self.assertTrue(safe)
            self.assertIn('Intended logical move: D (+90°)', output.getvalue())
            return original_rotate(move, safe=safe)
        bench.rotate = rotate
        with contextlib.redirect_stderr(output):
            execute_scan(PLAN, bench, records.append, safe=True)
        self.assertIn('Intended logical move: D (+90°)', output.getvalue())

    def test_experimental_freshness_assumption_is_recorded(self):
        bench, records = FakeBench(), []
        bench.fresh = False
        execute_scan(PLAN, bench, records.append, assume_fresh=True)
        captures = [item for item in records if item['event'] == 'capture_observed']
        self.assertTrue(all(not item['fresh_after_barrier'] and item['freshness_assumed'] for item in captures))


class RestorationTest(unittest.TestCase):
    def setUp(self):
        self.plan = dict(PLAN, restore_moves=[{'face': 'D', 'quarter_turns': 3}])
        self.result = {'status': 'COMPLETE_UNVERIFIED', 'problems': {}, 'legality_issues': [],
                       'facelets': Cube.solved().to_facelets()}
        self.records = []
        self.bench = FakeBench()
        self.bench.preflight_restoration = lambda plan: self.bench.calls.append('restore_preflight')
        self.bench.capture_initial_state = lambda: OperatorStateCheck(True, 'initial')
        self.bench.verify_scan_end = lambda expected: OperatorStateCheck(True, 'scan-end')
        self.bench.verify_restoration = lambda expected: OperatorStateCheck(True, 'final')

    def run_plan(self):
        with patch('RPI.scan.executor.reconstruct', return_value=self.result):
            return execute_scan_and_restore(self.plan, self.bench, self.records.append, {}, safe=True)

    def test_scan_then_inverse_then_independent_final_check(self):
        self.assertIs(self.run_plan(), self.result)
        self.assertEqual(self.bench.calls,
                         ['restore_preflight', 'preflight', 'capture0', 'rotateD', 'capture1', "rotateD'"])
        self.assertEqual([x['event'] for x in self.records][-3:],
                         ['restore_move_requested', 'restore_move_observed', 'restoration_check'])

    def test_invalid_inverse_refuses_before_scan(self):
        self.plan['restore_moves'] = [{'face': 'D', 'quarter_turns': 1}]
        with self.assertRaises(ValueError):
            self.run_plan()
        self.assertEqual(self.bench.calls, [])

    def test_scan_failure_never_restores(self):
        self.bench.agreement = False
        with self.assertRaises(ReviewRequired):
            self.run_plan()
        self.assertNotIn("rotateD'", self.bench.calls)

    def test_denied_initial_state_never_scans(self):
        self.bench.capture_initial_state = lambda: OperatorStateCheck(False, 'initial')
        with self.assertRaises(ReviewRequired):
            self.run_plan()
        self.assertEqual(self.bench.calls, ['restore_preflight'])

    def test_unverified_scan_end_never_restores(self):
        self.bench.verify_scan_end = lambda expected: OperatorStateCheck(False, 'scan-end')
        with self.assertRaises(ReviewRequired):
            self.run_plan()
        self.assertNotIn("rotateD'", self.bench.calls)

    def test_invalid_reconstruction_never_restores(self):
        self.result['status'] = 'INVALID'
        with self.assertRaises(ReviewRequired):
            self.run_plan()
        self.assertNotIn("rotateD'", self.bench.calls)

    def test_unverified_final_state_is_not_a_pass(self):
        self.bench.verify_restoration = lambda expected: OperatorStateCheck(False, 'final')
        with self.assertRaises(ReviewRequired):
            self.run_plan()
        self.assertIn("rotateD'", self.bench.calls)

    def test_unverified_restoration_turn_stops_remaining_moves(self):
        self.plan['restore_moves'] = [{'face': 'D', 'quarter_turns': 2},
                                      {'face': 'D', 'quarter_turns': 1}]
        original_rotate = self.bench.rotate
        def rotate(move, *, safe):
            evidence = original_rotate(move, safe=safe)
            if str(move) == 'D2':
                return MoveEvidence(True, False, 'uncertain-turn')
            return evidence
        self.bench.rotate = rotate
        with self.assertRaises(ReviewRequired):
            self.run_plan()
        self.assertEqual(self.bench.calls.count('rotateD'), 1)
        self.assertEqual(self.bench.calls[-1], 'rotateD2')

    def test_default_plan_full_offline_reconstruction_and_restore(self):
        root = Path(__file__).resolve().parents[2]
        plan = json.loads((root / 'config/scan/d-bottom-d9-hidden.simulated.json').read_text())
        colors = dict(zip('URFDLB', ('white', 'red', 'green', 'yellow', 'orange', 'blue')))
        initial = Cube.solved().apply(MoveSequence.parse("R U2 F' L D B2"))

        class SimulatedBench:
            def __init__(self):
                self.cube = initial
            def preflight_restoration(self, candidate):
                self.assert_candidate = candidate
            def preflight(self, candidate):
                self.assert_candidate = candidate
            def capture_initial_state(self):
                return OperatorStateCheck(True, 'simulated-initial')
            def rotate(self, move, *, safe):
                self.cube = self.cube.turn(move)
                return MoveEvidence(True, True, 'simulated-turn')
            def capture(self, step):
                mapping = plan['view_contract']['sample_to_current_facelet']
                observations = {sample: {'color': colors[self.cube[FaceletIndex.parse(pos)].value]}
                                for sample, pos in mapping.items()}
                return CaptureEvidence(True, True, f'frame-{step}', observations)
            def verify_scan_end(self, expected):
                return OperatorStateCheck(True, 'simulated-scan-end')
            def verify_restoration(self, expected):
                return OperatorStateCheck(self.cube == initial, 'simulated-final')

        bench = SimulatedBench()
        result = execute_scan_and_restore(plan, bench, self.records.append, colors)
        self.assertEqual(facelet_string(result['facelets']), initial.to_facelets())
        self.assertEqual(bench.cube, initial)
        self.assertEqual(sum(event['event'] == 'restore_move_observed' for event in self.records), 20)
