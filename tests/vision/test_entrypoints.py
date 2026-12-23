import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from RPI.vision.esp32_usb import Capture
from RPI.vision.bench_camera import camera_port
from RPI.communication.transmitter import motor_port
from tools import capture_camera, detect_colors


class EntryPointTest(unittest.TestCase):
    def test_motor_port_configuration(self):
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / 'motor.json'
            config.write_text('{"version": 1, "port": "/dev/controller"}')
            self.assertEqual(motor_port(config), '/dev/controller')
            config.write_text('{"version": 1, "port": null}')
            with self.assertRaises(ValueError):
                motor_port(config)

    def test_camera_configuration(self):
        self.assertIsInstance(camera_port(), str)
        with tempfile.TemporaryDirectory() as directory:
            config = Path(directory) / "camera.json"
            config.write_text('{"version": 1, "port": "/dev/example"}')
            self.assertEqual(camera_port(config), "/dev/example")
            config.write_text('{"version": 1, "port": null}')
            with self.assertRaises(ValueError):
                camera_port(config)

    def test_capture_uses_repository_configuration_by_default(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "frame.jpg"
            with patch.object(capture_camera, "camera_port", return_value="/dev/configured"):
                with patch.object(capture_camera, "capture_once", return_value=Capture(b"jpeg")) as capture:
                    with contextlib.redirect_stdout(io.StringIO()):
                        capture_camera.main(["--output", str(output)])
            capture.assert_called_once_with("/dev/configured", timeout=15)

    def test_capture_requires_new_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "frame.jpg"
            arguments = ["--port", "fake", "--output", str(output)]
            with patch.object(capture_camera, "capture_once") as capture:
                output.touch()
                with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                    capture_camera.main(arguments)
                capture.assert_not_called()

    def test_capture_writes_image_and_metadata(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "frame.jpg"
            stdout = io.StringIO()
            with patch.object(capture_camera, "capture_once", return_value=Capture(b"jpeg")) as capture:
                with contextlib.redirect_stdout(stdout):
                    capture_camera.main(["--port", "fake", "--output", str(output)])
            capture.assert_called_once_with("fake", timeout=15)
            self.assertEqual(output.read_bytes(), b"jpeg")
            self.assertEqual(json.loads(stdout.getvalue())["freshness"], "UNVERIFIED")

    def test_saved_image_cli(self):
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("install the vision extra")
        with tempfile.TemporaryDirectory() as directory:
            image = Path(directory) / "sample.png"
            Image.new("RGB", (2, 1), "red").save(image)
            profile = Path(__file__).resolve().parents[2] / "config/vision/example.simulated.json"
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                detect_colors.main([str(image), "--colors", str(profile), "--regions",
                                    str(profile.parent / "example.regions.simulated.json")])
            result = json.loads(stdout.getvalue())
            self.assertEqual(result["observations"]["D1"]["color"], "red")
            self.assertEqual(result["observations"]["F7"]["color"], "red")
            self.assertEqual(result["profile_id"], "synthetic-example-not-calibrated")
            selected = io.StringIO()
            with contextlib.redirect_stdout(selected):
                detect_colors.main([str(image), "--colors", str(profile), "--regions",
                                    str(profile.parent / "example.regions.simulated.json"), "--region", "D1"])
            self.assertEqual(set(json.loads(selected.getvalue())["observations"]), {"D1"})

    def test_detector_reads_separate_files_on_each_call(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            image = Image.new("RGB", (2, 1))
            image.putdata([(200, 0, 0), (0, 0, 200)])
            image.save(root / "frame.png")
            (root / "regions.json").write_text(json.dumps({"D1": [0, 0, 1, 1]}))
            (root / "colors.json").write_text(json.dumps({
                "version": 2, "distance_metric": "hsv_hs_v1", "id": "test", "image_size": [2, 1],
                "facelet_references": {"D1": {"red": [200, 0, 0], "blue": [0, 0, 200]}},
                "max_distance": 20, "min_margin": 10}))
            args = [str(root / "frame.png"), "--colors", str(root / "colors.json"),
                    "--regions", str(root / "regions.json")]
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                detect_colors.main(args)
            self.assertEqual(json.loads(stdout.getvalue())["observations"]["D1"]["color"], "red")
            (root / "regions.json").write_text(json.dumps({"D1": [1, 0, 2, 1]}))
            stdout = io.StringIO()
            with contextlib.redirect_stdout(stdout):
                detect_colors.main(args)
            self.assertEqual(json.loads(stdout.getvalue())["observations"]["D1"]["color"], "blue")

    def test_detector_verbose_explains_margin_rejection(self):
        from PIL import Image
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            Image.new("RGB", (1, 1), (216, 229, 142)).save(root / "frame.png")
            (root / "regions.json").write_text(json.dumps({"D8": [0, 0, 1, 1]}))
            (root / "colors.json").write_text(json.dumps({
                "version": 2, "distance_metric": "hsv_hs_v1", "id": "test", "image_size": [1, 1],
                "facelet_references": {"D8": {"orange": [255, 214, 177], "yellow": [255, 254, 224],
                                                "green": [113, 172, 131]}},
                "max_distance": 150, "min_margin": 5}))
            args = [str(root / "frame.png"), "--colors", str(root / "colors.json"),
                    "--regions", str(root / "regions.json")]
            normal = io.StringIO()
            with contextlib.redirect_stdout(normal):
                detect_colors.main(args)
            verbose = io.StringIO()
            with contextlib.redirect_stdout(verbose):
                detect_colors.main([*args, "-v"])
            plain = json.loads(normal.getvalue())["observations"]["D8"]
            detail = json.loads(verbose.getvalue())["observations"]["D8"]
            self.assertEqual(plain["color"], "UNKNOWN")
            self.assertEqual({key: value for key, value in detail.items() if key != "details"}, plain)
            self.assertEqual([item["color"] for item in detail["details"]["references"][:2]], ["orange", "yellow"])
            self.assertTrue(detail["details"]["within_max_distance"])
            self.assertFalse(detail["details"]["margin_meets_minimum"])
            selected = io.StringIO()
            with contextlib.redirect_stdout(selected):
                detect_colors.main([*args, "-v", "--region", "D8"])
            self.assertEqual(list(json.loads(selected.getvalue())["observations"]), ["D8"])
