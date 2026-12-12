#!/usr/bin/env python3
"""Offline facelet-identity coverage experiment. No motors or camera are used."""
from __future__ import annotations

import argparse
from collections import deque
from itertools import product
import json
from pathlib import Path

FACES = 'URFDLB'
IDENTITY = tuple(range(54))
CENTERS = frozenset(range(4, 54, 9))
MOVABLE = frozenset(set(IDENTITY) - CENTERS)
CORNERS = frozenset(f * 9 + s for f in range(6) for s in (0, 2, 6, 8))
EDGES = MOVABLE - CORNERS
NORMALS = ((0, 1, 0), (1, 0, 0), (0, 0, 1),
           (0, -1, 0), (-1, 0, 0), (0, 0, -1))
RIGHT = ((1, 0, 0), (0, 0, -1), (1, 0, 0),
         (1, 0, 0), (0, 0, 1), (-1, 0, 0))
DOWN = ((0, 0, 1), (0, -1, 0), (0, -1, 0),
        (0, 0, -1), (0, -1, 0), (0, -1, 0))


def label(index):
    return FACES[index // 9] + str(index % 9 + 1)


def index(name):
    if len(name) != 2 or name[0] not in FACES or name[1] not in '123456789':
        raise ValueError(f'Invalid facelet: {name!r}')
    return FACES.index(name[0]) * 9 + int(name[1]) - 1


def parse_move(token):
    if token not in tuple(f + suffix for f in FACES for suffix in ('', '2', "'")):
        raise ValueError(f'Invalid move: {token!r}')
    return FACES.index(token[0]), {'': 1, '2': 2, "'": 3}[token[1:]]


def inverse(token):
    face, turns = parse_move(token)
    return FACES[face] + {1: "'", 2: '2', 3: ''}[turns]


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def rotate_clockwise(v, axis):
    # Exact -90 degree Rodrigues rotation about outward unit face normal.
    x, y, z = axis
    a, b, c = v
    cross = (y*c-z*b, z*a-x*c, x*b-y*a)
    parallel = dot(v, axis)
    return tuple(parallel*n-k for n, k in zip(axis, cross))


def make_quarter_turns():
    stickers = []
    for face in range(6):
        for cell in range(9):
            row, col = divmod(cell, 3)
            pos = tuple(NORMALS[face][j] + (col-1)*RIGHT[face][j]
                        + (row-1)*DOWN[face][j] for j in range(3))
            stickers.append((pos, NORMALS[face]))
    lookup = {sticker: i for i, sticker in enumerate(stickers)}
    result = {}
    for face, axis in zip(FACES, NORMALS):
        perm = []
        for pos, normal in stickers:
            dest = (rotate_clockwise(pos, axis), rotate_clockwise(normal, axis)) \
                if dot(pos, axis) == 1 else (pos, normal)
            perm.append(lookup[dest])
        result[face] = tuple(perm)
    return result


QUARTER_TURNS = make_quarter_turns()
PERMS = {}
for _face in FACES:
    _perm = IDENTITY
    for _suffix in ('', '2', "'"):
        _perm = tuple(QUARTER_TURNS[_face][p] for p in _perm)
        PERMS[_face + _suffix] = _perm


def apply(state, token):
    result = [None] * 54
    for src, dest in enumerate(PERMS[token]):
        result[dest] = state[src]
    return tuple(result)


def pose_after(pose, token):
    face, turns = parse_move(token)
    result = list(pose)
    result[face] = (result[face] + turns) % 4
    return tuple(result)


def normalize_case(case):
    rules = []
    for raw in case['samples']:
        raw = {'slot': raw} if isinstance(raw, str) else raw
        requirements = {}
        for face, offsets in raw.get('requires_pose', {}).items():
            if face not in FACES or not offsets or any(x not in range(4) for x in offsets):
                raise ValueError('Invalid pose requirement')
            requirements[FACES.index(face)] = frozenset(offsets)
        rules.append((index(raw['slot']), requirements))
    moves = tuple(case.get('allowed_moves', PERMS))
    if len(set(moves)) != len(moves):
        raise ValueError('Duplicate allowed moves')
    for move in moves:
        parse_move(move)
    start_pose = tuple(case.get('start_pose', [0] * 6))
    if len(start_pose) != 6 or any(x not in range(4) for x in start_pose):
        raise ValueError('Six registered starting poses required')
    return rules, moves, start_pose


def visible(rules, pose):
    return sorted({slot for slot, req in rules
                   if all(pose[f] in offsets for f, offsets in req.items())})


def routing_table(rules, moves):
    """Exact reverse BFS of (one sticker position, relevant gripper offsets).

    The projection is sufficient: visibility depends only on supplied pose gates,
    and moving one sticker never depends on the other sticker identities.
    Clearance/path-dependent motion restrictions are NOT represented.
    """
    relevant = tuple(sorted({face for _, req in rules for face in req}))
    # Full gating can produce 54*4096 states; defaults have at most one gate.
    routes = {}
    queue = deque()
    for offsets in product(range(4), repeat=len(relevant)):
        pose = [0] * 6
        for face, offset in zip(relevant, offsets):
            pose[face] = offset
        for slot in visible(rules, pose):
            node = (slot, offsets)
            routes[node] = None
            queue.append(node)
    while queue:
        pos, offsets = node = queue.popleft()
        for token in moves:
            face, turns = parse_move(token)
            previous_offsets = list(offsets)
            if face in relevant:
                k = relevant.index(face)
                previous_offsets[k] = (previous_offsets[k] - turns) % 4
            previous = (PERMS[inverse(token)][pos], tuple(previous_offsets))
            if previous not in routes:
                routes[previous] = (token, node)
                queue.append(previous)
    return relevant, routes


def run_case(case):
    rules, moves, start_pose = normalize_case(case)
    relevant, routes = routing_table(rules, moves)
    start_key = tuple(start_pose[f] for f in relevant)
    reachable = {i for i in MOVABLE if (i, start_key) in routes}
    state, pose = IDENTITY, start_pose
    seen, witnesses, steps, listing = set(), {}, [], []

    def observe(after_move):
        slots = visible(rules, pose)
        samples = [{'current_position': label(slot), 'initial_sticker': label(state[slot])}
                   for slot in slots if state[slot] in MOVABLE]
        new = []
        for sample in samples:
            initial = index(sample['initial_sticker'])
            if initial not in seen:
                new.append(sample['initial_sticker'])
                witnesses[sample['initial_sticker']] = {
                    'step': len(steps), 'current_position': sample['current_position']}
                seen.add(initial)
        steps.append({'step': len(steps), 'after_move': after_move,
                      'gripper_offsets_URFDLB': list(pose), 'capture': bool(samples),
                      'samples': samples, 'new_initial_stickers': new,
                      'cumulative_coverage': len(seen)})

    observe(None)
    while seen != reachable:
        positions = {initial: p for p, initial in enumerate(state)}
        offsets = tuple(pose[f] for f in relevant)
        paths = set()
        for target in sorted(reachable - seen):
            node = (positions[target], offsets)
            path = []
            while routes[node] is not None:
                token, node = routes[node]
                path.append(token)
            paths.add(tuple(path))
        candidates = []
        for path in sorted(paths):
            predicted, predicted_pose = state, pose
            gain = set()
            for token in path:
                predicted = apply(predicted, token)
                predicted_pose = pose_after(predicted_pose, token)
                gain.update(predicted[p] for p in visible(rules, predicted_pose)
                            if predicted[p] in MOVABLE and predicted[p] not in seen)
            if path and gain:
                candidates.append((len(gain) / len(path), len(gain), -len(path), path))
        if not candidates:
            raise RuntimeError('Reachability/planner inconsistency')
        path = max(candidates)[-1]
        before = len(seen)
        for token in path:
            state = apply(state, token)
            pose = pose_after(pose, token)
            listing.append(token)
            observe(token)
            if seen == reachable:
                break
        if len(seen) <= before:
            raise RuntimeError('Planner made no progress')

    restore = [inverse(token) for token in reversed(listing)]
    for token in restore:
        state = apply(state, token)
        pose = pose_after(pose, token)
    assert state == IDENTITY and pose == start_pose
    assert seen == reachable
    return {
        'name': case['name'], 'assumption': case.get('assumption', ''),
        'status': 'COMPLETE' if seen == MOVABLE else 'INCOMPLETE',
        'covered': len(seen), 'corners': len(seen & CORNERS), 'edges': len(seen & EDGES),
        'unobservable': [label(i) for i in sorted(MOVABLE - reachable)],
        'scan_moves': listing, 'restore_moves': restore,
        'scan_command_count': len(listing), 'restore_command_count': len(restore),
        'total_quarter_turns': sum(min(parse_move(t)[1], 4-parse_move(t)[1])
                                   for t in listing + restore),
        'capture_count': sum(step['capture'] for step in steps),
        'identity_restored': state == IDENTITY, 'gripper_pose_restored': pose == start_pose,
        'coverage_witnesses': witnesses, 'steps': steps,
    }


def default_cases():
    ring = [f'F{i}' for i in (1, 2, 3, 4, 6, 7, 8, 9)]
    return [
        {'name': 'front_ring', 'samples': ring,
         'assumption': 'All eight non-center F positions always visible.'},
        {'name': 'two_face_rings', 'samples': ring + [s.replace('F', 'R') for s in ring],
         'assumption': 'All non-center F and R positions always visible.'},
        {'name': 'three_face_rings', 'samples': ring + [s.replace('F', f) for f in 'RU' for s in ring],
         'assumption': 'All non-center F, R and U positions always visible.'},
        {'name': 'corner_view_nine_stickers',
         'samples': ['U9', 'R1', 'F3', 'U6', 'R2', 'U8', 'F2', 'F6', 'R4'],
         'assumption': 'Preferred corner-facing view: three stickers of UFR corner '
                       'and both stickers of incident UR, UF and FR edges; no other corners.'},
        {'name': 'corner_view_six_stickers',
         'samples': ['U9', 'R1', 'F3', 'U6', 'F2', 'R4'],
         'assumption': 'Three stickers of UFR corner, one sticker per incident edge.'},
        {'name': 'corner_view_four_stickers',
         'samples': ['F3', 'U6', 'F2', 'R4'],
         'assumption': 'One sticker of UFR corner, one sticker per incident edge.'},
        {'name': 'one_corner_one_edge', 'samples': ['F1', 'F2'],
         'assumption': 'Only F1 and F2 always visible.'},
        {'name': 'corners_only', 'samples': ['F1', 'F3', 'F7', 'F9']},
        {'name': 'edges_only', 'samples': ['F2', 'F4', 'F6', 'F8']},
        {'name': 'front_ring_front_turns_only', 'samples': ring,
         'allowed_moves': ['F', 'F2', "F'"]},
        {'name': 'front_ring_no_turns', 'samples': ring, 'allowed_moves': []},
        {'name': 'covered_centers_only', 'samples': ['F5']},
        {'name': 'pose_gated_minimal_view',
         'samples': [{'slot': 'F1', 'requires_pose': {'F': [0]}},
                     {'slot': 'F2', 'requires_pose': {'F': [1]}}],
         'assumption': 'Synthetic occlusion: F1 visible at F offset 0, F2 at offset 1.'},
    ]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, help='JSON list of measured or hypothetical cases')
    parser.add_argument('--output', type=Path, default=Path('docs/architecture/scan-coverage-results.json'))
    args = parser.parse_args()
    cases = json.loads(args.cases.read_text()) if args.cases else default_cases()
    results = [run_case(case) for case in cases]
    document = {
        'experiment': 'Offline unique-sticker coverage; not hardware validation',
        'assumptions': ['Ideal legal face turns without slip; all initial identities distinct',
                        'Visibility rules supplied, not measured from CAD or photographs',
                        'Known registered starting gripper poses; no clearance restrictions',
                        'One move per command; half turns count as one command',
                        'Greedy shortest-target routing; listings are not proven optimal'],
        'cases': cases, 'results': results,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(document, indent=2) + '\n')
    for result in results:
        print(f"{result['name']}: {result['covered']}/48 "
              f"({result['corners']} corner, {result['edges']} edge), "
              f"{result['scan_command_count']} scan + {result['restore_command_count']} restore commands, "
              f"{result['capture_count']} captures; restored={result['identity_restored']}")


if __name__ == '__main__':
    main()
