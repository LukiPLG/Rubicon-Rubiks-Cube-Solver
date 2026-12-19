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
        return {"version": 1, "id": "synthetic", "image_size": [2, 1],
                "references": {"red": [255, 0, 0], "blue": [0, 0, 255]},
                "regions": {"left": [0, 0, 1, 1], "right": [1, 0, 2, 1]},
                "max_distance": 50, "min_margin": 20}

    def test_measured_colors_and_ambiguous_rejection(self):
        image = self.Image.new("RGB", (2, 1))
        image.putdata([(250, 0, 0), (128, 0, 128)])
        result = classify(image, self.profile())
        self.assertEqual(result["left"]["color"], "red")
        self.assertEqual(result["right"]["color"], "UNKNOWN")

    def test_invalid_profiles_are_rejected(self):
        image = self.Image.new("RGB", (2, 1))
        for key, value in (("image_size", [3, 1]), ("max_distance", None),
                           ("regions", {"bad": [0, 0, 3, 1]}),
                           ("references", {"red": [1, 2, 3]})):
            profile = self.profile()
            profile[key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                classify(image, profile)


if __name__ == "__main__":
    unittest.main()
