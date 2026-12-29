import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from RPI.communication.link import TurnNotAccepted
from RPI.domain import Cube, MoveSequence
from RPI.scan.executor import OperatorStateCheck
from RPI.scan.facelet_format import facelet_grids
from tools import control_panel as panel


class FakePanel:
    def __init__(self, answers):
        self.answers = iter(answers)
        self.prompts = []
    def ask(self, prompt):
        self.prompts.append(prompt)
        return next(self.answers)


class PanelTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.plan = self.root / 'plan.json'
        self.plan.write_text('{}')
        self.args = SimpleNamespace(plan=self.plan, colors=self.plan, regions=self.plan,
            centers=self.plan, camera_port=None, motor_port='/fake', settle_seconds=0)

    def fake_scan(self, state, *, changes=False, denied=False):
        cube = Cube.solved().apply(MoveSequence.parse('U'))
        scan_path = self.root / 'result.json'
        scan_path.write_text(json.dumps({'source': 'camera', 'status': 'COMPLETE_UNVERIFIED',
                                         'facelets': facelet_grids(cube.to_facelets())}))
        class Bench:
            transmitter = panel.CommandTransmitter()
            def verify_restoration(self, expected):
                state.append('state_check')
                if changes:
                    scan_path.write_text(scan_path.read_text() + ' ')
                return OperatorStateCheck(not denied, 'restored')
        class Link:
            def send_batch(self, commands, *, safe, accept):
                state.append(('send', commands, safe))
                if not accept(commands[0]):
                    raise TurnNotAccepted('rejected', commands, commands[0])
        def run(args, plan, *, ask, after_scan, wrap_controller):
            state.append('scan_restored')
            after_scan(scan_path, Link(), Bench(), lambda event: state.append(event['event']))
            return 0
        return run

    def test_solve_handoff_uses_same_controller_and_safe_acceptance(self):
        state = []
        fake = FakePanel(['yes', 'yes'])
        with patch.object(panel, 'run_scan', self.fake_scan(state)), \
             patch.object(panel.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")):
            self.assertEqual(panel.scan_then_solve(self.args, fake, self.root / 'out'), 0)
        self.assertEqual(state[:3], ['scan_restored', 'solve_planned', 'state_check'])
        sends = [item for item in state if isinstance(item, tuple)]
        self.assertEqual(len(sends), 1)
        self.assertTrue(sends[0][2])
        self.assertEqual(state[-1], 'solve_completed')

    def test_changed_scan_or_rejected_restoration_blocks_motion(self):
        for options in ({'changes': True}, {'denied': True}):
            state = []
            with self.subTest(options=options), patch.object(panel, 'run_scan', self.fake_scan(state, **options)), \
                 patch.object(panel.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")):
                with self.assertRaises((ValueError, RuntimeError)):
                    panel.scan_then_solve(self.args, FakePanel(['yes']), self.root / 'out')
            self.assertFalse(any(isinstance(item, tuple) for item in state))

    def test_rejected_turn_stops_with_no_completion_event(self):
        state = []
        with patch.object(panel, 'run_scan', self.fake_scan(state)), \
             patch.object(panel.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")):
            with self.assertRaises(TurnNotAccepted):
                panel.scan_then_solve(self.args, FakePanel(['yes', 'no']), self.root / 'out')
        self.assertNotIn('solve_completed', state)
        self.assertEqual(len([s for s in state if isinstance(s, tuple)]), 1)

    def test_input_requires_released_button_and_debounces(self):
        class GPIO:
            HIGH, LOW = 1, 0
            values = {p: 1 for p in (18, 22, 11, 15, 9, 14, 10, 7, 17, 21)}
            def input(self, pin):
                return self.values[pin]
        gpio = GPIO()
        gpio.values[18] = 0
        now = [0.0]
        inputs = panel.Inputs(gpio, now=lambda: now[0])
        self.assertEqual(inputs.poll()[0], set())
        gpio.values[18] = 1
        inputs.poll()
        now[0] += .05
        inputs.poll()
        gpio.values[18] = 0
        inputs.poll()
        now[0] += .05
        self.assertEqual(inputs.poll()[0], {18})
        self.assertEqual(inputs.poll()[0], set())

    def test_motor_preflight_rejection_does_not_open_port(self):
        with patch.object(panel, 'open_serial') as opened:
            with self.assertRaises(RuntimeError):
                panel.motor_test(self.args, FakePanel(['no']), self.root / 'out', 'U', 90)
        opened.assert_not_called()

    def test_guard_blocks_changed_or_unsafe_switch_before_dispatch(self):
        class Switches:
            expected_mode = 'L1'
            def __init__(self, mode, safe):
                self.selected, self.enabled = mode, safe
            def mode(self):
                return self.selected
            def safe(self):
                return self.enabled
        from unittest.mock import Mock
        link = Mock()
        for mode, safe in [('L2', True), ('L1', False)]:
            with self.subTest(mode=mode, safe=safe), self.assertRaises(RuntimeError):
                panel.GuardedController(link, Switches(mode, safe)).send_batch(
                    [(1, 90)], safe=True, accept=lambda command: True)
        link.send_batch.assert_not_called()

    def test_failed_operation_leaves_persistent_review_marker(self):
        class Inputs:
            def poll(self):
                return {18}, 0
        class FakeUI:
            inputs = Inputs()
            def mode(self):
                return 'L1'
            def safe(self):
                return True
            def display(self, *args):
                pass
        args = SimpleNamespace(output_root=self.root)
        with patch.object(panel, 'STATE_DIR', self.root / 'state'), \
             patch.object(panel, 'scan_then_solve', side_effect=RuntimeError('test failure')) as run:
            self.assertEqual(panel.run_panel(args, FakeUI()), 1)
            marker = self.root / 'state/review-required.json'
            self.assertTrue(marker.exists())
            self.assertEqual(panel.run_panel(args, FakeUI()), 1)
            self.assertEqual(run.call_count, 1)


if __name__ == '__main__':
    unittest.main()
