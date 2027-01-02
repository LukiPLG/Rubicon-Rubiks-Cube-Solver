#!/usr/bin/env python3
"""Attended GPIO panel for scanning, solving and single-face diagnostics.

This panel is not a stop or a hardware interlock. See docs/validation/CONTROL_PANEL.md.
"""
import argparse
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import textwrap
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from RPI.communication.transmitter import CommandTransmitter, motor_port, open_serial
from RPI.solver import RubiksSolver
from tools.scan_cube import run_scan
from tools.solve import execute_attended, load_scan, describe_move

FACES = 'URFDLB'
ANGLES = (90, -90, 180)
STATE_DIR = Path.home() / '.local/state/rubicon/panel'


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Inputs:
    """Poll and debounce input edges; buttons held on startup cannot dispatch."""
    def __init__(self, gpio, now=time.monotonic):
        self.gpio, self.now = gpio, now
        self.pins = (18, 22, 11, 15, 9, 14, 10, 7)
        self.stable = {p: gpio.input(p) for p in self.pins}
        self.candidate = dict(self.stable)
        self.changed = {p: now() for p in self.pins}
        self.armed = {18: False, 22: False}
        self.clk = gpio.input(17)
        self.last_rot = 0.0

    def poll(self):
        now = self.now()
        pressed = set()
        for p in self.pins:
            value = self.gpio.input(p)
            if value != self.candidate[p]:
                self.candidate[p], self.changed[p] = value, now
            if value != self.stable[p] and now - self.changed[p] >= 0.04:
                self.stable[p] = value
                if p in self.armed:
                    if value == self.gpio.HIGH:
                        self.armed[p] = True
                    elif self.armed[p]:
                        pressed.add(p)
                        self.armed[p] = False
            if p in self.armed and value == self.gpio.HIGH and self.stable[p] == value:
                self.armed[p] = True
        clk = self.gpio.input(17)
        rotation = 0
        if self.clk == self.gpio.HIGH and clk == self.gpio.LOW and now - self.last_rot > 0.005:
            rotation = 1 if self.gpio.input(21) == self.gpio.HIGH else -1
            self.last_rot = now
        self.clk = clk
        return pressed, rotation

    def switch(self, left, right):
        a, b = self.stable[left], self.stable[right]
        if a == self.gpio.LOW and b == self.gpio.HIGH:
            return 'L1'
        if a == self.gpio.HIGH and b == self.gpio.LOW:
            return 'L2'
        return None


