import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from RPI.communication.link import MotionUncertain, TurnNotAccepted
from RPI.communication import transmitter
from RPI.domain import Cube, MoveSequence
from RPI.scan.executor import OperatorStateCheck
from RPI.scan.facelet_format import facelet_grids
from tools import control_panel as panel


class FakePanel:
    def __init__(self, answers, safe=True):
        self.answers = iter(answers)
        self.prompts = []
        self.moves = []
        self.enabled = safe
    def safe(self):
        return self.enabled
    def ask(self, prompt):
        self.prompts.append(prompt)
        return next(self.answers)
    def show_move(self, move):
        self.moves.append(str(move))
    def acknowledge_uncertain(self, trace_path):
        raise AssertionError('unexpected uncertain motion')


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
                if safe and not accept(commands[0]):
                    raise TurnNotAccepted('rejected', commands, commands[0])
        def run(args, plan, *, ask, after_scan, wrap_controller, serial_factory):
            state.append('scan_restored')
            after_scan(scan_path, Link(), Bench())
            return 0
        return run

    def test_solve_handoff_uses_same_controller_and_safe_acceptance(self):
        state = []
        fake = FakePanel(['yes', 'yes'])
        with patch.object(panel, 'run_scan', self.fake_scan(state)), \
             patch.object(panel.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")):
            self.assertEqual(panel.scan_then_solve(self.args, fake, self.root / 'out'), 0)
        self.assertEqual(state[:2], ['scan_restored', 'state_check'])
        sends = [item for item in state if isinstance(item, tuple)]
        self.assertEqual(len(sends), 1)
        self.assertTrue(sends[0][2])
        self.assertEqual(fake.moves, ["U'"])
        self.assertEqual(state[-1], sends[0])

    def test_outdated_scan_script_fails_before_opening_devices(self):
        def old_run_scan(args, plan, *, ask, after_scan, wrap_controller):
            raise AssertionError('outdated scanner must not be invoked')
        with patch.object(panel, 'run_scan', old_run_scan):
            with self.assertRaisesRegex(RuntimeError, 'Update tools/scan_cube.py'):
                panel.scan_then_solve(self.args, FakePanel([]), self.root / 'out')

    def test_changed_scan_or_rejected_restoration_blocks_motion(self):
        for options in ({'changes': True}, {'denied': True}):
            state = []
            with self.subTest(options=options), patch.object(panel, 'run_scan', self.fake_scan(state, **options)), \
                 patch.object(panel.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")):
                with self.assertRaises((ValueError, RuntimeError)):
                    panel.scan_then_solve(self.args, FakePanel(['yes']), self.root / 'out')
            self.assertFalse(any(isinstance(item, tuple) for item in state))

    def test_rejected_turn_stops_before_later_dispatch(self):
        state = []
        with patch.object(panel, 'run_scan', self.fake_scan(state)), \
             patch.object(panel.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")):
            with self.assertRaises(TurnNotAccepted):
                panel.scan_then_solve(self.args, FakePanel(['yes', 'no']), self.root / 'out')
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

    def test_checkpoint_waits_for_s1_and_ignores_encoder(self):
        class Inputs:
            armed = {18: True, 22: True}
            events = iter([({22}, 0), (set(), 0), ({18}, 0)])
            def poll(self):
                return next(self.events)
        ui = panel.Panel.__new__(panel.Panel)
        ui.inputs = Inputs()
        ui.controls_unchanged = lambda: True
        ui.display = lambda *args: None
        with patch.object(panel.time, 'sleep'):
            self.assertEqual(ui.ask('Check turn'), 'yes')

    def test_long_checkpoint_displays_all_pages_before_acceptance(self):
        class Inputs:
            armed = {18: True, 22: True}
            events = iter([({18}, 0), ({18}, 0), ({18}, 0)])
            def poll(self):
                return next(self.events)
        ui = panel.Panel.__new__(panel.Panel)
        ui.inputs = Inputs()
        ui.controls_unchanged = lambda: True
        screens = []
        ui.display = lambda *args: screens.append(args)
        with patch.object(panel.time, 'sleep'):
            self.assertEqual(ui.ask('Check cube before accepting'), 'yes')
        self.assertEqual(screens, [('Check cube', 'S1 NEXT'), ('before accepting', 'S1 ACCEPT')])

    def test_classification_scrolls_in_both_directions_and_accepts_with_one_press(self):
        class Inputs:
            armed = {18: True, 22: True}
            events = iter([(set(), 1), (set(), -1), ({18}, 0)])
            def poll(self): return next(self.events)
        ui = panel.Panel.__new__(panel.Panel)
        ui.inputs = Inputs()
        ui.controls_unchanged = lambda: True
        screens = []
        ui.display = lambda *args: screens.append(args)
        with patch.object(panel.time, 'sleep'):
            self.assertEqual(ui.ask('Classification: a=red b=blue c=green. Accept classification?'), 'yes')
        self.assertEqual(screens, [('a=red b=blue', 'ENC SCROLL S1 OK'),
                                   ('c=green', 'ENC SCROLL S1 OK'),
                                   ('a=red b=blue', 'ENC SCROLL S1 OK')])

    def test_error_message_stays_visible_until_acknowledged(self):
        class Inputs:
            armed = {18: True}
            events = iter([(set(), 0), ({18}, 0), ({18}, 0)])
            def poll(self): return next(self.events)
        ui = panel.Panel.__new__(panel.Panel)
        ui.inputs = Inputs()
        screens = []
        ui.display = lambda *args: screens.append(args)
        with patch.object(panel.time, 'sleep'):
            ui.show_error('Camera not found')
        self.assertEqual(screens, [('Camera not found', 'S1 OK'), ('Camera not found', 'S1 OK')])

    def test_uncertain_motion_uses_panel_callback_before_port_release(self):
        from unittest.mock import MagicMock
        import sys
        device = MagicMock()
        device.timeout = device.write_timeout = 5
        device.__enter__.return_value = device
        link = MagicMock()
        callbacks = []
        def acknowledge(path):
            self.assertTrue(path.exists())
            device.__exit__.assert_not_called()
            callbacks.append(path)
        with patch.object(transmitter, 'BENCH_LOCK', str(self.root / 'bench.lock')), \
             patch.object(transmitter.Path, 'home', return_value=self.root), \
             patch.dict(sys.modules, {'serial': SimpleNamespace(Serial=lambda *a, **k: device)}), \
             patch.object(transmitter, 'ArduinoLink', return_value=link), \
             patch.object(transmitter.time, 'sleep'):
            with self.assertRaises(MotionUncertain):
                with transmitter.open_serial('/fake', on_uncertain=acknowledge):
                    raise MotionUncertain('unknown', (), (1, 90))
        self.assertEqual(len(callbacks), 1)
        device.__exit__.assert_called_once()

    def test_motor_safe_off_does_not_prompt_after_turn(self):
        from unittest.mock import MagicMock
        ui = FakePanel([], safe=False)
        ui.controls_unchanged = lambda: True
        controller = MagicMock()
        with patch.object(panel, 'open_serial') as opened:
            opened.return_value.__enter__.return_value = controller
            self.assertFalse(panel.motor_test(self.args, ui, 'U', 90))
        controller.send_batch.assert_called_once()
        self.assertFalse(controller.send_batch.call_args.kwargs['safe'])
        self.assertEqual(ui.prompts, [])

    def test_motor_safe_on_asks_for_post_turn_acceptance(self):
        from unittest.mock import MagicMock
        ui = FakePanel(['yes'], safe=True)
        ui.controls_unchanged = lambda: True
        controller = MagicMock()
        controller.send_batch.side_effect = lambda commands, *, safe, accept: accept(commands[0])
        with patch.object(panel, 'open_serial') as opened:
            opened.return_value.__enter__.return_value = controller
            self.assertTrue(panel.motor_test(self.args, ui, 'U', 90))
        self.assertEqual(ui.prompts, ['Check U +90?'])

    def test_guard_blocks_changed_switch_or_inconsistent_safe_mode(self):
        class Switches:
            def __init__(self, unchanged, safe):
                self.unchanged, self.enabled = unchanged, safe
            def controls_unchanged(self):
                return self.unchanged
            def safe(self):
                return self.enabled
        from unittest.mock import Mock
        link = Mock()
        with self.assertRaises(RuntimeError):
            panel.GuardedController(link, Switches(False, True)).send_batch(
                [(1, 90)], safe=True, accept=lambda command: True)
        with self.assertRaises(ValueError):
            panel.GuardedController(link, Switches(True, False)).send_batch(
                [(1, 90)], safe=True, accept=lambda command: True)
        with self.assertRaises(ValueError):
            panel.GuardedController(link, Switches(True, False)).send_batch(
                [(1, 90), (2, 90)], safe=False, accept=None)
        link.send_batch.assert_not_called()
        panel.GuardedController(link, Switches(True, False)).send_batch(
            [(1, 90)], safe=False, accept=None)
        link.send_batch.assert_called_once_with([(1, 90)], safe=False, accept=None)

    def test_safe_defaults_on_and_switch_changes_select_mode(self):
        class GPIO:
            HIGH, LOW, BCM, IN, OUT, PUD_UP = 1, 0, 0, 0, 1, 0
            def __init__(self, position):
                self.values = {p: 1 for p in (18, 22, 11, 15, 9, 14, 10, 7, 17, 21)}
                self.values[9 if position == 'L1' else 14] = 0
            def setmode(self, *_): pass
            def setup(self, *_, **__): pass
            def input(self, pin): return self.values[pin]
        for start in ('L1', 'L2'):
            with self.subTest(start=start):
                gpio = GPIO(start)
                ui = panel.Panel(gpio, None)
                self.assertTrue(ui.safe())
                def set_switch(pos):
                    gpio.values[9], gpio.values[14] = ((0, 1) if pos == 'L1' else (1, 0))
                    ui.inputs.stable[9], ui.inputs.stable[14] = gpio.values[9], gpio.values[14]
                    ui.update_safe_selection()
                set_switch('L1')
                self.assertTrue(ui.safe())
                gpio.values[11] = ui.inputs.stable[11] = 0
                ui.expected_mode = 'L1'
                ui.expected_safe_switch = 'L1'
                self.assertTrue(ui.controls_unchanged())
                gpio.values[9] = 1
                self.assertFalse(ui.controls_unchanged())
                set_switch('L2')
                self.assertFalse(ui.safe())
                set_switch('L1')
                self.assertTrue(ui.safe())

    def test_scan_handoff_safe_off_still_requires_turn_acceptance(self):
        state = []
        with patch.object(panel, 'run_scan', self.fake_scan(state)), \
             patch.object(panel.RubiksSolver, 'plan', return_value=MoveSequence.parse("U'")):
            with self.assertRaises(RuntimeError):
                panel.scan_then_solve(self.args, FakePanel(['yes', 'no'], safe=False), self.root / 'out')
        self.assertEqual(len([s for s in state if isinstance(s, tuple)]), 1)
        self.assertFalse(state[-1][2])

    def test_failed_operation_returns_to_panel(self):
        class Inputs:
            def __init__(self):
                self.events = iter([{18}, {18}])
            def poll(self):
                try:
                    return next(self.events), 0
                except StopIteration:
                    raise KeyboardInterrupt
        class FakeUI:
            def __init__(self):
                self.inputs = Inputs()
                self.screens = []
            def mode(self):
                return 'L1'
            def safe(self):
                return True
            def update_safe_selection(self):
                return 'L1'
            def display(self, *args):
                self.screens.append(args)
            def show_error(self, message):
                self.screens.append(('ERROR', message))
        args = SimpleNamespace(output_root=self.root)
        with patch.object(panel, 'STATE_DIR', self.root / 'state'), \
             patch.object(panel, 'scan_then_solve', side_effect=RuntimeError('test failure')) as run, \
             patch.object(panel.time, 'sleep'):
            ui = FakeUI()
            with self.assertRaises(KeyboardInterrupt):
                panel.run_panel(args, ui)
            self.assertFalse((self.root / 'state/review-required.json').exists())
            self.assertIn(('ERROR', 'Error: test failure'), ui.screens)
            self.assertEqual(run.call_count, 2)

    def test_safe_off_motor_returns_to_panel(self):
        class Inputs:
            def __init__(self):
                self.events = iter([{18}, {18}])
            def poll(self):
                try:
                    return next(self.events), 0
                except StopIteration:
                    raise KeyboardInterrupt
        class UI:
            def __init__(self):
                self.inputs = Inputs()
                self.screens = []
            def mode(self): return 'L2'
            def safe(self): return False
            def update_safe_selection(self): return 'L2'
            def display(self, *args): self.screens.append(args)
        ui = UI()
        with patch.object(panel, 'STATE_DIR', self.root / 'state'), \
             patch.object(panel, 'motor_test', return_value=False) as motor, \
             patch.object(panel.time, 'sleep'):
            with self.assertRaises(KeyboardInterrupt):
                panel.run_panel(SimpleNamespace(output_root=self.root), ui)
        marker = self.root / 'state/review-required.json'
        self.assertFalse(marker.exists())
        self.assertEqual(motor.call_count, 2)
        self.assertIn(('OPERATION ENDED', ''), ui.screens)


if __name__ == '__main__':
    unittest.main()
