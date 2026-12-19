import json
import importlib.util
from pathlib import Path
import unittest

from RPI.communication.motor_test_plan import one_motor, single_motor_suite

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("rotate_face_calibration", ROOT / "tools/rotate-face.py")
rotate_face = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rotate_face)
CommandTransmitter = rotate_face.CommandTransmitter


class MappingTest(unittest.TestCase):
    def test_composed_sign_and_bijection(self):
        profile = {"version": 1, "id": "synthetic", "faces": {
            f: {"motor": i + 1, "clockwise_sign": -1 if i % 2 else 1}
            for i, f in enumerate("URFDLB")}}
        transmitter = CommandTransmitter(profile)
        self.assertEqual(tuple(transmitter.rotate(face, angle, logical=True, preview=True)
                               for face, angle in (("U", 90), ("R", 90), ("R", -90), ("R", 180))),
                         ((1, 90), (2, -90), (2, 90), (2, -180)))
        profile["faces"]["R"]["motor"] = 1
        with self.assertRaises(ValueError):
            CommandTransmitter(profile).rotate("R", 90, logical=True, preview=True)

    def test_unassigned_template_refuses_use(self):
        path = Path(__file__).resolve().parents[2] / "config/actuator.example.unassigned.json"
        with self.assertRaises(ValueError):
            CommandTransmitter(json.loads(path.read_text()))

    def test_operator_mapping_keeps_unknown_directions_blocked(self):
        path = Path(__file__).resolve().parents[2] / "config/actuator.rubik-rpi.json"
        profile = json.loads(path.read_text())
        self.assertEqual({face: entry["motor"] for face, entry in profile["faces"].items()},
                         {"R": 1, "B": 2, "F": 3, "D": 4, "L": 5, "U": 6})
        self.assertTrue(all(entry["clockwise_sign"] is None for entry in profile["faces"].values()))
        with self.assertRaises(ValueError):
            CommandTransmitter(profile).rotate("R", 90, logical=True, preview=True)

    def test_historical_sequence_remains_a_plan(self):
        plan = single_motor_suite()
        self.assertEqual(len(plan), 48)
        self.assertEqual(plan[:4], one_motor(1))
        self.assertEqual(plan[20:24], one_motor(6))
        self.assertEqual(plan[24:30], tuple((motor, 90) for motor in range(1, 7)))
        self.assertEqual(plan[30:36], tuple((motor, -90) for motor in range(6, 0, -1)))


if __name__ == "__main__":
    unittest.main()
