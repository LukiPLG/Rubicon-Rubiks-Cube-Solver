#!/usr/bin/env python3
"""Send face rotations to the robot."""
import argparse
from contextlib import nullcontext
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from RPI.communication.link import ProtocolError
from RPI.communication.transmitter import CommandTransmitter, open_serial
from RPI.communication.socket_link import SocketLink


def accept_turn(command):
    print(f'Pulse execution completed for {command}. Inspect the cube. Accept turn? [y/N] ', end='', flush=True)
    try:
        return input().strip().lower() == 'y'
    except EOFError:
        return False


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--face', choices=list('URFDLB'))
    parser.add_argument('--angle', type=int, choices=(-90, 90, 180))
    parser.add_argument('--opposite-face', choices=list('URFDLB'))
    parser.add_argument('--opposite-angle', type=int, choices=(-90, 90, 180))
    parser.add_argument('--move', nargs='+', action='append', metavar='FACE_OR_ANGLE',
                        help='repeat for ordered moves, such as --move U 90 or --move R 90 L -90')
    parser.add_argument('--port', help='override the configured motor controller port')
    parser.add_argument('--socket', help='use an existing local link owner')
    parser.add_argument('--safe', action='store_true', help='require physical acceptance after each turn')
    parser.add_argument('--preview', action='store_true')
    parser.add_argument('--interactive', action='store_true')
    args = parser.parse_args(argv)
    transmitter = CommandTransmitter()
    try:
        moves = []
        if args.face is not None:
            if args.move or args.angle is None:
                parser.error('--face requires --angle and cannot be combined with --move')
            moves.append((args.face, args.angle, args.opposite_face, args.opposite_angle)
                         if args.opposite_face is not None or args.opposite_angle is not None
                         else (args.face, args.angle))
        elif any(value is not None for value in (args.angle, args.opposite_face, args.opposite_angle)):
            parser.error('angle options require --face')
        for move in args.move or []:
            if len(move) not in (2, 4):
                parser.error('--move requires a face and angle, optionally followed by an opposite face and angle')
            moves.append(tuple(int(value) if index % 2 else value for index, value in enumerate(move)))
        if not moves:
            parser.error('provide --face and --angle, or --move')
        commands = tuple(transmitter.rotate(*move, preview=True) for move in moves)
        if args.preview:
            print(json.dumps({'motor_command': commands[0]} if len(commands) == 1
                             else {'motor_commands': commands}))
            return
        if args.safe and not args.socket and not sys.stdin.isatty():
            parser.error('--safe requires an operator terminal')
        connection = nullcontext(SocketLink(args.socket)) if args.socket else open_serial(args.port)
        with connection as controller:
            def send(commands):
                if not args.safe:
                    return controller.send_batch(commands)
                if args.socket:
                    return controller.send_batch(commands, safe=True)
                return controller.send_batch(commands, safe=True, accept=accept_turn)

            send(commands)
            print('Pulse execution completed.', flush=True)
            while args.interactive:
                line = input('face angle [opposite-face opposite-angle], or quit: ').strip()
                if line.lower() == 'quit':
                    break
                parts = line.split()
                if len(parts) not in (2, 4):
                    raise ValueError('enter a face and angle, optionally followed by an opposite face and angle')
                move = tuple(int(value) if index % 2 else value for index, value in enumerate(parts))
                send([transmitter.rotate(*move, preview=True)])
                print('Pulse execution completed.', flush=True)
    except (RuntimeError, ValueError, OSError) as exc:
        parser.exit(1, f'{exc}\n')


if __name__ == '__main__':
    main()
