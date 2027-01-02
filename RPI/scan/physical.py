"""Attended experimental bench adapter; caller holds the shared bench lock."""
import io
import json
import os
import sys
import time
from pathlib import Path

from PIL import Image
from RPI.communication.transmitter import CommandTransmitter
from RPI.scan.executor import CaptureEvidence, MoveEvidence, OperatorStateCheck
from RPI.vision.colors import DISTANCE_METRIC, classify
from RPI.vision.esp32_usb import capture


class PhysicalBench:
    def __init__(self, plan, profile, controller, camera, output_dir, *, settle_seconds=0, regions=None, verbose=False, ask=None, classification_only=False, panel_mode=False, on_move=None):
        self.plan, self.profile = plan, profile
        self.regions = regions
        self.verbose = verbose
        self.classification_only = classification_only
        self.panel_mode = panel_mode
        self.on_move = on_move
        self.ask = ask if ask is not None else lambda prompt: input(prompt)
        self.controller, self.camera = controller, camera
        self.output_dir = Path(output_dir)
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
        """Ask for an operator's local observation, not hardware validation."""
        print(f'Physical state checkpoint: {checkpoint}.', flush=True)
        if expected is not None:
            print('Expected logical facelets (URFDLB):', expected.to_facelets(), flush=True)
        if checkpoint == 'restored':
            print('Compare the cube and gripper pose with the known initial state.', flush=True)
        if self.panel_mode:
            print(f'Panel: {checkpoint} state assumed under operator control.', flush=True)
            return OperatorStateCheck(True, f'panel-assumed-{checkpoint}')
        prompt = ('Type y only if the required cube and gripper state is known, '
                  'independently checked, and consistent with the expected state: ')
        if expected is not None:
            prompt = (f'Checkpoint {checkpoint}. Expected URFDLB {expected.to_facelets()}. ' + prompt)
        try:
            answer = self.ask(prompt).strip().lower()
        except EOFError:
            answer = ''
        return OperatorStateCheck(answer in ('y', 'yes'), f'operator-{checkpoint}')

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
            prompt = (f'Check {move}?' if self.panel_mode else
                      f'Inspect the {move} turn independently, including the layer endpoint and clearance. '
                      'Type y only if the expected physical result is established: ')
            try:
                answer = self.ask(prompt).strip().lower()
            except EOFError:
                answer = ''
            return answer in ('y', 'yes')
        if self.on_move is not None:
            self.on_move(move)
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
        with Image.open(io.BytesIO(result.jpeg)) as image:
            observations = classify(image, self.profile, self.regions, verbose=self.verbose)
        if self.verbose:
            colors = ' '.join(f"{region}={item['color']}"
                              for region, item in observations.items())
            print(f"Step {step:02d}: {colors}", file=sys.stderr, flush=True)
        colors = ' '.join(f"{region}={item['color']}" for region, item in observations.items())
        prompt = (f'Classification: {colors}. Accept classification?' if self.classification_only else
                  f'Classification: {colors}. Inspect {path} and its sample regions. '
                  'Are all required patches visible and usable? '
                  'Type y only if verified: ')
        try:
            answer = self.ask(prompt).strip().lower()
        except EOFError:
            answer = ''
        accepted = answer in ('y', 'yes')
        return CaptureEvidence(False, accepted and not self.classification_only, str(path), observations,
                               classification_accepted=accepted and self.classification_only)
