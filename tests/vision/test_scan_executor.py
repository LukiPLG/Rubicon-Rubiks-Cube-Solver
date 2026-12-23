import unittest
from RPI.scan.executor import CaptureEvidence, MoveEvidence, ReviewRequired, execute_scan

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
