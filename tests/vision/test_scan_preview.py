import json
from pathlib import Path
import subprocess
import sys
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / 'tools/scan_cube.py'

class PreviewTest(unittest.TestCase):
    def test_safe_flag_controls_proposed_turn_acceptance(self):
        for safe in (False, True):
            args = [sys.executable, str(SCRIPT), '--output-dir', '/tmp/preview-only']
            if safe:
                args.append('--safe')
            result = json.loads(subprocess.run(args, check=True, capture_output=True, text=True).stdout)
            moves = [entry for entry in result['commands'] if entry['kind'] == 'rotation']
            self.assertTrue(moves)
            self.assertTrue(all(('--safe' in move['argv']) == safe for move in moves))
    def test_execute_uses_default_centers_and_accepts_override(self):
        from unittest.mock import patch
        from tools import scan_cube
        default = SCRIPT.parents[1] / 'config/vision/centers.template.json'
        for extra, expected in (([], default), (['--centers', '/tmp/other.json'], Path('/tmp/other.json'))):
            with self.subTest(extra=extra), patch.object(scan_cube, 'run_scan', return_value=0) as run:
                scan_cube.main(['--execute', '--output-dir', '/tmp/preview-only', *extra])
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

    def test_simulated_plan_cannot_open_hardware(self):
        import tempfile
        plan = json.loads((SCRIPT.parents[1] / 'config/scan/d-bottom-d9-hidden.simulated.json').read_text())
        samples = list(plan['view_contract']['sample_to_current_facelet'])
        colors = ['white', 'red', 'green', 'yellow', 'orange', 'blue']
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            profile, centers, output = folder / 'profile.json', folder / 'centers.json', folder / 'run'
            profile.write_text(json.dumps({'version': 2, 'distance_metric': 'hsv_hs_v1', 'id': 'test', 'status': 'BENCH_VERIFIED',
                'image_size': [len(samples), 1],
                'facelet_references': {name: {color: [i * 40, 0, 0] for i, color in enumerate(colors)} for name in samples},
                'max_distance': 30, 'min_margin': 5}))
            regions = folder / 'regions.json'
            regions.write_text(json.dumps({name: [i, 0, i + 1, 1] for i, name in enumerate(samples)}))
            centers.write_text(json.dumps(dict(zip('URFDLB', colors))))
            result = subprocess.run([sys.executable, str(SCRIPT), '--execute', '--colors', str(profile), '--regions', str(regions),
                                     '--centers', str(centers), '--output-dir', str(output)],
                                    capture_output=True, text=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn('scan plan is not bench commissioned', result.stderr)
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
                                   output_dir=folder / 'run', settle_seconds=0, commissioning=False, verbose=False)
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

    def test_preview_accepts_verbose_switch(self):
        result = subprocess.run([sys.executable, str(SCRIPT), '--output-dir', '/tmp/preview-only', '-v'],
                                capture_output=True, text=True)
        self.assertEqual(result.returncode, 0)
        self.assertEqual(json.loads(result.stdout)['status'], 'PREVIEW_ONLY')
