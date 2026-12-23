import unittest

from RPI.vision.esp32_usb import CaptureError, capture
from RPI.vision.colors import classify


class Port:
    timeout = 1
    write_timeout = 1

    def __init__(self, header, chunks, written=8):
        self.header, self.chunks, self.written = header, list(chunks), written
        self.requests = []

    def write(self, data):
        self.requests.append(data)
        return self.written

    def flush(self):
        pass

    def readline(self, limit):
        return self.header[:limit]

    def read(self, size):
        if not self.chunks:
            return b""
        chunk = self.chunks.pop(0)
        assert len(chunk) <= size
        return chunk


class CameraTest(unittest.TestCase):
    def test_fragmented_jpeg_and_freshness(self):
        port = Port(b"IMG 6\n", [b"\xff\xd8", b"ab", b"\xff\xd9"])
        result = capture(port)
        self.assertEqual(result.jpeg, b"\xff\xd8ab\xff\xd9")
        self.assertEqual(result.freshness, "UNVERIFIED")
        self.assertEqual(port.requests, [b"CAPTURE\n"])

    def test_bad_or_missing_data_fails_without_retry(self):
        cases = [(b"IMG 6\n", [b"\xff\xd8"]), (b"IMG 9999999\n", []),
                 (b"CAPTURE_ERROR\n", []), (b"IMG 4", []),
                 (b"IMG 4\n", [b"abcd"]), (b"IMG -1\n", [])]
        for header, chunks in cases:
            with self.subTest(header=header):
                port = Port(header, chunks)
                with self.assertRaises(CaptureError):
                    capture(port)
                self.assertEqual(port.requests, [b"CAPTURE\n"])

    def test_partial_write_fails(self):
        with self.assertRaises(CaptureError):
            capture(Port(b"", [], written=2))


class ColorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            from PIL import Image
        except ImportError:
            raise unittest.SkipTest("install vision extra to test color classification")
        cls.Image = Image

    def profile(self):
        refs = {"red": [255, 0, 0], "blue": [0, 0, 255]}
        return {"version": 2, "distance_metric": "hsv_hs_v1", "id": "synthetic", "image_size": [2, 1],
                "facelet_references": {"D1": dict(refs), "F7": dict(refs)},
                "max_distance": 50, "min_margin": 20}

    def test_measured_colors_and_ambiguous_rejection(self):
        image = self.Image.new("RGB", (2, 1))
        image.putdata([(250, 0, 0), (128, 0, 128)])
        regions = {"D1": [0, 0, 1, 1], "F7": [1, 0, 2, 1]}
        result = classify(image, self.profile(), regions)
        self.assertEqual(result["D1"]["color"], "red")
        self.assertEqual(result["F7"]["color"], "UNKNOWN")

    def test_invalid_profiles_are_rejected(self):
        image = self.Image.new("RGB", (2, 1))
        regions = {"D1": [0, 0, 1, 1], "F7": [1, 0, 2, 1]}
        for key, value in (("image_size", [3, 1]), ("max_distance", None),
                           ("facelet_references", {"D1": {"red": [1, 2, 3]}}),
                           ("version", 1)):
            profile = self.profile()
            profile[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                classify(image, profile, regions)
        with self.assertRaises(ValueError):
            classify(image, self.profile(), {"D1": [0, 0, 3, 1]})

    def test_verbose_reports_clipping_as_diagnostic(self):
        image = self.Image.new("RGB", (2, 1))
        image.putdata([(255, 0, 0), (255, 252, 255)])
        profile = self.profile()
        profile["facelet_references"] = {"D1": profile["facelet_references"]["D1"]}
        result = classify(image, profile, {"D1": [0, 0, 2, 1]}, verbose=True)["D1"]["details"]
        self.assertEqual(result["fraction_any_channel_255"], 1.0)
        self.assertEqual(result["fraction_all_channels_at_least_250"], 0.5)


if __name__ == "__main__":
    unittest.main()
