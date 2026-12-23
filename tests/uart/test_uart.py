"""Offline integration tests against the real C++ protocol parser; no devices."""
import pathlib
import json
import importlib.util
import shutil
import subprocess
import tempfile
import threading
import unittest

from RPI.communication.frame import decode, encode
from RPI.communication.link import ArduinoLink, MotionUncertain, ProtocolError, TurnNotAccepted

ROOT = pathlib.Path(__file__).resolve().parents[2]


class Endpoint:
    def __init__(self, binary):
        self.proc = subprocess.Popen([binary], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        self.moves = 0

    def send(self, data):
        self.proc.stdin.write(data.hex() + "\n")
        self.proc.stdin.flush()
        return self._result()

    def control(self, command):
        self.proc.stdin.write(command + "\n")
        self.proc.stdin.flush()
        return self._result()

    def _result(self):
        wire, count = self.proc.stdout.readline().strip().split("|")
        self.moves = int(count)
        return bytes.fromhex(wire)

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=5)
        self.proc.stdout.close()


class Port:
    timeout = 1
    write_timeout = 1

    def __init__(self, endpoint, drop_request=0, drop_ack=0, drop_done=0):
        self.endpoint = endpoint
        self.drop_request, self.drop_ack, self.drop_done = drop_request, drop_ack, drop_done
        self.commands = 0
        self.stops = 0
        self.queue = []

    def write(self, wire):
        if wire == b"!":
            self.stops += 1
            return 1
        body = decode(wire)
        if body.startswith(("M,", "P,")):
            self.commands += 1
        if body.startswith(("M,", "P,")) and self.commands == self.drop_request:
            return len(wire)
        reply = self.endpoint.send(wire)
        for line in reply.splitlines(keepends=True):
            kind = decode(line).split(",")[0]
            if self.commands == self.drop_ack and kind == "A":
                continue
            if self.commands == self.drop_done and kind == "D":
                continue
            self.queue.append(line)
        return len(wire)

    def flush(self):
        pass

    def readline(self, limit):
        return self.queue.pop(0) if self.queue else b""


