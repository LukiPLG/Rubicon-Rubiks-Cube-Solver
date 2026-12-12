#!/usr/bin/env python3
"""Verified logical alignment prototype; no hardware is controlled.

Sticker-identity macros can change logical shaft offsets modulo four. They
cannot reach odd-sum correction vectors. Clearance is not modeled.
"""
import argparse
import heapq
import importlib.util
import itertools
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'alignment_cube_model', ROOT / 'experiments/scan_coverage/scan_coverage.py')
cube = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(cube)
ZERO = (0,) * 6
SIDE_FACES = 'RFLB'
SIDE_RELEASE_TARGETS = tuple((u, 0, 0, d, 0, 0)
                             for u, d in itertools.product(range(4), repeat=2))


def add(a, b):
    return tuple((x+y) % 4 for x, y in zip(a, b))


def pose(values):
    result = tuple(values)
    if len(result) != 6 or any(type(x) is not int or x not in range(4) for x in result):
        raise ValueError('Six known integer quarter-turn offsets in URFDLB order required')
    return result


def effect(moves):
    stickers, offsets = cube.IDENTITY, ZERO
    for move in moves:
        stickers = cube.apply(stickers, move)
        offsets = cube.pose_after(offsets, move)
    return stickers, offsets


def macro_library():
    macros = []
    # (A B T2 A' B' T)^2: A/B are opposite and perpendicular to target T.
    for target in cube.FACES:
        a, b = ('U', 'D') if target in 'RL' else ('R', 'L')
        moves = [a, b, target+'2', a+"'", b+"'", target] * 2
        macros.append({'name': target+'_half', 'moves': moves})
    # Independently verified short relations generating odd offsets in face pairs.
    for a, b, c in [('U', 'R', 'F'), ('U', 'F', 'L'), ('U', 'L', 'B'),
                    ('U', 'B', 'R'), ('D', 'R', 'B')]:
        moves = [a, b, c+'2'] * 9
        macros.append({'name': a+b+'_quarter_pair', 'moves': moves})
        macros.append({'name': a+b+'_quarter_pair_inverse',
                       'moves': [cube.inverse(m) for m in reversed(moves)]})
    for macro in macros:
        stickers, delta = effect(macro['moves'])
        if stickers != cube.IDENTITY or sum(delta) % 2:
            raise RuntimeError('Invalid alignment generator')
        macro['delta_URFDLB'] = delta
    return macros


class UnreachableAlignment(ValueError):
    pass


