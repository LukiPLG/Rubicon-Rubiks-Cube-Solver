"""Exercise local link messages without opening a device or socket."""
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace
import unittest

from RPI.communication.link import CommandRejected
from RPI.communication.socket_link import read_message, write_message

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('link_owner', ROOT / 'tools/arduino-link.py')
owner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(owner)


class LocalMessageTest(unittest.TestCase):
    def test_batch_and_refusal(self):
        class FakeLink:
            def send_batch(self, commands, **kwargs):
                if commands[-1][0] == 2:
                    raise CommandRejected((tuple(commands[0]),), commands[-1], 'operator declined command')
                return commands

        for commands, status in (([(1, 90), (3, -90)], 'completed'),
                                 ([(1, 90), (2, 90)], 'rejected')):
            request = io.BytesIO()
            write_message(request, {'commands': commands})
            request.seek(0)
            response = io.BytesIO()
            handler = owner.Handler.__new__(owner.Handler)
            handler.rfile = request
            handler.wfile = response
            handler.server = SimpleNamespace(link=FakeLink())
            handler.handle()
            response.seek(0)
            result = read_message(response)
            self.assertEqual(result['status'], status)
            if status == 'rejected':
                self.assertEqual(result['completed'], [[1, 90]])
                self.assertEqual(result['message'], 'operator declined command')


if __name__ == '__main__':
    unittest.main()
