import importlib.util
import itertools
import json
from pathlib import Path
import random
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'alignment', ROOT / 'experiments/gripper_alignment/gripper_alignment.py')
alignment = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(alignment)
REFERENCE = json.loads((ROOT / 'tests/scan_coverage/kociemba_reference.json').read_text())['quarter_turns']


def reference_effect(moves, initial=tuple(range(54))):
    state = initial
    offsets = [0] * 6
    for token in moves:
        turns = 2 if token.endswith('2') else 3 if token.endswith("'") else 1
        offsets['URFDLB'.index(token[0])] += turns
        for _ in range(turns):
            dest = [None] * 54
            for src, target in enumerate(REFERENCE[token[0]]):
                dest[target] = state[src]
            state = tuple(dest)
    return state, tuple(x % 4 for x in offsets)


class AlignmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.planner = alignment.GripperAlignmentPlanner()

    def test_every_macro_preserves_all_stickers_against_independent_reference(self):
        for macro in self.planner.macros:
            stickers, delta = reference_effect(macro['moves'])
            self.assertEqual(stickers, tuple(range(54)), macro['name'])
            self.assertEqual(delta, macro['delta_URFDLB'])

    def test_reachable_set_is_exactly_the_2048_even_vectors(self):
        expected = {v for v in itertools.product(range(4), repeat=6) if sum(v) % 2 == 0}
        self.assertEqual(set(self.planner.previous), expected)
        self.assertEqual(len(expected), 2048)

    def test_all_offsets_accept_even_corrections_and_reject_odd_ones(self):
        for offsets in itertools.product(range(4), repeat=6):
            if sum(offsets) % 2:
                with self.assertRaises(alignment.UnreachableAlignment):
                    self.planner.plan(offsets)
            else:
                moves = self.planner.plan(offsets)
                net = [0] * 6
                for token in moves:
                    net['URFDLB'.index(token[0])] += 2 if token.endswith('2') else 3 if token.endswith("'") else 1
                self.assertEqual(tuple((a+b) % 4 for a, b in zip(offsets, net)), (0,) * 6)

    def test_sample_plans_preserve_scrambled_state_and_reach_targets(self):
        rng = random.Random(20261111)
        initial, _ = reference_effect(rng.choices(list(alignment.cube.PERMS), k=40))
        for _ in range(20):
            start = tuple(rng.randrange(4) for _ in range(6))
            target = tuple(rng.randrange(4) for _ in range(5))
            target += ((sum(start)-sum(target)) % 2,)
            moves = self.planner.plan(start, target)
            stickers, delta = reference_effect(moves, initial)
            self.assertEqual(stickers, initial)
            self.assertEqual(alignment.add(start, delta), target)

    def test_hand_scrambled_single_U_cannot_reach_six_fixed_targets(self):
        scrambled, _ = reference_effect(['U'])
        solved, delta = reference_effect(["U'"], scrambled)
        self.assertEqual(solved, tuple(range(54)))
        self.assertEqual(delta, (3, 0, 0, 0, 0, 0))
        with self.assertRaises(alignment.UnreachableAlignment):
            self.planner.plan(delta)

    def test_unknown_pose_rejected_and_already_aligned_needs_no_moves(self):
        self.assertEqual(self.planner.plan((0,) * 6), [])
        for bad in [(None,) * 6, (0,) * 5, (4,) * 6]:
            with self.assertRaises(ValueError):
                self.planner.plan(bad)

    def test_up_or_one_sideways_target_covers_all_4096_starting_offsets(self):
        targets = [(0,) * 6, (0, 0, 1, 0, 0, 0)]
        for current in itertools.product(range(4), repeat=6):
            selected = self.planner.plan_to_any(current, targets)
            self.assertIn(selected['target'], targets)
            net = [0] * 6
            for token in selected['moves']:
                net['URFDLB'.index(token[0])] += 2 if token.endswith('2') else 3 if token.endswith("'") else 1
            self.assertEqual(tuple((c+d) % 4 for c, d in zip(current, net)), selected['target'])

    def test_half_turn_alternatives_and_all_six_sideways_do_not_fix_odd_parity(self):
        odd = (1, 0, 0, 0, 0, 0)
        up_or_down = list(itertools.product((0, 2), repeat=6))
        for targets in [up_or_down, [(0,) * 6, (1,) * 6], []]:
            with self.assertRaises(alignment.UnreachableAlignment):
                self.planner.plan_to_any(odd, targets)

    def test_four_sides_up_with_U_D_free_covers_every_starting_pose(self):
        plans = {}
        for values in itertools.product(range(4), repeat=4):
            sides = dict(zip('RFLB', values))
            selected = self.planner.plan_side_release(sides)
            stickers, delta = reference_effect(selected['moves'])
            self.assertEqual(stickers, tuple(range(54)))
            self.assertEqual(selected['required_final_side_offsets'], dict.fromkeys('RFLB', 0))
            plans[values] = delta
        for current in itertools.product(range(4), repeat=6):
            key = tuple(current['URFDLB'.index(f)] for f in 'RFLB')
            final = alignment.add(current, plans[key])
            self.assertTrue(all(final['URFDLB'.index(f)] == 0 for f in 'RFLB'))

    def test_already_aligned_sides_need_no_moves_regardless_of_U_D(self):
        selected = self.planner.plan_side_release(dict.fromkeys('RFLB', 0))
        self.assertEqual(selected['moves'], [])
        for u, d in itertools.product(range(4), repeat=2):
            current = (u, 0, 0, d, 0, 0)
            self.assertEqual(self.planner.plan_to_any(current, alignment.SIDE_RELEASE_TARGETS)['moves'], [])

    def test_release_needs_known_side_offsets_only(self):
        with self.assertRaises(ValueError):
            self.planner.plan_side_release({'R': 0, 'F': 0, 'L': 0})
        with self.assertRaises(ValueError):
            self.planner.plan_side_release({'R': None, 'F': 0, 'L': 0, 'B': 0})


if __name__ == '__main__':
    unittest.main()
