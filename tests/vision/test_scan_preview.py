import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'tools/scan_cube.py'

class PreviewTest(unittest.TestCase):
    def test_safe_flag_controls_proposed_turn_acceptance(self):
        for safe in (False, True):
            args = [sys.executable, str(SCRIPT), '--preview', '--output-dir', '/tmp/preview-only']
            if safe:
                args.append('--safe')
            result = json.loads(subprocess.run(args, check=True, capture_output=True, text=True).stdout)
            moves = [entry for entry in result['commands'] if entry['kind'] == 'rotation']
            self.assertTrue(moves)
            self.assertTrue(all(('--safe' in move['argv']) == safe for move in moves))
            self.assertEqual(len(result['restoration_commands']), 20)
            self.assertTrue(all(move['safe'] == safe for move in result['restoration_commands']))

    def test_safe_selects_attended_scan_and_unique_directory(self):
        from unittest.mock import patch
        from tools import scan_cube
        with patch.object(scan_cube, 'run_scan', return_value=0) as run:
            self.assertEqual(scan_cube.main(['--safe']), 0)
            first = run.call_args.args[0]
            self.assertTrue(first.safe)
            self.assertTrue(first.output_dir.name.startswith('scan-run-'))
            self.assertFalse(first.output_dir.exists())
            self.assertEqual(scan_cube.main(['--safe']), 0)
            self.assertNotEqual(first.output_dir, run.call_args.args[0].output_dir)

    def test_removed_flags_are_rejected(self):
        for flag in ('--execute', '--commissioning'):
            result = subprocess.run([sys.executable, str(SCRIPT), flag], capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('unrecognized arguments', result.stderr)

    def test_preview_remains_offline_even_with_safe_flag(self):
        from unittest.mock import patch
        from contextlib import redirect_stdout
        from io import StringIO
        from tools import scan_cube
        with patch.object(scan_cube, 'run_scan') as run, redirect_stdout(StringIO()):
            self.assertIsNone(scan_cube.main(['--safe', '--preview']))
        run.assert_not_called()
    def test_safe_uses_default_centers_and_accepts_override(self):
        from unittest.mock import patch
        from tools import scan_cube
        default = SCRIPT.parents[1] / 'config/vision/centers.template.json'
        for extra, expected in (([], default), (['--centers', '/tmp/other.json'], Path('/tmp/other.json'))):
            with self.subTest(extra=extra), patch.object(scan_cube, 'run_scan', return_value=0) as run:
                scan_cube.main(['--safe', '--output-dir', '/tmp/preview-only', *extra])
            self.assertEqual(run.call_args.args[0].centers, expected)

    def test_saved_image_reconstruction_option_is_removed(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '--output-dir', '/tmp/preview-only',
                                 '--images', '/tmp/frame.jpg'], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unrecognized arguments', result.stderr)

    def test_device_ports_use_configurations_or_explicit_overrides(self):
        from unittest.mock import patch
        from tools.scan_cube import resolve_ports
        with patch('RPI.vision.bench_camera.camera_port', return_value='/dev/camera') as camera, \
             patch('RPI.communication.transmitter.motor_port', return_value='/dev/motor') as motor:
            self.assertEqual(resolve_ports(), ('/dev/camera', '/dev/motor'))
            camera.assert_called_once_with()
            motor.assert_called_once_with()
            camera.reset_mock()
            motor.reset_mock()
            self.assertEqual(resolve_ports('/dev/other-camera', '/dev/other-motor'),
                             ('/dev/other-camera', '/dev/other-motor'))
            camera.assert_not_called()
            motor.assert_not_called()

    def test_draft_plan_requires_attended_terminal_before_hardware(self):
        import tempfile
        plan = json.loads((SCRIPT.parents[1] / 'config/scan/d-bottom-d9-hidden.simulated.json').read_text())
        samples = list(plan['view_contract']['sample_to_current_facelet'])
        colors = ['white', 'red', 'green', 'yellow', 'orange', 'blue']
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            profile, centers, output = folder / 'profile.json', folder / 'centers.json', folder / 'run'
            profile.write_text(json.dumps({'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'status': 'DRAFT',
                'image_size': [len(samples), 1],
                'facelet_references': {name: {color: [i * 40, 0, 0] for i, color in enumerate(colors)} for name in samples},
                'max_distance': 30, 'min_margin': 5}))
            regions = folder / 'regions.json'
            regions.write_text(json.dumps({name: [i, 0, i + 1, 1] for i, name in enumerate(samples)}))
            centers.write_text(json.dumps(dict(zip('URFDLB', colors))))
            result = subprocess.run([sys.executable, str(SCRIPT), '--safe', '--colors', str(profile), '--regions', str(regions),
                                     '--centers', str(centers), '--output-dir', str(output)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('hardware scan requires an attended operator terminal', result.stderr)
            self.assertFalse(output.exists())

    def test_commissioned_scan_rejects_changed_regions_before_opening_devices(self):
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.scan_cube import run_scan
        plan = json.loads((SCRIPT.parents[1] / 'config/scan/d-bottom-d9-hidden.simulated.json').read_text())
        plan['qualification']['status'] = 'BENCH_VERIFIED'
        samples = list(plan['view_contract']['sample_to_current_facelet'])
        colors = ['white', 'red', 'green', 'yellow', 'orange', 'blue']
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            profile, regions, centers = folder / 'colors.json', folder / 'regions.json', folder / 'centers.json'
            profile.write_text(json.dumps({'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'status': 'BENCH_VERIFIED',
                'image_size': [len(samples), 1], 'verified_regions_sha256': 'wrong',
                'facelet_references': {name: {color: [i * 40, 0, 0] for i, color in enumerate(colors)} for name in samples},
                'max_distance': 30, 'min_margin': 5}))
            regions.write_text(json.dumps({name: [i, 0, i + 1, 1] for i, name in enumerate(samples)}))
            centers.write_text(json.dumps(dict(zip('URFDLB', colors))))
            args = SimpleNamespace(profile=profile, regions=regions, centers=centers,
                                   output_dir=folder / 'run', settle_seconds=0, verbose=False)
            with patch('RPI.scan.physical.PhysicalBench.preflight'):
                with self.assertRaisesRegex(ValueError, 'region configuration does not match'):
                    run_scan(args, plan)
            self.assertFalse(args.output_dir.exists())

    def test_verbose_prints_only_scanned_colors(self):
        import io
        from tools.scan_cube import print_verbose_event
        out = io.StringIO()
        print_verbose_event({'event': 'move_requested', 'move': 'F'}, stream=out)
        print_verbose_event({'event': 'color_classification', 'step': 2, 'image': 'step02.jpg',
                             'observations': {'D1': {'color': 'red', 'distance': 3.0},
                                              'L9': {'color': 'white'}}}, stream=out)
        self.assertEqual(out.getvalue(), 'Step 02: D1=red L9=white\n')

    def test_declined_preflight_stops_before_serial_open(self):
        import tempfile
        from types import SimpleNamespace
        from unittest.mock import patch
        from tools.scan_cube import run_scan
        plan = json.loads((SCRIPT.parents[1] / 'config/scan/d-bottom-d9-hidden.simulated.json').read_text())
        samples = list(plan['view_contract']['sample_to_current_facelet'])
        colors = ['white', 'red', 'green', 'yellow', 'orange', 'blue']
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            profile, regions, centers = folder / 'colors.json', folder / 'regions.json', folder / 'centers.json'
            profile.write_text(json.dumps({'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'status': 'DRAFT',
                'image_size': [len(samples), 1],
                'facelet_references': {name: {color: [i * 40, 0, 0] for i, color in enumerate(colors)} for name in samples},
                'max_distance': 30, 'min_margin': 5}))
            regions.write_text(json.dumps({name: [i, 0, i + 1, 1] for i, name in enumerate(samples)}))
            centers.write_text(json.dumps(dict(zip('URFDLB', colors))))
            args = SimpleNamespace(profile=profile, regions=regions, centers=centers,
                                   output_dir=folder / 'run', settle_seconds=0, verbose=False)
            with patch('RPI.scan.physical.PhysicalBench.preflight'), \
                 patch('RPI.communication.transmitter.open_serial') as motor, \
                 patch('serial.Serial') as camera, \
                 patch('sys.stdin.isatty', return_value=True), \
                 patch('builtins.input', return_value='no'):
                with self.assertRaisesRegex(ValueError, 'did not authorize'):
                    run_scan(args, plan)
            motor.assert_not_called()
            camera.assert_not_called()
            self.assertFalse(args.output_dir.exists())

    def test_attended_scan_reaches_execution_after_baseline_review_with_fake_devices(self):
        import tempfile
        from contextlib import contextmanager
        from types import SimpleNamespace
        from unittest.mock import patch
        from RPI.scan.executor import OperatorStateCheck
        from tools.scan_cube import run_scan
        plan_path = SCRIPT.parents[1] / 'config/scan/d-bottom-d9-hidden.simulated.json'
        plan = json.loads(plan_path.read_text())
        samples = list(plan['view_contract']['sample_to_current_facelet'])
        colors = ['white', 'red', 'green', 'yellow', 'orange', 'blue']
        calls = []
        baseline = OperatorStateCheck(True, 'baseline')

        class FakeBench:
            def __init__(self, *args, **kwargs):
                self.record = None
            def preflight(self, candidate):
                pass
            def preflight_restoration(self, candidate):
                pass
            def capture_initial_state(self):
                calls.append('baseline')
                return baseline

        @contextmanager
        def fake_device(*args, **kwargs):
            calls.append('open-device')
            yield object()

        def fake_scan(candidate, bench, record, centers, *, safe, initial_check):
            calls.append('scan-and-restore')
            self.assertIs(initial_check, baseline)
            self.assertTrue(safe)
            return {'status': 'COMPLETE_UNVERIFIED', 'freshness': 'UNVERIFIED'}

        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            profile, regions, centers = folder / 'colors.json', folder / 'regions.json', folder / 'centers.json'
            profile.write_text(json.dumps({'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'status': 'DRAFT',
                'image_size': [len(samples), 1],
                'facelet_references': {name: {color: [i * 40, 0, 0] for i, color in enumerate(colors)} for name in samples},
                'max_distance': 30, 'min_margin': 5}))
            regions.write_text(json.dumps({name: [i, 0, i + 1, 1] for i, name in enumerate(samples)}))
            centers.write_text(json.dumps(dict(zip('URFDLB', colors))))
            args = SimpleNamespace(plan=plan_path, profile=profile, regions=regions, centers=centers,
                output_dir=folder / 'run', settle_seconds=0, verbose=False,
                camera_port='/fake/camera', motor_port='/fake/motor', safe=True)
            with patch('RPI.scan.physical.PhysicalBench', FakeBench), \
                 patch('RPI.scan.executor.execute_scan_and_restore', fake_scan), \
                 patch('RPI.communication.transmitter.open_serial', fake_device), \
                 patch('serial.Serial', fake_device), \
                 patch('sys.stdin.isatty', return_value=True), \
                 patch('builtins.input', return_value='yes'):
                self.assertEqual(run_scan(args, plan), 0)
            result = json.loads((args.output_dir / 'result.json').read_text())
            self.assertEqual(result['status_physical'], 'HARDWARE_PENDING')
            self.assertEqual(calls, ['baseline', 'open-device', 'open-device', 'baseline', 'scan-and-restore'])

    def test_preview_accepts_verbose_switch(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '--output-dir', '/tmp/preview-only', '-v'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)['status'], 'PREVIEW_ONLY')
