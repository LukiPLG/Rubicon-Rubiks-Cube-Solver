"""Attended experimental bench adapter; caller holds the shared bench lock."""
import hashlib
import io
import json
import os
import time
from pathlib import Path

from PIL import Image
from RPI.communication.transmitter import CommandTransmitter
from RPI.scan.executor import CaptureEvidence, MoveEvidence, OperatorStateCheck
from RPI.vision.colors import DISTANCE_METRIC, classify
from RPI.vision.esp32_usb import capture


class PhysicalBench:
    def __init__(self, plan, profile, controller, camera, output_dir, record, *, settle_seconds=0, regions=None, verbose=False, ask=None):
        self.plan, self.profile = plan, profile
        self.regions = regions
        self.verbose = verbose
        self.ask = ask if ask is not None else lambda prompt: input(prompt)
        self.controller, self.camera = controller, camera
        self.output_dir, self.record = Path(output_dir), record
        self.settle_seconds = settle_seconds
        actuator_path = Path(__file__).resolve().parents[2] / "config/actuator.rubik-rpi.json"
        self.actuator = json.loads(actuator_path.read_text())
        self.transmitter = CommandTransmitter(self.actuator)
        self.moves = 0

    def preflight_restoration(self, plan):
        if plan is not self.plan:
            raise ValueError('plan identity mismatch')
        for entry in plan['restore_moves']:
            from RPI.domain import LogicalMove
            move = LogicalMove(entry['face'], entry['quarter_turns'])
            self.transmitter.rotate(move.face.value, {1: 90, 2: 180, 3: -90}[move.quarter_turns], preview=True)

    def _operator_state_check(self, checkpoint, expected=None):
        """Record an operator's local observation, not a hardware validation."""
        print(f'Physical state checkpoint: {checkpoint}.', flush=True)
        if expected is not None:
            print('Expected logical facelets (URFDLB):', expected.to_facelets(), flush=True)
        if checkpoint == 'restored':
            print('Compare the cube and gripper pose with the known initial state.', flush=True)
        prompt = ('Type yes only if the required cube and gripper state is known, '
                  'independently checked, and consistent with the expected state: ')
        try:
            answer = self.ask(prompt).strip().lower()
        except EOFError:
            answer = ''
        self.record({'event': 'operator_state_review', 'checkpoint': checkpoint,
                     'answer': answer, 'verification': 'OPERATOR_OBSERVATION',
                     'expected_facelets': expected.to_facelets() if expected is not None else None})
        return OperatorStateCheck(answer == 'yes', f'operator-{checkpoint}')

    def capture_initial_state(self):
        return self._operator_state_check('initial')

    def verify_scan_end(self, expected):
        return self._operator_state_check('scan-end', expected)

    def verify_restoration(self, expected):
        return self._operator_state_check('restored', expected)

    def preflight(self, plan):
        if plan is not self.plan:
            raise ValueError('plan identity mismatch')
        if self.actuator.get('status') not in ('COMMISSIONED', 'BENCH_VERIFIED'):
            raise ValueError('actuator mapping and motion profile are not bench commissioned')
        if self.profile.get('status') == 'BENCH_VERIFIED' and (
                self.profile.get('distance_metric') != DISTANCE_METRIC
                or self.profile.get('verified_distance_metric') != DISTANCE_METRIC):
            raise ValueError('color distance metric is not bench commissioned')
        for face in 'URFDLB':
            self.transmitter.rotate(face, 90, preview=True)

    def rotate(self, move, *, safe):
        self.moves += 1
        command = self.transmitter.rotate(move.face.value, {1: 90, 2: 180, 3: -90}[move.quarter_turns],
                                          preview=True)
        evidence_id = f'operator-turn-{self.moves:03d}'
        def accept(_command):
            prompt = (f'Inspect the {move} turn independently, including the layer endpoint and clearance. '
                      'Type y only if the expected physical result is established: ')
            try:
                answer = self.ask(prompt).strip().lower()
            except EOFError:
                answer = ''
            self.record({'event': 'operator_turn_review', 'move': str(move), 'answer': answer,
                         'evidence_id': evidence_id})
            return answer == 'y'
        self.controller.send_batch([command], safe=safe, accept=accept if safe else None)
        # Keep the physical checkpoint in both modes. Safe mode holds the link
        # until acceptance; without it, this callback still gates the next action.
        if not safe and not accept(command):
            raise RuntimeError('physical turn was not accepted; operator review required')
        if self.settle_seconds:
            time.sleep(self.settle_seconds)
        return MoveEvidence(True, True, evidence_id)

    def capture(self, step):
        result = capture(self.camera)
        path = self.output_dir / f'step{step:02d}.jpg'
        with path.open('xb') as file:
            file.write(result.jpeg)
            file.flush()
            os.fsync(file.fileno())
        self.record({'event': 'camera_raw', 'image': str(path), 'protocol': result.protocol,
                     'freshness': result.freshness, 'sha256': hashlib.sha256(result.jpeg).hexdigest()})
        with Image.open(io.BytesIO(result.jpeg)) as image:
            observations = classify(image, self.profile, self.regions, verbose=self.verbose)
        self.record({'event': 'color_classification', 'step': step, 'image': str(path),
                     'observations': observations})
        prompt = (f'Inspect {path} and its sample regions. Are all required patches visible and usable? '
                  'Type yes only if verified: ')
        try:
            answer = self.ask(prompt).strip().lower()
        except EOFError:
            answer = ''
        self.record({'event': 'operator_image_review', 'image': str(path), 'answer': answer})
        return CaptureEvidence(False, answer == 'yes', str(path), observations)