class Panel:
    def __init__(self, gpio, lcd):
        self.gpio, self.lcd = gpio, lcd
        gpio.setmode(gpio.BCM)
        gpio.setup(18, gpio.IN, pull_up_down=gpio.PUD_UP)
        for common, l1, l2 in ((25, 11, 15), (24, 9, 14), (23, 10, 7)):
            gpio.setup(common, gpio.OUT, initial=gpio.LOW)
            gpio.setup(l1, gpio.IN, pull_up_down=gpio.PUD_UP)
            gpio.setup(l2, gpio.IN, pull_up_down=gpio.PUD_UP)
        for pin in (17, 21, 22):
            gpio.setup(pin, gpio.IN, pull_up_down=gpio.PUD_UP)
        self.inputs = Inputs(gpio)
        self.last_display = None
        self.expected_mode = None
        self.expected_safe_switch = None
        self.safe_enabled = True
        self.last_safe_switch = self.safety_switch()

    def display(self, line1, line2):
        lines = (str(line1)[:16].ljust(16), str(line2)[:16].ljust(16))
        if lines != self.last_display:
            for i, line in enumerate(lines):
                self.lcd.cursor_pos = (i, 0)
                self.lcd.write_string(line)
            self.last_display = lines

    def mode(self):
        value = self.inputs.switch(11, 15)
        raw = (self.gpio.input(11), self.gpio.input(15))
        expected = (self.gpio.LOW, self.gpio.HIGH) if value == 'L1' else (self.gpio.HIGH, self.gpio.LOW)
        return value if value is not None and raw == expected else None

    def safety_switch(self):
        value = self.inputs.switch(9, 14)
        raw = (self.gpio.input(9), self.gpio.input(14))
        expected = (self.gpio.LOW, self.gpio.HIGH) if value == 'L1' else (self.gpio.HIGH, self.gpio.LOW)
        return value if value is not None and raw == expected else None

    def update_safe_selection(self):
        switch = self.safety_switch()
        if switch is not None:
            if self.last_safe_switch is not None and switch != self.last_safe_switch:
                self.safe_enabled = switch == 'L1'
            self.last_safe_switch = switch
        return switch

    def safe(self):
        return self.safe_enabled

    def controls_unchanged(self):
        return (self.expected_mode in ('L1', 'L2') and
                self.mode() == self.expected_mode and
                self.safety_switch() == self.expected_safe_switch and
                self.expected_safe_switch is not None)

    def ask(self, prompt):
        print(prompt, flush=True)
        prompt = prompt.replace('Type y only if', 'Accept only if').replace('Type yes only if', 'Accept only if')
        if 'patches visible' in prompt.lower():
            prompt = 'Image not shown on LCD. ' + prompt
        pages = textwrap.wrap(prompt, width=16, break_long_words=True) or ['CHECK STATE']
        page = 0
        self.display(pages[page], 'S1 NEXT' if len(pages) > 1 else 'S1 ACCEPT')
        # Discard earlier button presses, including the press that initiated the run.
        self.inputs.armed[18] = self.inputs.armed[22] = False
        while True:
            pressed, _ = self.inputs.poll()
            if not self.controls_unchanged():
                print('Mode or safe switch changed; checkpoint rejected.', flush=True)
                return 'no'
            if 18 in pressed:
                if page == len(pages) - 1:
                    return 'yes'
                page += 1
                self.display(pages[page], 'S1 ACCEPT' if page == len(pages) - 1 else 'S1 NEXT')
            time.sleep(0.01)

    def acknowledge_uncertain(self, trace_path):
        print(f'Move completion unknown; trace preserved at {trace_path}.', file=sys.stderr, flush=True)
        self.display('MOTION UNKNOWN', 'S1 CLOSE PORT')
        self.inputs.armed[18] = False
        while True:
            pressed, _ = self.inputs.poll()
            if 18 in pressed:
                return
            time.sleep(0.01)

    def close(self):
        try:
            self.lcd.clear()
        finally:
            self.gpio.cleanup()


def scan_then_solve(args, panel, output_dir):
    plan_path = Path(args.plan)
    plan = json.loads(plan_path.read_text())
    scan_args = SimpleNamespace(plan=plan_path, output_dir=output_dir, safe=panel.safe(),
        preview=False, verbose=True, profile=Path(args.colors), regions=Path(args.regions),
        centers=Path(args.centers), camera_port=args.camera_port, motor_port=args.motor_port,
        settle_seconds=args.settle_seconds)

    def solve_handoff(path, controller, bench):
        scan_hash = file_hash(path)
        cube, source = load_scan(path)
        if source != 'camera-initial-state':
            raise ValueError('scan handoff requires a camera result')
        solution = RubiksSolver().plan(cube)
        print('Scan facelets:', cube.to_facelets(), '\nSolution:', str(solution) or '(already solved)', flush=True)
        check = bench.verify_restoration(cube)
        if check.accepted is not True or not check.checkpoint_id:
            raise RuntimeError('restored state not established; review required')
        if file_hash(path) != scan_hash:
            raise ValueError('scan result changed during handoff')
        if panel.ask(f'Check solution {str(solution) or "already solved"}, cube and clearance. Accept solve?') != 'yes':
            raise RuntimeError('solve declined; preserve state for review')
        def accept(move, predicted):
            print('Predicted facelets:', predicted.to_facelets(), flush=True)
            return panel.ask(f'Inspect turn {describe_move(move)} and its layer endpoint.') == 'yes'
        execute_attended(cube, solution, bench.transmitter, controller, accept, scan_args.safe)

    return run_scan(scan_args, plan, ask=panel.ask, after_scan=solve_handoff,
                    wrap_controller=lambda controller: GuardedController(controller, panel),
                    serial_factory=lambda port: open_serial(port, on_uncertain=panel.acknowledge_uncertain))


