#!/usr/bin/env python3
"""Preview or run an attended experimental cube scan."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import secrets
import sys
import subprocess
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[1]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, default=ROOT / 'config/scan/d-bottom-d9-hidden.simulated.json')
    parser.add_argument('--output-dir', type=Path, help='new directory for evidence (default: unique scan-run directory)')
    parser.add_argument('--safe', action='store_true',
                        help='run an attended scan with per-turn inspection')
    parser.add_argument('--preview', action='store_true', help='show the plan without opening devices')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='print the scanned region colors for each capture to stderr')
    parser.add_argument('--colors', dest='profile', type=Path,
                        default=ROOT / 'config/vision/colors.json', help='color calibration JSON')
    parser.add_argument('--regions', type=Path, help='regions JSON (default: config/vision/regions.json)')
    parser.add_argument('--centers', type=Path,
                        default=ROOT / 'config/vision/centers.template.json',
                        help='registered face-to-color mapping (default: config/vision/centers.template.json)')
    parser.add_argument('--camera-port', help='override configured camera serial port')
    parser.add_argument('--motor-port', help='override configured Arduino serial port')
    parser.add_argument('--settle-seconds', type=float, default=0, help='experimental delay after each move; does not verify freshness')
    args = parser.parse_args(argv)
    run_requested = args.safe and not args.preview
    if args.output_dir is None:
        if run_requested:
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            args.output_dir = Path.cwd() / f'scan-run-{stamp}-{secrets.token_hex(4)}'
        else:
            args.output_dir = Path('scan-preview')
    if not math.isfinite(args.settle_seconds) or args.settle_seconds < 0:
        parser.error('--settle-seconds must be finite and nonnegative')
    try:
        plan = json.loads(args.plan.read_text())
        if plan['schema_version'] != 1 or plan['requires']['cube_convention'] != 'URFDLB-v1':
            raise ValueError('unsupported plan')
        if run_requested:
            return run_scan(args, plan)
        sys.path.insert(0, str(ROOT))
        from RPI.scan.executor import restoration_moves
        commands = []
        for number, step in enumerate(plan['steps']):
            if step['step'] != number:
                raise ValueError('scan steps must be ordered and contiguous')
            for move in step['moves_before_capture']:
                face, turns = move['face'], move['quarter_turns']
                if face not in ('U', 'R', 'F', 'D', 'L', 'B') or type(turns) is not int or turns not in (1, 2, 3):
                    raise ValueError('invalid move')
                commands.append({'kind': 'rotation', 'blocking': True, 'logical_face': face,
                    'logical_quarter_turns': turns, 'safe': args.safe,
                    'argv': [sys.executable, str(ROOT / 'tools/rotate-face.py'),
                             '--face', face, '--angle', str({1: 90, 2: 180, 3: -90}[turns])] + (['--safe'] if args.safe else []),
                    'qualification': 'UNVERIFIED; preview only'})
            commands.append({'kind': 'capture', 'blocking': True, 'argv': [sys.executable,
                str(ROOT / 'tools/capture_camera.py'), '--output', str(args.output_dir / f'step{number:02d}.jpg')]})
        restore = [{'kind': 'rotation', 'logical_face': move.face.value,
                    'logical_quarter_turns': move.quarter_turns, 'safe': args.safe,
                    'qualification': 'UNVERIFIED; preview only'} for move in restoration_moves(plan)]
        print(json.dumps({'status': 'PREVIEW_ONLY', 'plan_id': plan['plan_id'],
                          'commands': commands,
                          'restoration_commands': restore,
                          'restoration': 'requires attended physical-state evidence and review'}, indent=2))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        parser.exit(2, f'Scan failed: {exc}\n')


def print_verbose_event(event, *, stream=None):
    """Print one compact line per capture. Full evidence remains in the log."""
    if event.get('event') == 'color_classification':
        colors = ' '.join(f"{region}={item['color']}"
                          for region, item in event['observations'].items())
        print(f"Step {event['step']:02d}: {colors}", file=stream or sys.stderr, flush=True)


def resolve_ports(camera_override=None, motor_override=None):
    """Resolve configured device paths without opening either device."""
    sys.path.insert(0, str(ROOT))
    from RPI.communication.transmitter import motor_port
    from RPI.vision.bench_camera import camera_port
    return (camera_override if camera_override is not None else camera_port(),
            motor_override if motor_override is not None else motor_port())


def run_scan(args, plan, *, ask=None, after_scan=None, wrap_controller=None):
    # All checks before opening either device. The plan/profile gates must not be
    # satisfied by changing status fields without the corresponding evidence.
    sys.path.insert(0, str(ROOT))
    from PIL import Image
    from RPI.communication.transmitter import open_serial
    from RPI.scan.executor import execute_scan_and_restore
    from RPI.scan.physical import PhysicalBench
    from RPI.scan.reconstruct import reconstruct
    from RPI.vision.colors import classify
    from RPI.vision.profiles import load_profiles
    from RPI.vision.esp32_usb import BAUD_RATE
    import serial

    profile, regions, regions_path = load_profiles(args.profile, args.regions)
    centers = json.loads(args.centers.read_text())
    # Validate plan identity maps, moves, restoration and center registration offline.
    dummy = [{sample: {'color': 'UNKNOWN'} for sample in step['sample_to_initial_facelet']}
             for step in plan['steps']]
    reconstruct(plan, dummy, centers)
    classify(Image.new('RGB', tuple(profile['image_size'])), profile, regions)
    if set(regions) != set(plan['view_contract']['sample_to_current_facelet']):
        raise ValueError('profile regions do not match scan samples')
    color_names = set(next(iter(profile['facelet_references'].values())))
    if color_names != set(centers.values()):
        raise ValueError('profile colors must match registered center colors')
    bench_options = {'settle_seconds': args.settle_seconds, 'regions': regions, 'verbose': args.verbose}
    if ask is not None:
        bench_options['ask'] = ask
    bench = PhysicalBench(plan, profile, None, None, args.output_dir, lambda event: None,
                          **bench_options)
    bench.preflight(plan)
    if profile.get('status') == 'BENCH_VERIFIED':
        region_hash = hashlib.sha256(regions_path.read_bytes()).hexdigest()
        if profile.get('verified_regions_sha256') != region_hash:
            raise ValueError('region configuration does not match the commissioned color profile')
    bench.preflight_restoration(plan)
    if ask is None and not sys.stdin.isatty():
        raise ValueError('hardware scan requires an attended operator terminal')
    print('Attended experimental scan:', plan['plan_id'], flush=True)
    print('Evidence directory:', args.output_dir, flush=True)
    print('The scan plan and camera regions may be unverified.', flush=True)
    moves = [m for step in plan['steps'] for m in step['moves_before_capture']]
    print(f'{len(moves)} scan turns, {len(plan["restore_moves"])} restoration turns, {len(plan["steps"])} captures. '
          'Stop at any unexpected motion, binding, occlusion or uncertain result.', flush=True)
    print('Each turn and image requires independent operator inspection; camera freshness remains unverified. '
          'Restoration only follows a complete accepted scan.', flush=True)
    print('Confirm bench ownership, local stop/inhibit, the reviewed scan-and-restoration scenario, '
          'registered starting pose, clearance and independent operator observations. '
          'Stop if anything is uncertain. '
          'Type yes to begin: ', end='', flush=True)
    if (ask or input)('').strip().lower() != 'yes':
        raise ValueError('operator did not authorize the bounded scan')
    camera_device, motor_device = resolve_ports(args.camera_port, args.motor_port)
    args.output_dir.mkdir(parents=False, exist_ok=False)
    with (args.output_dir / 'events.jsonl').open('x') as log:
        def record(event):
            log.write(json.dumps({'recorded_at_utc': datetime.now(timezone.utc).isoformat(), **event}) + '\n')
            log.flush()
            os.fsync(log.fileno())
            if args.verbose:
                print_verbose_event(event)
        def sha(path):
            return hashlib.sha256(path.read_bytes()).hexdigest()
        identities = {str(path): sha(path) for path in (
            args.plan, args.profile, args.centers, ROOT / 'config/actuator.rubik-rpi.json',
            ROOT / 'RPI/scan/executor.py', ROOT / 'RPI/scan/physical.py',
            ROOT / 'RPI/scan/reconstruct.py', ROOT / 'RPI/vision/colors.py',
            ROOT / 'RPI/vision/profiles.py', ROOT / 'RPI/vision/esp32_usb.py', ROOT / 'RPI/communication/transmitter.py',
            ROOT / 'RPI/communication/link.py', Path(__file__).resolve())}
        identities[str(regions_path)] = sha(regions_path)
        if args.camera_port is None:
            identities[str(ROOT / 'config/camera.rubik-rpi.json')] = sha(ROOT / 'config/camera.rubik-rpi.json')
        if args.motor_port is None:
            identities[str(ROOT / 'config/motor.rubik-rpi.json')] = sha(ROOT / 'config/motor.rubik-rpi.json')
        def git(*arguments):
            try:
                return subprocess.run(['git', '-C', str(ROOT), *arguments], check=True,
                                      capture_output=True, text=True).stdout.strip()
            except (OSError, subprocess.CalledProcessError):
                return None
        record({'event': 'run_started', 'plan_id': plan['plan_id'], 'profile_id': profile['id'],
                'input_and_source_sha256': identities, 'git_commit': git('rev-parse', 'HEAD'),
                'working_tree': git('status', '--porcelain', '--untracked-files=all'),
                'camera_port': camera_device, 'motor_port': motor_device,
                'freshness': 'UNVERIFIED_ASSUMED', 'settle_seconds': args.settle_seconds,
                'safe': args.safe, 'operator_preflight': 'yes'})
        bench.record = record
        try:
            # Confirm the initial physical state before opening serial, which may reset the Uno.
            initial_check = bench.capture_initial_state()
            if initial_check.accepted is not True or not initial_check.checkpoint_id:
                raise RuntimeError('initial physical state is uncertain; operator review required')
            # open_serial holds the cooperative bench lock throughout both device sessions.
            with open_serial(motor_device) as controller:
                with serial.Serial(camera_device, BAUD_RATE, timeout=15, write_timeout=15, exclusive=True) as camera:
                    if wrap_controller is not None:
                        controller = wrap_controller(controller)
                    bench.controller, bench.camera = controller, camera
                    # The first check precedes opening serial (which may reset the Uno).
                    # Recheck under the held bench lock before any commanded movement.
                    initial_check = bench.capture_initial_state()
                    if initial_check.accepted is not True or not initial_check.checkpoint_id:
                        raise RuntimeError('locked initial physical state is uncertain; operator review required')
                    result = execute_scan_and_restore(plan, bench, record, centers, safe=args.safe,
                                                      initial_check=initial_check)
                    result['status_physical'] = 'HARDWARE_PENDING'
                    result['bench_state'] = 'operator accepted restoration; physical validation pending'
                    result_path = args.output_dir / 'result.json'
                    with result_path.open('x') as output:
                        json.dump(result, output, indent=2)
                        output.write('\n')
                        output.flush()
                        os.fsync(output.fileno())
                    record({'event': 'scan_completed', 'status': result['status'],
                            'freshness': result['freshness'], 'restoration': 'operator accepted; physically unvalidated'})
                    if after_scan is not None:
                        after_scan(result_path, controller, bench, record)
            print(json.dumps(result, indent=2))
            return 0 if result['status'] == 'COMPLETE_UNVERIFIED' else 1
        except BaseException as exc:
            record({'event': 'scan_stopped', 'error': str(exc), 'review': 'REQUIRED',
                    'restoration': 'incomplete or not attempted; inspect event log'})
            raise


if __name__ == '__main__':
    sys.exit(main())
