import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from RPI.vision.esp32_usb import Capture
from RPI.vision.bench_camera import camera_port
from tools import capture_camera, detect_colors


class EntryPointTest(unittest.TestCase):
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
                detect_colors.main([str(image), str(profile)])
            result = json.loads(stdout.getvalue())
            self.assertEqual(result["observations"]["left"]["color"], "red")
            self.assertEqual(result["observations"]["right"]["color"], "red")
            self.assertEqual(result["profile_id"], "synthetic-example-not-calibrated")
