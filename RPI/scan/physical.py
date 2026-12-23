"""Attended experimental bench adapter; caller holds the shared bench lock."""
import hashlib
import io
import json
import os
import time
from pathlib import Path

from PIL import Image
from RPI.communication.transmitter import CommandTransmitter
from RPI.scan.executor import CaptureEvidence, MoveEvidence
from RPI.vision.colors import DISTANCE_METRIC, classify
from RPI.vision.esp32_usb import capture


class PhysicalBench:
    def __init__(self, plan, profile, controller, camera, output_dir, record, *, settle_seconds=0, commissioning=False, regions=None, verbose=False):
        self.plan, self.profile = plan, profile
        self.regions = regions
        self.verbose = verbose
        self.controller, self.camera = controller, camera
        self.output_dir, self.record = Path(output_dir), record
        self.settle_seconds = settle_seconds
        self.commissioning = commissioning
        actuator_path = Path(__file__).resolve().parents[2] / "config/actuator.rubik-rpi.json"
        self.actuator = json.loads(actuator_path.read_text())
        self.transmitter = CommandTransmitter(self.actuator)
        self.moves = 0

    def preflight(self, plan):
        if plan is not self.plan:
            raise ValueError('plan identity mismatch')
        if not self.commissioning and plan.get('qualification', {}).get('status') != 'BENCH_VERIFIED':
            raise ValueError('scan plan is not bench commissioned')
        if self.actuator.get('status') not in ('COMMISSIONED', 'BENCH_VERIFIED'):
            raise ValueError('actuator mapping and motion profile are not bench commissioned')
        if not self.commissioning and self.profile.get('status') != 'BENCH_VERIFIED':
            raise ValueError('camera regions and colors are not bench commissioned')
        if not self.commissioning and (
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
            print(f'Inspect the {move} turn independently, including the layer endpoint and clearance. '
                  'Type yes only if the expected physical result is established: ', end='', flush=True)
            try:
                answer = input().strip().lower()
            except EOFError:
                answer = ''
            self.record({'event': 'operator_turn_review', 'move': str(move), 'answer': answer,
                         'evidence_id': evidence_id})
            return answer == 'yes'
        # Physical acceptance is required even if extra safe-mode display is disabled.
        self.controller.send_batch([command], safe=True, accept=accept)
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
        print(f'Inspect {path} and its sample regions. Are all required patches visible and usable? '
              'Type yes only if verified: ', end='', flush=True)
        try:
            answer = input().strip().lower()
        except EOFError:
            answer = ''
        self.record({'event': 'operator_image_review', 'image': str(path), 'answer': answer})
        return CaptureEvidence(False, answer == 'yes', str(path), observations)
