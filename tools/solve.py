#!/usr/bin/env python3
"""Plan a cube solution or run a reviewed, attended solve in safe mode."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from RPI.domain import Cube, CubeValidator
from RPI.solver import RubiksSolver, SolverError
from RPI.scan.facelet_format import facelet_string

def load_scan(path):
    with Path(path).open(encoding='utf-8') as file:
        scan = json.load(file)
    if not isinstance(scan, dict) or 'facelets' not in scan:
        raise ValueError('scan must be a scan-result object with a facelets field')
    if scan.get('status') != 'COMPLETE_UNVERIFIED':
        raise ValueError('scan must have COMPLETE_UNVERIFIED status')
    if scan.get('problems') or scan.get('legality_issues'):
        raise ValueError('scan has unresolved problems or legality issues')
    source = scan.get('source', 'camera')  # Legacy camera results lack this field.
    if source not in ('manual', 'camera'):
        raise ValueError('scan source must be manual or camera')
    cube = Cube.from_facelets(facelet_string(scan['facelets']))
    CubeValidator().require_valid(cube)
    return cube, 'camera-initial-state' if source == 'camera' else source


def describe_move(move):
    face = {'U': 'up', 'R': 'right', 'F': 'front', 'D': 'down',
            'L': 'left', 'B': 'back'}[move.face.value]
    turn = {1: '90° clockwise', 2: '180°', 3: '90° counterclockwise'}[move.quarter_turns]
    return f'{move} ({face} face, {turn}, viewed from outside the face)'


def execute_attended(cube, moves, transmitter, controller, record, accept, safe_mode):
    """Sequence individual safe-mode turns. The caller owns the bench."""
    from RPI.domain import MoveSequence
    if not isinstance(cube, Cube) or not isinstance(moves, MoveSequence):
        raise TypeError('expected a Cube and MoveSequence')
    CubeValidator().require_valid(cube)
    if not cube.apply(moves).is_solved:
        raise ValueError('move sequence does not solve the supplied cube')
    if not callable(record) or not callable(accept):
        raise TypeError('durable record and physical acceptance callbacks are required')
    if safe_mode is not True:
        raise ValueError('attended solve requires safe mode and physical acceptance')
    commands = [transmitter.rotate(move.face.value,
                {1: 90, 2: 180, 3: -90}[move.quarter_turns], preview=True)
                for move in moves]
    predicted = cube
    for index, (move, command) in enumerate(zip(moves, commands), 1):
        next_predicted = predicted.turn(move)
        record({'event': 'move_requested', 'index': index, 'move': str(move),
                'command': command, 'predicted_before': predicted.to_facelets(),
                'predicted_after': next_predicted.to_facelets()})
        print(f'Intended move {index}/{len(moves)}: {describe_move(move)}', flush=True)

        def accept_turn(completed_command):
            record({'event': 'pulse_completed', 'index': index, 'move': str(move),
                    'command': completed_command, 'physical_agreement': 'UNVERIFIED'})
            accepted = accept(move, next_predicted) is True
            record({'event': 'operator_turn_review', 'index': index,
                    'move': str(move), 'accepted': accepted})
            return accepted

        controller.send_batch([command], safe=safe_mode, accept=accept_turn)
        predicted = next_predicted
    return predicted


def ask_yes(prompt):
    try:
        return input(prompt).strip().lower() == 'yes'
    except EOFError:
        return False


def run(args, cube, solution):
    from RPI.communication.transmitter import CommandTransmitter, motor_port, open_serial
    from RPI.communication.link import MotionUncertain
    if not sys.stdin.isatty():
        raise ValueError('hardware execution requires an attended operator terminal')
    if args.output_dir is None:
        raise ValueError('--output-dir is required for hardware execution')
    actuator_path = ROOT / 'config/actuator.rubik-rpi.json'
    actuator_bytes = actuator_path.read_bytes()
    actuator = json.loads(actuator_bytes)
    if actuator.get('status') not in ('COMMISSIONED', 'BENCH_VERIFIED'):
        raise ValueError('actuator profile is not commissioned')
    transmitter = CommandTransmitter(actuator)
    for move in solution:
        transmitter.rotate(move.face.value, {1: 90, 2: 180, 3: -90}[move.quarter_turns], preview=True)
    if args.output_dir.exists():
        raise ValueError('output directory already exists; choose a new directory')
    port = args.motor_port if args.motor_port is not None else motor_port()
    print('Run directory:', args.output_dir, flush=True)
    if not ask_yes('Type yes to confirm the reviewed preconditions and begin: '):
        raise ValueError('operator did not confirm preflight; no device was opened')
    if getattr(args, 'scan_source', None) == 'camera-initial-state':
        print('The camera result describes the pre-scan cube; restoration and subsequent handling '
              'are not established by this file.', flush=True)
        if not ask_yes('Independently verify that the present cube and gripper state matches the '
                       'displayed scan and required pose. Type yes to confirm: '):
            raise ValueError('current physical state not established; no device was opened')
    if hashlib.sha256(args.scan.read_bytes()).hexdigest() != args.scan_sha256:
        raise ValueError('scan file changed after planning; no device was opened')
    if actuator_path.read_bytes() != actuator_bytes:
        raise ValueError('actuator profile changed after planning; no device was opened')
    args.output_dir.mkdir(parents=False, exist_ok=False)
    with (args.output_dir / 'events.jsonl').open('x') as log:
        def record(event):
            log.write(json.dumps({'recorded_at_utc': datetime.now(timezone.utc).isoformat(), **event}) + '\n')
            log.flush()
            os.fsync(log.fileno())
        def sha(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()
        def git(*args):
            try:
                return subprocess.run(['git', '-C', str(ROOT), *args], check=True,
                                      capture_output=True, text=True).stdout.strip()
            except (OSError, subprocess.CalledProcessError):
                return None
        paths = [args.scan, actuator_path, Path(__file__).resolve(),
                 ROOT / 'RPI/communication/transmitter.py', ROOT / 'RPI/communication/link.py']
        if args.motor_port is None:
            paths.append(ROOT / 'config/motor.rubik-rpi.json')
        record({'event': 'run_started', 'input_facelets': cube.to_facelets(),
                'solution': str(solution), 'move_budget': len(solution), 'motor_port': port,
                'input_and_source_sha256': {str(p): sha(p) for p in paths},
                'git_commit': git('rev-parse', 'HEAD'),
                'working_tree': git('status', '--porcelain', '--untracked-files=all'),
                'preflight': 'operator confirmed', 'scan_source': getattr(args, 'scan_source', None),
                'camera_state_confirmation': 'operator confirmed' if getattr(args, 'scan_source', None) == 'camera-initial-state' else None,
                'physical_status': 'HARDWARE_PENDING'})
        def accept(move, predicted):
            print(f'Pulse complete; inspect intended move: {describe_move(move)}', flush=True)
            print('Predicted facelets after turn:', predicted.to_facelets(), flush=True)
            return ask_yes('Inspect the layer endpoint and clearance. Type yes only if the expected physical result is established: ')
        try:
            with open_serial(port) as controller:
                if getattr(args, 'scan_source', None) == 'camera-initial-state':
                    confirmed = ask_yes('With bench ownership held, recheck that the present cube and '
                                        'gripper state matches the camera scan and required pose. '
                                        'Type yes to confirm: ')
                    record({'event': 'locked_camera_state_check', 'accepted': confirmed,
                            'source': 'OPERATOR_OBSERVATION'})
                    if not confirmed:
                        raise ValueError('locked camera state not established; review required')
                    if hashlib.sha256(args.scan.read_bytes()).hexdigest() != args.scan_sha256:
                        raise ValueError('scan file changed after planning; no motion sent')
                execute_attended(cube, solution, transmitter, controller, record, accept, args.safe)
            record({'event': 'sequence_completed', 'physical_status': 'HARDWARE_PENDING',
                    'gripper_release': 'not attempted'})
            print('Sequence completed with operator acceptance. Physical validation remains pending; gripper release not attempted.')
        except BaseException as exc:
            details = {'event': 'run_stopped', 'error': str(exc), 'review': 'REQUIRED',
                       'gripper_release': 'not attempted'}
            if isinstance(exc, MotionUncertain):
                details.update(completed=exc.completed, command=exc.command)
            record(details)
            raise


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scan', type=Path, help='manual scan JSON or normal scan result.json')
    parser.add_argument('--safe', action='store_true', help='run an attended solve with per-turn inspection')
    parser.add_argument('--preview', action='store_true', help='plan without opening devices')
    parser.add_argument('--output-dir', type=Path, help='new directory for the run log')
    parser.add_argument('--motor-port', help='override configured motor controller port')
    args = parser.parse_args(argv)
    run_requested = not args.preview
    if run_requested and args.output_dir is None:
        stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        args.output_dir = Path.cwd() / f'solve-run-{stamp}-{secrets.token_hex(4)}'
    try:
        args.scan_sha256 = hashlib.sha256(args.scan.read_bytes()).hexdigest()
        cube, source = load_scan(args.scan)
        args.scan_source = source
        if hashlib.sha256(args.scan.read_bytes()).hexdigest() != args.scan_sha256:
            raise ValueError('scan file changed while loading')
        if run_requested and source == 'synthetic':
            raise ValueError('synthetic scans are for offline preview only')
        solution = RubiksSolver().plan(cube)
        print('Input facelets:', cube.to_facelets())
        print('Solution:', str(solution) or '(already solved)')
        print(f'Moves: {len(solution)}')
        if source == 'camera-initial-state':
            print('Camera result describes the pre-scan state; the cube may not be restored.')
        if run_requested and solution:
            if not args.safe:
                raise ValueError('hardware solve requires --safe')
            run(args, cube, solution)
        elif run_requested:
            print('No moves required; no device opened. Physical state is unverified.')
        else:
            print('OFFLINE ONLY: legality and replay do not verify the physical cube or authorize robot motion.')
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        parser.exit(2, f'Scan or solution error: {exc}\n')
    return 0


if __name__ == '__main__':
    sys.exit(main())