class ProtocolIntegration(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.binary = str(pathlib.Path(cls.temp.name) / "endpoint")
        subprocess.run(["c++", "-std=c++11", "-Wall", "-Wextra", "-Werror", "-pedantic",
                        str(ROOT / "tests/uart/endpoint.cpp"),
                        str(ROOT / "Assets/Kod/Arduino_Protocol/Protocol.cpp"), "-o", cls.binary], check=True)
        sketch = str(pathlib.Path(cls.temp.name) / "sketch")
        subprocess.run(["c++", "-std=c++11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-I", str(ROOT / "tests/uart"),
                        str(ROOT / "tests/uart/sketch_test.cpp"),
                        str(ROOT / "Assets/Kod/Arduino_Protocol/Protocol.cpp"),
                        str(ROOT / "Assets/Kod/Arduino_Protocol/MotorDriver.cpp"), "-o", sketch], check=True)
        subprocess.run([sketch], check=True, capture_output=True, text=True)
        stop = str(pathlib.Path(cls.temp.name) / "stop")
        subprocess.run(["c++", "-std=c++11", "-Wall", "-Wextra", "-Werror", "-pedantic", "-I", str(ROOT / "tests/uart"),
                        str(ROOT / "tests/uart/stop_test.cpp"),
                        str(ROOT / "Assets/Kod/Arduino_Protocol/MotorDriver.cpp"), "-o", stop], check=True)
        subprocess.run([stop], check=True, capture_output=True, text=True)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def setUp(self):
        self.device = Endpoint(self.binary)

    def tearDown(self):
        self.device.close()

    def test_safe_mode_waits_after_each_completed_turn(self):
        port = Port(self.device)
        link = ArduinoLink(port)
        link.open_session()
        checkpoints = []

        def accept(command):
            checkpoints.append((command, self.device.moves))
            return len(checkpoints) == 1

        with self.assertRaises(TurnNotAccepted) as caught:
            link.send_batch([(1, 90), (2, 90), (3, 90)], safe=True, accept=accept)
        self.assertEqual(checkpoints, [((1, 90), 1), ((2, 90), 2)])
        self.assertEqual(caught.exception.completed, ((1, 90), (2, 90)))
        self.assertEqual(caught.exception.command, (2, 90))
        with self.assertRaises(ProtocolError):
            link.send_batch([(3, 90)])
        self.assertEqual(port.commands, 2)

    def test_safe_mode_requires_acceptance_callback_before_dispatch(self):
        port = Port(self.device)
        link = ArduinoLink(port)
        link.open_session()
        with self.assertRaises(ValueError):
            link.send_batch([(1, 90)], safe=True)
        self.assertEqual(port.commands, 0)
        self.assertEqual(link.send_batch([(1, 90)], safe=True, accept=lambda command: True), ((1, 90),))

    def test_confirmation_is_required_for_each_command(self):
        decisions = iter((True, False))
        prompts = []

        def confirm(command):
            prompts.append(command)
            return next(decisions)

        from RPI.communication.link import CommandRejected
        port = Port(self.device)
        link = ArduinoLink(port, confirm=confirm)
        link.open_session()
        with self.assertRaises(CommandRejected) as caught:
            link.send_batch([(1, 90), (2, 90), (3, 90)])
        self.assertEqual(prompts, [(1, 90), (2, 90)])
        self.assertEqual(caught.exception.completed, ((1, 90),))
        self.assertEqual(caught.exception.command, (2, 90))
        self.assertEqual((port.commands, self.device.moves), (1, 1))

    def test_batch_and_lost_ack(self):
        port = Port(self.device, drop_ack=1)
        link = ArduinoLink(port)
        link.open_session()
        self.assertEqual(link.send_batch([(1, 90), (2, -180)]), ((1, 90), (2, -180)))
        self.assertEqual(self.device.moves, 2)

    def test_device_identity_must_match(self):
        port = Port(self.device)
        link = ArduinoLink(port)
        link.open_session()
        link.verify_identity("TEST_FW", "TEST_PROFILE")
        self.assertEqual(link.send_batch([(1, 90)]), ((1, 90),))

    def test_one_arm_allows_multiple_commands_in_same_session(self):
        self.device.control("REQUIRE_ARM")
        port = Port(self.device)
        link = ArduinoLink(port)
        self.assertEqual(link.open_session(allow_disabled=True), "DISABLED")
        link.verify_identity("TEST_FW", "TEST_PROFILE")
        link.arm()
        self.assertEqual(link.send_batch([(1, 90), (5, -90)]), ((1, 90), (5, -90)))
        self.assertEqual((port.commands, self.device.moves), (2, 2))

    def test_identity_mismatch_blocks_commands(self):
        port = Port(self.device)
        link = ArduinoLink(port)
        link.open_session()
        with self.assertRaises(ProtocolError):
            link.verify_identity("OTHER_FW", "TEST_PROFILE")
        with self.assertRaises(ProtocolError):
            link.send_batch([(1, 90)])
        self.assertEqual(self.device.moves, 0)

    def test_allowed_coordinated_pair_and_unallowed_pair(self):
        port = Port(self.device)
        link = ArduinoLink(port)
        link.open_session()
        self.assertEqual(link.send_batch([(1, 90, 5, -90)]), ((1, 90, 5, -90),))
        self.assertEqual(self.device.moves, 1)
        with self.assertRaises(ProtocolError):
            link.send_batch([(1, 90, 2, 90)])
        self.assertEqual(self.device.moves, 1)

    def test_face_pair_through_host_link_and_real_parser(self):
        spec = importlib.util.spec_from_file_location("rotate_face_integration", ROOT / "tools/rotate-face.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        profile = json.loads((ROOT / "config/actuator.rubik-rpi.json").read_text())
        port = Port(self.device)
        link = ArduinoLink(port)
        result = module.CommandTransmitter(profile).rotate("R", 90, "L", -90,
                                                            controller_factory=lambda: link)
        self.assertEqual(result, ((1, -90, 5, 90),))
        self.assertEqual((port.commands, self.device.moves), (1, 1))
        with self.assertRaises(ProtocolError):
            link.send_batch([(1, 90)])

    def test_duplicate_pair_is_executed_once(self):
        sid = "ABCD1234"
        self.device.send(encode(f"H,{sid}"))
        frame = encode(f"P,{sid},1,1,90,5,-90")
        replies = self.device.send(frame).splitlines(keepends=True)
        self.assertEqual([decode(r)[0] for r in replies], ["A", "D"])
        self.assertEqual(decode(self.device.send(frame)), f"D,{sid},1")
        self.assertEqual(self.device.moves, 1)

    def test_lost_pair_completion_stops_without_replay(self):
        port = Port(self.device, drop_done=1)
        link = ArduinoLink(port)
        link.open_session()
        with self.assertRaises(MotionUncertain) as caught:
            link.send_batch([(1, 90, 5, -90), (2, 90)])
        self.assertEqual(caught.exception.command, (1, 90, 5, -90))
        self.assertEqual(caught.exception.completed, ())
        self.assertEqual((port.commands, self.device.moves), (1, 1))
        with self.assertRaises(ProtocolError):
            link.send_batch([(2, 90)])

    def test_lost_request_or_completion_stops_batch_without_replay(self):
        for fault in ("drop_request", "drop_done"):
            with self.subTest(fault=fault):
                endpoint = Endpoint(self.binary)
                try:
                    port = Port(endpoint, **{fault: 2})
                    link = ArduinoLink(port)
                    link.open_session()
                    with self.assertRaises(MotionUncertain) as caught:
                        link.send_batch([(1, 90), (2, 90), (3, 90)])
                    self.assertEqual(caught.exception.completed, ((1, 90),))
                    self.assertEqual(caught.exception.command, (2, 90))
                    self.assertEqual(port.commands, 2)
                    self.assertEqual(endpoint.moves, 1 if fault == "drop_request" else 2)
                    with self.assertRaises(ProtocolError):
                        link.send_batch([(3, 90)])
                    self.assertEqual(port.commands, 2)
                finally:
                    endpoint.close()

    def test_duplicate_conflict_out_of_order_and_reset(self):
        sid = "ABCD1234"
        self.assertEqual(decode(self.device.send(encode(f"H,{sid}"))), f"H,{sid},1,READY")
        first = encode(f"M,{sid},1,1,90")
        replies = self.device.send(first).splitlines(keepends=True)
        self.assertEqual([decode(r)[0] for r in replies], ["A", "D"])
        self.assertEqual(decode(self.device.send(first)), f"D,{sid},1")
        self.assertEqual(self.device.moves, 1)
        self.assertEqual(self.device.send(encode(f"M,{sid},1,2,90")), b"")
        self.assertEqual(self.device.send(encode(f"M,{sid},3,2,90")), b"")
        self.device.send(encode(f"H,{sid}"))
        self.assertEqual(decode(self.device.send(first)), f"D,{sid},1")
        self.device.control("RESET")
        self.assertEqual(self.device.send(first), b"")
        self.assertEqual(self.device.moves, 1)

    def test_failed_callback_is_cached_as_uncertain(self):
        sid = "ABCD1234"
        self.device.send(encode(f"H,{sid}"))
        self.device.control("FAIL")
        frame = encode(f"M,{sid},1,1,90")
        replies = self.device.send(frame).splitlines(keepends=True)
        self.assertEqual([decode(r)[0] for r in replies], ["A", "U"])
        self.assertEqual(decode(self.device.send(frame)), f"U,{sid},1")
        self.assertEqual(self.device.send(encode(f"M,{sid},2,2,90")), b"")
        self.assertEqual(decode(self.device.send(encode(f"H,{sid}"))), f"H,{sid},1,DISABLED")
        self.assertEqual(decode(self.device.send(encode(f"G,{sid}"))), f"G,{sid},DISABLED")
        self.assertEqual(self.device.moves, 1)

    def test_batch_is_validated_before_any_command(self):
        port = Port(self.device)
        link = ArduinoLink(port)
        link.open_session()
        with self.assertRaises(ValueError):
            link.send_batch([(1, 90), (7, 90)])
        self.assertEqual(port.commands, 0)
        self.assertEqual(self.device.moves, 0)

    def test_interruption_after_delivery_poisoned_link(self):
        class InterruptingPort(Port):
            def write(self, wire):
                result = super().write(wire)
                if decode(wire).startswith("M,"):
                    raise KeyboardInterrupt()
                return result

        port = InterruptingPort(self.device)
        link = ArduinoLink(port)
        link.open_session()
        with self.assertRaises(KeyboardInterrupt):
            link.send_batch([(1, 90)])
        self.assertEqual(self.device.moves, 1)
        with self.assertRaises(ProtocolError):
            link.send_batch([(2, 90)])
        self.assertEqual(port.commands, 1)

    def test_stop_request_blocks_later_commands(self):
        port = Port(self.device)
        link = ArduinoLink(port)
        link.open_session()
        link.stop()
        self.assertEqual(port.stops, 1)
        with self.assertRaises(ProtocolError):
            link.send_batch([(1, 90)])
        self.assertEqual(self.device.moves, 0)

    def test_stop_during_command_marks_it_uncertain(self):
        entered = threading.Event()
        release = threading.Event()

        class BlockingPort(Port):
            def readline(self, limit):
                if self.commands and not entered.is_set():
                    entered.set()
                    if not release.wait(5):
                        raise RuntimeError("test timeout")
                return super().readline(limit)

        port = BlockingPort(self.device)
        link = ArduinoLink(port)
        link.open_session()
        errors = []

        def move():
            try:
                link.send_batch([(1, 90), (2, 90)])
            except Exception as exc:
                errors.append(exc)

        worker = threading.Thread(target=move)
        worker.start()
        self.assertTrue(entered.wait(5))
        link.stop()
        release.set()
        worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(len(errors), 1)
        self.assertIsInstance(errors[0], MotionUncertain)
        self.assertEqual((port.commands, port.stops), (1, 1))
        with self.assertRaises(ProtocolError):
            link.send_batch([(2, 90)])

    def test_disabled_session_allows_handshake_but_no_movement(self):
        class DisabledPort(Port):
            def write(self, wire):
                body = decode(wire)
                if body.startswith("H,"):
                    self.queue.append(encode(f"H,{body[2:]},1,DISABLED"))
                    return len(wire)
                return super().write(wire)

        port = DisabledPort(self.device)
        link = ArduinoLink(port)
        self.assertEqual(link.open_session(allow_disabled=True), "DISABLED")
        with self.assertRaises(ProtocolError):
            link.send_batch([(1, 90)])
        self.assertEqual(port.commands, 0)

    def test_refused_arm_poisoned_session_without_movement(self):
        class DisabledPort(Port):
            def write(self, wire):
                body = decode(wire)
                if body.startswith("H,"):
                    self.queue.append(encode(f"H,{body[2:]},1,DISABLED"))
                    return len(wire)
                if body.startswith("G,"):
                    self.queue.append(encode(f"G,{body[2:]},DISABLED"))
                    return len(wire)
                return super().write(wire)

        port = DisabledPort(self.device)
        link = ArduinoLink(port)
        link.open_session(allow_disabled=True)
        with self.assertRaises(ProtocolError):
            link.arm()
        with self.assertRaises(ProtocolError):
            link.send_batch([(1, 90)])
        self.assertEqual(self.device.moves, 0)

    def test_corruption_split_frames_and_resynchronization(self):
        sid = "ABCD1234"
        hello = encode(f"H,{sid}")
        self.assertEqual(self.device.send(hello[:5]), b"")
        self.assertEqual(decode(self.device.send(hello[5:])), f"H,{sid},1,READY")
        frame = encode(f"M,{sid},1,1,90")
        bad = bytearray(frame)
        bad[4] ^= 1
        self.assertEqual(self.device.send(bytes(bad)), b"")
        self.assertEqual(self.device.moves, 0)
        self.assertEqual(self.device.send(b"x" * 100 + b"\n"), b"")
        self.assertEqual(self.device.send(frame[:4]), b"")
        self.device.control("WAIT")
        self.assertEqual(self.device.send(frame[4:]), b"")
        replies = self.device.send(frame + frame).splitlines(keepends=True)
        self.assertEqual([decode(r)[0] for r in replies], ["A", "D", "D"])
        self.assertEqual(self.device.moves, 1)


if __name__ == "__main__":
    unittest.main()
