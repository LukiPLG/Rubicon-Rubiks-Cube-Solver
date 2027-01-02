import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image
from RPI.scan.physical import PhysicalBench
from RPI.domain.moves import LogicalMove
from RPI.vision.esp32_usb import Capture

class Transmitter:
    def rotate(self, face, angle, *, preview):
        assert preview
        return (1, -angle)

class Controller:
    def __init__(self):
        self.commands = []
        self.safe_modes = []
    def send_batch(self, commands, *, safe, accept=None):
        self.commands.extend(commands)
        self.safe_modes.append(safe)
        if safe and (accept is None or not accept(commands[0])):
            raise RuntimeError('operator declined')
        return commands

class PhysicalScanTest(unittest.TestCase):
    def make_bench(self, folder, controller):
        plan = {'qualification': {'status': 'BENCH_VERIFIED'}}
        profile = {'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'status': 'BENCH_VERIFIED', 'verified_distance_metric': 'hsv_hs_v1', 'image_size': [1, 1],
                   'facelet_references': {'a': {'red': [255, 0, 0], 'blue': [0, 0, 255]}},
                   'max_distance': 50, 'min_margin': 10}
        return PhysicalBench(plan, profile, controller, object(), folder, regions={'a': [0, 0, 1, 1]})

    def test_move_is_blocking_and_requires_physical_acceptance(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            controller = Controller()
            bench = self.make_bench(folder, controller)
            with patch('builtins.input', return_value='y'):
                evidence = bench.rotate(LogicalMove('D', 1), safe=False)
            self.assertEqual(controller.commands, [(1, -90)])
            self.assertEqual(controller.safe_modes, [False])
            self.assertTrue(evidence.physical_agreement)

    def test_panel_yes_accepts_turn_in_both_modes(self):
        for safe in (True, False):
            with self.subTest(safe=safe), tempfile.TemporaryDirectory() as folder, \
                 patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
                controller = Controller()
                bench = self.make_bench(folder, controller)
                bench.ask = lambda prompt: 'yes'
                self.assertTrue(bench.rotate(LogicalMove('D', 1), safe=safe).physical_agreement)
                self.assertEqual(controller.safe_modes, [safe])

    def test_capture_preserves_raw_image_and_unverified_freshness(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            raw = io.BytesIO()
            Image.new('RGB', (1, 1), 'red').save(raw, format='PNG')
            with patch('RPI.scan.physical.capture', return_value=Capture(raw.getvalue())), patch('builtins.input', return_value='yes'):
                evidence = bench.capture(0)
            self.assertEqual(Path(evidence.evidence_id).read_bytes(), raw.getvalue())
            self.assertFalse(evidence.fresh_after_barrier)
            self.assertEqual(evidence.observations['a']['color'], 'red')

    def test_classification_only_does_not_claim_image_visibility(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            bench.classification_only = True
            prompts = []
            bench.ask = lambda prompt: prompts.append(prompt) or 'yes'
            raw = io.BytesIO()
            Image.new('RGB', (1, 1), 'red').save(raw, format='PNG')
            with patch('RPI.scan.physical.capture', return_value=Capture(raw.getvalue())):
                evidence = bench.capture(0)
            self.assertFalse(evidence.visibility_verified)
            self.assertTrue(evidence.classification_accepted)
            self.assertIn('a=red', prompts[0])
            self.assertNotIn('Inspect', prompts[0])

    def test_restoration_preflight_translates_moves_without_sending(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            controller = Controller()
            bench = self.make_bench(folder, controller)
            bench.plan['restore_moves'] = [{'face': 'D', 'quarter_turns': 3}]
            bench.preflight_restoration(bench.plan)
            self.assertEqual(controller.commands, [])

    def test_state_checkpoint_returns_operator_observation(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            with patch('builtins.input', return_value='yes'):
                check = bench.capture_initial_state()
            self.assertTrue(check.accepted)
            self.assertEqual(check.checkpoint_id, 'operator-initial')

    def test_panel_state_is_recorded_as_assumed_without_prompt(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            bench.panel_mode = True
            bench.ask = lambda prompt: self.fail('unexpected state prompt')
            check = bench.capture_initial_state()
            self.assertTrue(check.accepted)
            self.assertEqual(check.checkpoint_id, 'panel-assumed-initial')

    def test_panel_turn_prompt_is_short(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            bench.panel_mode = True
            prompts = []
            bench.ask = lambda prompt: prompts.append(prompt) or 'yes'
            bench.rotate(LogicalMove('D', 1), safe=True)
            self.assertEqual(prompts, ['Check D?'])

    def test_panel_displays_move_before_dispatch(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            events = []
            class Link:
                def send_batch(self, commands, *, safe, accept):
                    events.append('send')
                    self.assert_safe = safe
                    accept(commands[0])
            bench = self.make_bench(folder, Link())
            bench.panel_mode = True
            bench.on_move = lambda move: events.append(str(move))
            bench.ask = lambda prompt: 'yes'
            bench.rotate(LogicalMove('D', 3), safe=True)
            self.assertEqual(events, ["D'", 'send'])

    def test_denied_state_checkpoint_is_not_accepted(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            with patch('builtins.input', return_value='no'):
                check = bench.capture_initial_state()
            self.assertFalse(check.accepted)

    def test_verbose_capture_prints_classification_summary(self):
        import contextlib
        import io as text_io
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            bench.verbose = True
            raw = io.BytesIO()
            Image.new('RGB', (1, 1), 'red').save(raw, format='PNG')
            with patch('RPI.scan.physical.capture', return_value=Capture(raw.getvalue())), patch('builtins.input', return_value='yes'):
                output = text_io.StringIO()
                with contextlib.redirect_stderr(output):
                    evidence = bench.capture(0)
            self.assertIn('references', evidence.observations['a']['details'])
            self.assertIn('Step 00: a=red', output.getvalue())

    def test_uncommissioned_actuator_stops_in_preflight(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            bench.actuator['status'] = 'UNCOMMISSIONED'
            with self.assertRaises(ValueError):
                bench.preflight(bench.plan)

    def test_draft_scan_profile_still_requires_calibrated_actuators(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            bench.plan['qualification']['status'] = 'SIMULATION_ONLY'
            bench.profile['status'] = 'DRAFT'
            bench.actuator['status'] = 'COMMISSIONED'
            bench.preflight(bench.plan)
            bench.actuator['status'] = 'UNCOMMISSIONED'
            with self.assertRaises(ValueError):
                bench.preflight(bench.plan)

    def test_old_color_qualification_does_not_cover_new_metric(self):
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            bench = self.make_bench(folder, Controller())
            bench.actuator['status'] = 'BENCH_VERIFIED'
            del bench.profile['verified_distance_metric']
            with self.assertRaisesRegex(ValueError, 'color distance metric'):
                bench.preflight(bench.plan)
            del bench.profile['distance_metric']
            with self.assertRaisesRegex(ValueError, 'color distance metric'):
                bench.preflight(bench.plan)

    def test_motion_and_captures_in_order_with_fake_hardware(self):
        from RPI.scan.executor import execute_scan
        with tempfile.TemporaryDirectory() as folder, patch('RPI.scan.physical.CommandTransmitter', return_value=Transmitter()):
            controller = Controller()
            bench = self.make_bench(folder, controller)
            bench.actuator['status'] = 'BENCH_VERIFIED'
            bench.plan['steps'] = [
                {'step': 0, 'moves_before_capture': [], 'sample_to_initial_facelet': {'a': 'D1'}},
                {'step': 1, 'moves_before_capture': [{'face': 'D', 'quarter_turns': 1}],
                 'sample_to_initial_facelet': {'a': 'D3'}}]
            raw = io.BytesIO()
            Image.new('RGB', (1, 1), 'red').save(raw, format='PNG')
            answers = iter(['yes', 'y', 'yes'])
            with patch('RPI.scan.physical.capture', return_value=Capture(raw.getvalue())), \
                 patch('builtins.input', side_effect=lambda *args: next(answers)):
                observations = execute_scan(bench.plan, bench, safe=True, assume_fresh=True)
            self.assertEqual(controller.commands, [(1, -90)])
            self.assertEqual(len(observations), 2)
            self.assertTrue((Path(folder) / 'step00.jpg').exists())
            self.assertTrue((Path(folder) / 'step01.jpg').exists())