class GripperAlignmentPlanner:
    """Logical prototype, shortest command cost within this macro library only."""

    def __init__(self):
        self.macros = macro_library()
        self.previous = {ZERO: None}
        self.cost = {ZERO: 0}
        queue = [(0, ZERO)]
        while queue:
            cost, current = heapq.heappop(queue)
            if cost != self.cost[current]:
                continue
            for i, macro in enumerate(self.macros):
                dest = add(current, macro['delta_URFDLB'])
                total = cost + len(macro['moves'])
                if total < self.cost.get(dest, float('inf')):
                    self.cost[dest] = total
                    self.previous[dest] = (current, i)
                    heapq.heappush(queue, (total, dest))

    def plan(self, current, target=ZERO):
        current, target = pose(current), pose(target)
        correction = tuple((t-c) % 4 for c, t in zip(current, target))
        if sum(correction) % 2:
            raise UnreachableAlignment(
                'Odd correction parity: cannot preserve all stickers and reach these shaft angles')
        chain = []
        node = correction
        while self.previous[node] is not None:
            node, macro = self.previous[node]
            chain.append(macro)
        return [move for i in reversed(chain) for move in self.macros[i]['moves']]

    def plan_to_any(self, current, allowed_targets):
        """Choose a reachable release pose; mechanical validity is caller-supplied."""
        current = pose(current)
        candidates = []
        for values in allowed_targets:
            target = pose(values)
            correction = tuple((t-c) % 4 for c, t in zip(current, target))
            if correction in self.cost:
                candidates.append((self.cost[correction], target))
        if not candidates:
            raise UnreachableAlignment('No allowed release target has reachable correction parity')
        _, target = min(candidates)
        return {'target': target, 'moves': self.plan(current, target)}

    def plan_side_release(self, side_offsets):
        """R/F/L/B must finish up; U/D are free and need no known shaft zero."""
        if set(side_offsets) != set(SIDE_FACES):
            raise ValueError('Known logical offsets for R, F, L and B are required')
        # U/D zeroes here are arbitrary mathematical references, not measured poses.
        current = pose(tuple(side_offsets[f] if f in SIDE_FACES else 0 for f in cube.FACES))
        selected = self.plan_to_any(current, SIDE_RELEASE_TARGETS)
        return {'moves': selected['moves'],
                'required_final_side_offsets': {f: 0 for f in SIDE_FACES},
                'unconstrained_faces': ['U', 'D']}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path,
                        default=ROOT / 'docs/architecture/gripper-alignment-results.json')
    args = parser.parse_args()
    planner = GripperAlignmentPlanner()
    reachable = len(planner.previous)
    expected = {v for v in itertools.product(range(4), repeat=6) if sum(v) % 2 == 0}
    assert set(planner.previous) == expected and reachable == 2048
    examples = []
    for current in [(2, 0, 0, 0, 0, 0), (1, 1, 0, 0, 0, 0), (1, 0, 0, 0, 0, 0)]:
        try:
            moves = planner.plan(current)
            stickers, delta = effect(moves)
            assert stickers == cube.IDENTITY and add(current, delta) == ZERO
            examples.append({'current_URFDLB': current, 'status': 'REACHABLE',
                             'commands': len(moves), 'moves': moves})
        except UnreachableAlignment as error:
            examples.append({'current_URFDLB': current, 'status': 'UNREACHABLE',
                             'reason': str(error)})
    report = {'qualification': 'SIMULATION_ONLY; no clearance or feedback validation',
              'logical_face_order': cube.FACES, 'target': ZERO,
              'reachable_corrections': reachable, 'total_offset_vectors': 4096,
              'criterion': 'sum(target-current) is even, modulo quarter turns',
              'macros': planner.macros, 'examples': examples,
              'hand_scramble_counterexample': {
                  'inserted_cube': 'Solved cube with a U turn applied before insertion',
                  'initial_gripper_offsets': ZERO, 'ordinary_solution': ["U'"],
                  'resulting_gripper_offsets': (3, 0, 0, 0, 0, 0),
                  'all_up_sticker_preserving_correction': 'UNREACHABLE'}}
    side_release = (0, 0, 1, 0, 0, 0)  # Only F is turned 90 degrees from all-up.
    accepted = 0
    for current in itertools.product(range(4), repeat=6):
        selected = planner.plan_to_any(current, [ZERO, side_release])
        assert sum((t-c) % 4 for c, t in zip(current, selected['target'])) % 2 == 0
        accepted += 1
    report['alternative_release'] = {
        'allowed_targets': [ZERO, side_release],
        'reachable_from_offset_vectors': accepted,
        'mechanical_release_validity': 'NOT ESTABLISHED; these targets are mathematical examples'}
    side_plans = {}
    for values in itertools.product(range(4), repeat=4):
        side_offsets = dict(zip(SIDE_FACES, values))
        selected = planner.plan_side_release(side_offsets)
        stickers, delta = effect(selected['moves'])
        assert stickers == cube.IDENTITY
        assert all((side_offsets[f] + delta[cube.FACES.index(f)]) % 4 == 0 for f in SIDE_FACES)
        side_plans[values] = (selected, delta)
    side_accepted = 0
    for current in itertools.product(range(4), repeat=6):
        key = tuple(current[cube.FACES.index(f)] for f in SIDE_FACES)
        selected, delta = side_plans[key]
        final = add(current, delta)
        assert all(final[cube.FACES.index(f)] == 0 for f in SIDE_FACES)
        side_accepted += 1
    report['actual_release_policy'] = {
        'constrained_faces': {f: [0] for f in SIDE_FACES},
        'unconstrained_faces': {f: [0, 1, 2, 3] for f in ['U', 'D']},
        'allowed_full_pose_count': len(SIDE_RELEASE_TARGETS),
        'distinct_side_offset_cases_verified': len(side_plans),
        'full_offset_cases_verified': side_accepted,
        'all_stickers_restored': True,
        'U_D_registration_required_for_release_planning': False,
        'max_commands_in_selected_macro_library': max(len(p[0]['moves']) for p in side_plans.values()),
        'mechanical_trajectory_qualification': 'NOT PERFORMED'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(f'{reachable}/4096 correction vectors reachable; all are even-sum.')
    print(f'All-up OR F-sideways target: {accepted}/4096 starting offsets have a correction.')
    print(f'Actual policy (R/F/L/B up; U/D free): {side_accepted}/4096 starting offsets verified.')
    for example in examples:
        print(example['current_URFDLB'], example['status'], example.get('commands', ''))


if __name__ == '__main__':
    main()