class GuardedController:
    def __init__(self, controller, panel):
        self.controller, self.panel = controller, panel

    def send_batch(self, commands, *, safe, accept):
        if not self.panel.controls_unchanged():
            raise RuntimeError('panel mode or safe switch changed; dispatch blocked')
        if safe is not self.panel.safe():
            raise ValueError('requested safe mode differs from panel selection')
        if len(commands) != 1:
            raise ValueError('panel dispatch requires one turn per checkpoint')
        if safe and not callable(accept):
            raise ValueError('safe mode requires an acceptance callback')
        return self.controller.send_batch(commands, safe=safe, accept=accept)


def motor_test(args, panel, face, angle):
    profile = ROOT / 'config/actuator.rubik-rpi.json'
    data = profile.read_bytes()
    actuator = json.loads(data)
    if actuator.get('status') not in ('COMMISSIONED', 'BENCH_VERIFIED'):
        raise ValueError('actuator profile is not commissioned')
    transmitter = CommandTransmitter(actuator)
    command = transmitter.rotate(face, angle, preview=True)
    port = args.motor_port if args.motor_port is not None else motor_port()
    print(f'Single move: face {face}, angle {angle:+d}, motor command {command}. '
          'Confirm bench ownership, local stop, pose and clearance.', flush=True)
    if panel.ask(f'Confirm {face} {angle:+d} turn, pose, clearance and local stop.') != 'yes':
        raise RuntimeError('preflight declined')
    if profile.read_bytes() != data:
        raise ValueError('actuator profile changed after planning')
    with open_serial(port, on_uncertain=panel.acknowledge_uncertain) as controller:
        def accept(_completed):
            answer = panel.ask(f'Inspect face {face} turn {angle:+d} and its layer endpoint.')
            return answer == 'yes'
        safe = panel.safe()
        GuardedController(controller, panel).send_batch([command], safe=safe,
                                                         accept=accept if safe else None)
        return safe


