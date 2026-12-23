import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / 'tools/draw_regions.py'


class DrawRegionsTest(unittest.TestCase):
    def test_draws_configured_box_and_preserves_input(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = root / 'input.png'
            Image.new('RGB', (100, 100), 'white').save(image)
            original = image.read_bytes()
            regions = root / 'regions.json'
            regions.write_text(json.dumps({'D1': [40, 40, 80, 80]}))
            output = root / 'overlay.png'
            subprocess.run([sys.executable, str(SCRIPT), str(image), '--regions', str(regions),
                            '--output', str(output), '--scale', '3'], check=True, capture_output=True)
            with Image.open(output) as result:
                self.assertEqual(result.getpixel((180, 120)), (255, 0, 255))
                self.assertEqual(result.getpixel((180, 180)), (255, 255, 255))
            self.assertEqual(image.read_bytes(), original)

    def test_rejects_bad_box_and_existing_output(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image, regions, output = root / 'input.png', root / 'regions.json', root / 'overlay.png'
            Image.new('RGB', (10, 10), 'white').save(image)
            regions.write_text(json.dumps({'D1': [1, 1, 11, 5]}))
            args = [sys.executable, str(SCRIPT), str(image), '--regions', str(regions), '--output', str(output)]
            self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
            self.assertFalse(output.exists())
            regions.write_text(json.dumps({'D1': [1, 1, 5, 5]}))
            output.write_bytes(b'preserve this file')
            self.assertNotEqual(subprocess.run(args, capture_output=True).returncode, 0)
            self.assertEqual(output.read_bytes(), b'preserve this file')
