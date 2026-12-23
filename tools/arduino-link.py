#!/usr/bin/env python3
"""Own the Arduino serial connection and accept local batch requests."""
import argparse
import os
from pathlib import Path
import socketserver
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from RPI.communication.link import CommandRejected, MotionUncertain, ProtocolError, TurnNotAccepted
from RPI.communication.socket_link import read_message, write_message
from RPI.communication.transmitter import open_serial


def confirm(command):
    print(f'Motor command {command}. Execute? [y/N] ', end='', flush=True)
    try:
        return input().strip().lower() == 'y'
    except EOFError:
        return False


def accept_turn(command):
    print(f'Pulse execution completed for {command}. Inspect the cube. Accept turn? [y/N] ', end='', flush=True)
    try:
        return input().strip().lower() == 'y'
    except EOFError:
        return False


class Handler(socketserver.StreamRequestHandler):
    def handle(self):
        try:
            request = read_message(self.rfile)
            safe = request.get('safe', False)
            if type(safe) is not bool:
                raise ValueError('safe must be a boolean')
            safe = safe or getattr(self.server, 'safe', False)
            if safe and not sys.stdin.isatty():
                raise ValueError('safe mode requires an operator terminal')
            completed = self.server.link.send_batch(request['commands'], safe=safe,
                                                    accept=accept_turn if safe else None)
            response = {'status': 'completed', 'completed': completed}
        except CommandRejected as exc:
            response = {'status': 'rejected', 'message': str(exc), 'completed': exc.completed, 'command': exc.command}
        except TurnNotAccepted as exc:
            print(f'Turn not accepted: {exc}. Link blocked pending review.', file=sys.stderr, flush=True)
            response = {'status': 'not_accepted', 'message': str(exc),
                        'completed': exc.completed, 'command': exc.command}
        except MotionUncertain as exc:
            print(f'Motion uncertain: {exc}. Further dispatch is blocked. Inspect the robot.', file=sys.stderr, flush=True)
            response = {'status': 'uncertain', 'message': str(exc),
                        'completed': exc.completed, 'command': exc.command}
        except (ValueError, KeyError, TypeError, ProtocolError) as exc:
            response = {'status': 'error', 'message': str(exc)}
        try:
            write_message(self.wfile, response)
        except (BrokenPipeError, ConnectionResetError):
            pass


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', help='override the configured motor controller port')
    parser.add_argument('--socket', required=True, help='new Unix socket path in a private directory')
    parser.add_argument('--secure', action='store_true', help='confirm each command in this terminal')
    parser.add_argument('--safe', action='store_true', help='require post-turn acceptance for every client')
    args = parser.parse_args()
    if (args.secure or args.safe) and not sys.stdin.isatty():
        parser.error('secure mode requires an operator terminal')
    # Bind before opening serial so an occupied socket never triggers a reset.
    old_mask = os.umask(0o077)
    try:
        server = socketserver.UnixStreamServer(args.socket, Handler, bind_and_activate=False)
        server.server_bind()
    finally:
        os.umask(old_mask)
    try:
        server.server_activate()
        with open_serial(args.port, confirm=confirm if args.secure else None) as link:
            server.link = link
            server.safe = args.safe
            print(f'Listening on {args.socket}', flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        os.unlink(args.socket)


if __name__ == '__main__':
    main()
