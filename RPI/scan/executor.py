"""Execution sequencing against injected, qualified bench interfaces.

This module never opens a device. A caller must own the bench for the complete
invocation and provide durable evidence storage and independent observations.
"""
from dataclasses import dataclass
import sys

from RPI.domain import Cube
from RPI.domain.moves import LogicalMove
from RPI.domain.permutations import permute
from RPI.scan.reconstruct import reconstruct
from RPI.scan.facelet_format import facelet_string


class ReviewRequired(RuntimeError):
    """Stop dispatch; preserve evidence and obtain a new operator review."""


@dataclass(frozen=True)
class MoveEvidence:
    completed: bool
    physical_agreement: bool
    evidence_id: str


@dataclass(frozen=True)
class CaptureEvidence:
    fresh_after_barrier: bool
    visibility_verified: bool
    evidence_id: str
    observations: dict


@dataclass(frozen=True)
class OperatorStateCheck:
    accepted: bool
    checkpoint_id: str


def restoration_moves(plan):
    """Validate the complete scan/restoration permutation before any motion."""
    state = tuple(range(54))
    for step in plan['steps']:
        for entry in step['moves_before_capture']:
            state = permute(state, LogicalMove(entry['face'], entry['quarter_turns']))
    moves = tuple(LogicalMove(entry['face'], entry['quarter_turns'])
                  for entry in plan['restore_moves'])
    for move in moves:
        state = permute(state, move)
    if state != tuple(range(54)):
        raise ValueError('restoration moves do not restore the scan permutation')
    return moves


def execute_scan_and_restore(plan, bench, record, centers, *, safe=False, initial_check=None):
    """Scan then restore only while the operator reports the state is known.

    Operator checks are not camera evidence or a physical validation claim.
    Never restore after an error or disagreement.
    """
    moves = restoration_moves(plan)
    bench.preflight_restoration(plan)
    if initial_check is None:
        initial_check = bench.capture_initial_state()
    _require_state_check(initial_check, record, 'initial_state_check')
    observations = execute_scan(plan, bench, record, safe=safe, assume_fresh=True)
    result = reconstruct(plan, observations, centers)
    record({'event': 'reconstruction', 'status': result['status'],
            'problems': result['problems'], 'legality_issues': result.get('legality_issues')})
    if result['status'] != 'COMPLETE_UNVERIFIED':
        raise ReviewRequired('scan reconstruction is incomplete or invalid; restoration blocked')
    initial = Cube.from_facelets(facelet_string(result['facelets']))
    predicted = initial
    for step in plan['steps']:
        for entry in step['moves_before_capture']:
            predicted = predicted.turn(LogicalMove(entry['face'], entry['quarter_turns']))
    scan_end = bench.verify_scan_end(predicted)
    _require_state_check(scan_end, record, 'scan_end_check')
    for index, move in enumerate(moves, 1):
        record({'event': 'restore_move_requested', 'index': index, 'move': str(move), 'safe': safe})
        if safe:
            angle = {1: 90, 2: 180, 3: -90}[move.quarter_turns]
            print(f'Intended restoration move {index}/{len(moves)}: {move} ({angle:+d}°)',
                  file=sys.stderr, flush=True)
        evidence = bench.rotate(move, safe=safe)
        if not isinstance(evidence, MoveEvidence):
            raise ReviewRequired('missing correlated restoration move evidence')
        record({'event': 'restore_move_observed', 'index': index, 'move': str(move),
                'completed': evidence.completed, 'physical_agreement': evidence.physical_agreement,
                'evidence_id': evidence.evidence_id})
        if evidence.completed is not True or evidence.physical_agreement is not True or not evidence.evidence_id:
            raise ReviewRequired('restoration completion or physical agreement is unverified')
    verification = bench.verify_restoration(initial)
    _require_state_check(verification, record, 'restoration_check')
    return result


