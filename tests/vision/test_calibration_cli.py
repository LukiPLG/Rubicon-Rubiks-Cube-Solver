import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from tools.calibrate_colors import main


class CalibrationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from PIL import Image
        except ImportError:
            raise unittest.SkipTest('install vision extra')
        cls.Image = Image

    def test_sample_prints_only_selected_region_rgb(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = self.Image.new('RGB', (3, 1), 'blue')
            image.putpixel((1, 0), (200, 20, 0))
            image.putpixel((2, 0), (240, 40, 0))
            image.save(root / 'frame.png')
            (root / 'regions.json').write_text(json.dumps({'D1': [1, 0, 3, 1]}))
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                main(['sample', str(root / 'frame.png'), '--region', 'D1',
                      '--regions', str(root / 'regions.json')])
            self.assertEqual(json.loads(output.getvalue()), [220, 30, 0])
            self.assertEqual(sorted(path.name for path in root.iterdir()), ['frame.png', 'regions.json'])

    def test_invalid_or_unknown_region_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.Image.new('RGB', (1, 1)).save(root / 'frame.png')
            (root / 'regions.json').write_text(json.dumps({'D1': [0, 0, 2, 1]}))
            for region in ('D1', 'missing'):
                with self.subTest(region=region), contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as result:
                    main(['sample', str(root / 'frame.png'), '--region', region,
                          '--regions', str(root / 'regions.json')])
                self.assertEqual(result.exception.code, 2)

    def test_diagram_is_available(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main(['diagram'])
        for position in ('*D1', '*D2', '*D3', '*D4', '*D6', '*D7', '*D8', '*F7', '*L9'):
            self.assertIn(position, output.getvalue())
        self.assertNotIn('*D5', output.getvalue())
        self.assertNotIn('*D9', output.getvalue())
