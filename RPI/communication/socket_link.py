"""Local client for a serial-link owner."""
import json
import socket

from .link import CommandRejected, MotionUncertain, ProtocolError, TurnNotAccepted

MAX_REQUEST = 65536


def read_message(stream):
    line = stream.readline(MAX_REQUEST + 1)
    if not line.endswith(b'\n') or len(line) > MAX_REQUEST:
        raise ProtocolError('invalid local link message')
    return json.loads(line)


def write_message(stream, message):
    data = json.dumps(message).encode('utf-8') + b'\n'
    if len(data) > MAX_REQUEST:
        raise ValueError('local link message too large')
    stream.write(data)
    stream.flush()


class SocketLink:
    """Submit batches to the process holding the serial connection."""
    def __init__(self, path):
        self.path = path

    def send_batch(self, commands, *, safe=False, accept=None):
        if accept is not None:
            raise ValueError('socket acceptance is handled by the link owner')
        commands = tuple(commands)
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
            connection.connect(self.path)
            with connection.makefile('rwb') as stream:
                write_message(stream, {'commands': commands, 'safe': safe})
                try:
                    response = read_message(stream)
                except (OSError, ValueError, ProtocolError) as exc:
                    raise MotionUncertain('local link response lost; review required', (), None) from exc
        status = response.get('status')
        if status == 'completed':
            return tuple(tuple(command) for command in response['completed'])
        if status == 'rejected':
            raise CommandRejected(response['completed'], response['command'], response['message'])
        if status == 'not_accepted':
            raise TurnNotAccepted(response['message'], response['completed'], response['command'])
        if status == 'uncertain':
            raise MotionUncertain(response['message'], response['completed'], response['command'])
        raise ProtocolError(response.get('message', 'local link failed'))