def _require_state_check(check, record, event):
    if not isinstance(check, OperatorStateCheck):
        raise ReviewRequired('missing operator physical state check')
    record({'event': event, 'accepted': check.accepted,
            'checkpoint_id': check.checkpoint_id, 'source': 'OPERATOR_OBSERVATION'})
    if check.accepted is not True or not check.checkpoint_id:
        raise ReviewRequired('physical state is uncertain; operator review required')


def execute_scan(plan, bench, record, *, safe=False, assume_fresh=False):
    """Sequence one attended scan, stopping at first doubt.

    ``bench.preflight(plan)`` checks the adapter configuration;
    ``bench.capture(step)`` returns CaptureEvidence; ``bench.rotate(move, safe=safe)`` is blocking and returns MoveEvidence.
    Safe mode prints the intended move; independently established physical
    agreement is always required. Evidence
    IDs refer to raw artifacts retained by the adapter. ``record(event)`` must
    durably preserve each event before returning. Exceptions stop execution; no
    retry or restoration is attempted. This function does not qualify adapters.
    """
    steps = plan['steps']
    if not steps or [step['step'] for step in steps] != list(range(len(steps))):
        raise ValueError('scan steps must be nonempty and contiguous')
    # Validate all moves before any adapter is called.
    moves = [tuple(LogicalMove(m['face'], m['quarter_turns'])
                   for m in step['moves_before_capture']) for step in steps]
    bench.preflight(plan)
    results = []
    seen = {}
    for step, step_moves in zip(steps, moves):
        for move in step_moves:
            record({'event': 'move_requested', 'step': step['step'], 'move': str(move), 'safe': safe})
            if safe:
                angle = {1: 90, 2: 180, 3: -90}[move.quarter_turns]
                print(f'Intended logical move: {move} ({angle:+d}°)', file=sys.stderr, flush=True)
            evidence = bench.rotate(move, safe=safe)
            if not isinstance(evidence, MoveEvidence):
                raise ReviewRequired('missing correlated move evidence')
            record({'event': 'move_observed', 'step': step['step'], 'move': str(move),
                    'completed': evidence.completed, 'physical_agreement': evidence.physical_agreement,
                    'evidence_id': evidence.evidence_id})
            if evidence.completed is not True or evidence.physical_agreement is not True or not evidence.evidence_id:
                raise ReviewRequired('move completion or physical agreement is unverified')
        capture = bench.capture(step['step'])
        if not isinstance(capture, CaptureEvidence):
            raise ReviewRequired('missing capture evidence')
        record({'event': 'capture_observed', 'step': step['step'], 'evidence_id': capture.evidence_id,
                'fresh_after_barrier': capture.fresh_after_barrier, 'freshness_assumed': assume_fresh,
                'visibility_verified': capture.visibility_verified,
                'observations': capture.observations})
        if ((capture.fresh_after_barrier is not True and not assume_fresh) or capture.visibility_verified is not True
                or not capture.evidence_id):
            raise ReviewRequired('capture freshness or required visibility is unverified')
        expected = set(step['sample_to_initial_facelet'])
        if (not isinstance(capture.observations, dict) or set(capture.observations) != expected
                or any(not isinstance(item, dict) or not isinstance(item.get('color'), str)
                       or not item['color'] or item['color'] == 'UNKNOWN'
                       for item in capture.observations.values())):
            raise ReviewRequired('capture has missing or unclassified required samples')
        for sample, target in step['sample_to_initial_facelet'].items():
            color = capture.observations[sample]['color']
            if target in seen and seen[target][0] != color:
                previous_color, previous_step, previous_sample = seen[target]
                raise ReviewRequired(
                    f'conflicting observations for {target} (initial sticker): '
                    f'step {previous_step:02d} {previous_sample}={previous_color}, '
                    f'step {step["step"]:02d} {sample}={color}')
            seen.setdefault(target, (color, step['step'], sample))
        results.append(capture.observations)
    return results