def run_panel(args, panel):
    STATE_DIR.mkdir(parents=True, mode=0o700, exist_ok=True)
    marker = STATE_DIR / 'review-required.json'
    with (STATE_DIR / 'panel.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        face_index = angle_index = 0
        select_angle = False
        print('Controls: S2 L1 = scan + solve, L2 = face test; S1 = start.', flush=True)
        print('Safe mode starts ON. Move S3 to L1 then L2 to turn it OFF; L1 turns it ON.', flush=True)
        print('Encoder: turn to select; press to change field. S1 accepts checkpoints.', flush=True)
        reported_lock = False
        while True:
            pressed, rotation = panel.inputs.poll()
            safe_switch = panel.update_safe_selection()
            mode, safe = panel.mode(), panel.safe()
            if marker.exists():
                if not reported_lock:
                    print(f'Panel locked: inspect {marker} and follow the review workflow.', flush=True)
                    reported_lock = True
            else:
                reported_lock = False
            if mode is None:
                panel.display('SET S2: L1/L2', 'Scan / Face test')
            elif safe_switch is None:
                panel.display('SET S3: L1/L2', 'Check S3 wiring')
            elif mode == 'L2':
                if 22 in pressed:
                    select_angle = not select_angle
                if select_angle:
                    angle_index = (angle_index + rotation) % len(ANGLES)
                else:
                    face_index = (face_index + rotation) % len(FACES)
                panel.display(f'TEST {FACES[face_index]} {ANGLES[angle_index]:+d}',
                              'MOTION BLOCKED' if reported_lock else
                              ('ANGLE ' if select_angle else 'FACE ') + ('SAFE' if safe else 'SAFE OFF'))
            elif mode == 'L1':
                panel.display('SCAN + SOLVE', 'MOTION BLOCKED' if reported_lock else
                              'S1 start ' + ('SAFE' if safe else 'OFF'))
            if 18 in pressed and mode in ('L1', 'L2') and safe_switch is not None:
                if marker.exists():
                    print(f'Panel locked: inspect {marker} and follow the review workflow.', flush=True)
                    time.sleep(0.01)
                    continue
                panel.expected_mode = mode
                panel.expected_safe_switch = safe_switch
                output_dir = None
                if mode == 'L1':
                    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
                    output_dir = Path(args.output_root) / f'panel-{stamp}-{secrets.token_hex(4)}'
                # Persist before starting: interruption cannot silently clear uncertainty.
                with marker.open('x') as pending:
                    json.dump({'started_at_utc': timestamp(), 'mode': mode, 'safe': safe,
                               'face': FACES[face_index] if mode == 'L2' else None,
                               'angle': ANGLES[angle_index] if mode == 'L2' else None,
                               'output_dir': str(output_dir) if output_dir else None,
                               'status': 'IN_PROGRESS'}, pending)
                    pending.flush()
                    os.fsync(pending.fileno())
                try:
                    if mode == 'L1':
                        result = scan_then_solve(args, panel, output_dir)
                        if result != 0:
                            raise RuntimeError(f'scan failed with status {result}')
                    else:
                        inspected = motor_test(args, panel, FACES[face_index], ANGLES[angle_index])
                        if not inspected:
                            panel.display('PULSE COMPLETE', 'MOTION BLOCKED')
                            print('Pulse completed without a physical acceptance; preserve the marker '
                                  f'{marker} and resolve the physical state before further motion.',
                                  file=sys.stderr, flush=True)
                            time.sleep(1)
                            continue
                except Exception as exc:
                    print(f'Stopped: {exc}. Preserve evidence and review before further motion. '
                          f'Panel marker: {marker}', file=sys.stderr, flush=True)
                    continue
                marker.unlink()
                panel.display('OPERATION ENDED', '')
                summary = 'Completed with operator acceptance; physical validation pending.'
                if output_dir is not None:
                    summary += f' Scan artifacts: {output_dir}'
                print(summary, flush=True)
                time.sleep(1)
            time.sleep(0.01)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', default=ROOT / 'config/scan/d-bottom-d9-hidden.simulated.json')
    parser.add_argument('--colors', default=ROOT / 'config/vision/colors.json')
    parser.add_argument('--regions', default=ROOT / 'config/vision/regions.json')
    parser.add_argument('--centers', default=ROOT / 'config/vision/centers.template.json')
    parser.add_argument('--camera-port')
    parser.add_argument('--motor-port')
    parser.add_argument('--output-root', default=Path.cwd())
    parser.add_argument('--settle-seconds', type=float, default=0)
    args = parser.parse_args(argv)
    import math
    if not math.isfinite(args.settle_seconds) or args.settle_seconds < 0:
        parser.error('--settle-seconds must be finite and nonnegative')
    if not Path(args.output_root).is_dir():
        parser.error('--output-root must be an existing directory')
    try:
        import RPi.GPIO as GPIO
        from RPLCD.i2c import CharLCD
        lcd = CharLCD(i2c_expander='PCF8574', address=0x27, port=1, cols=16, rows=2,
                      dotsize=8, charmap='A02', auto_linebreaks=False, backlight_enabled=True)
        panel = Panel(GPIO, lcd)
        try:
            return run_panel(args, panel)
        finally:
            panel.close()
    except (OSError, ValueError, RuntimeError, ImportError) as exc:
        print(f'Panel error: {exc}', file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print('\nPanel stopped. Any review marker remains in place.', file=sys.stderr)
        return 130


if __name__ == '__main__':
    sys.exit(main())
