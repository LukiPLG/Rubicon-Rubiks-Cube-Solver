"""Independent move fixtures and identity-level coverage/reconstruction checks."""
import copy
import importlib.util
import json
from pathlib import Path
import random
import unittest
from RPI.scan.facelet_format import facelet_string

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location(
    'scan_coverage', ROOT / 'experiments/scan_coverage/scan_coverage.py')
scan = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scan)
REFERENCE = json.loads((Path(__file__).parent / 'kociemba_reference.json').read_text())


def reference_apply(state, token):
    turns = 2 if token.endswith('2') else 3 if token.endswith("'") else 1
    for _ in range(turns):
        result = [None] * 54
        for src, dest in enumerate(REFERENCE['quarter_turns'][token[0]]):
            result[dest] = state[src]
        state = tuple(result)
    return state


def verify_certificate(result, case, initial=tuple(range(54))):
    """Replay using published permutations, not the experiment's move function."""
    state = initial
    pose = tuple(case.get('start_pose', [0] * 6))
    rules, allowed, _ = scan.normalize_case(case)
    reconstructed, first_witness = {}, {}
    assert [s['after_move'] for s in result['steps'] if s['after_move'] is not None] == result['scan_moves']
    for step in result['steps']:
        token = step['after_move']
        if token is not None:
            assert token in allowed
            state = reference_apply(state, token)
            offsets = list(pose)
            face = 'URFDLB'.index(token[0])
            offsets[face] = (offsets[face] + (2 if token.endswith('2') else
                                           3 if token.endswith("'") else 1)) % 4
            pose = tuple(offsets)
        assert list(pose) == step['gripper_offsets_URFDLB']
        expected_slots = [p for p in scan.visible(rules, pose) if p not in scan.CENTERS]
        assert [scan.index(s['current_position']) for s in step['samples']] == expected_slots
        for sample in step['samples']:
            p = scan.index(sample['current_position'])
            original = scan.index(sample['initial_sticker'])
            assert state[p] == initial[original], (step['step'], sample)
            reconstructed[original] = state[p]
            first_witness.setdefault(sample['initial_sticker'], {
                'step': step['step'], 'current_position': sample['current_position']})
        assert len(reconstructed) == step['cumulative_coverage']
    assert len(reconstructed) == result['covered']
    assert first_witness == result['coverage_witnesses']
    for token in result['restore_moves']:
        state = reference_apply(state, token)
    assert state == initial
    assert all(reconstructed[p] == initial[p] for p in reconstructed)
    return reconstructed


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = scan.default_cases()
        cls.results = {case['name']: scan.run_case(case) for case in cls.cases}

    def test_all_six_geometric_moves_match_published_permutations(self):
        for face in scan.FACES:
            self.assertEqual(list(scan.QUARTER_TURNS[face]), REFERENCE['quarter_turns'][face])

    def test_moves_preserve_bijection_types_and_centers(self):
        for perm in scan.PERMS.values():
            self.assertEqual(sorted(perm), list(scan.IDENTITY))
            self.assertEqual({perm[p] for p in scan.CORNERS}, scan.CORNERS)
            self.assertEqual({perm[p] for p in scan.EDGES}, scan.EDGES)
            self.assertTrue(all(perm[p] == p for p in scan.CENTERS))

    def test_inverse_and_four_quarter_turns(self):
        for token in scan.PERMS:
            self.assertEqual(scan.apply(scan.apply(scan.IDENTITY, token), scan.inverse(token)), scan.IDENTITY)
        for face in scan.FACES:
            state = scan.IDENTITY
            for _ in range(4):
                state = scan.apply(state, face)
            self.assertEqual(state, scan.IDENTITY)

    def test_opposite_turns_commute_but_adjacent_turns_do_not(self):
        for a, b in [('U', 'D'), ('R', 'L'), ('F', 'B')]:
            self.assertEqual(scan.apply(scan.apply(scan.IDENTITY, a), b),
                             scan.apply(scan.apply(scan.IDENTITY, b), a))
        self.assertNotEqual(scan.apply(scan.apply(scan.IDENTITY, 'U'), 'F'),
                            scan.apply(scan.apply(scan.IDENTITY, 'F'), 'U'))

    def test_expected_positive_and_negative_coverage(self):
        expected = {'front_ring': 48, 'two_face_rings': 48, 'three_face_rings': 48,
                    'corner_view_nine_stickers': 48, 'corner_view_six_stickers': 48,
                    'corner_view_four_stickers': 48,
                    'one_corner_one_edge': 48, 'corners_only': 24, 'edges_only': 24,
                    'front_ring_front_turns_only': 8, 'front_ring_no_turns': 8,
                    'covered_centers_only': 0, 'pose_gated_minimal_view': 48}
        for name, count in expected.items():
            self.assertEqual(self.results[name]['covered'], count, name)

    def test_every_certificate_against_independent_reference(self):
        for case in self.cases:
            verify_certificate(self.results[case['name']], case)

    def test_reconstruction_on_twenty_legal_scrambled_initial_states(self):
        rng = random.Random(20261111)
        for _ in range(20):
            initial = scan.IDENTITY
            for token in rng.choices(list(scan.PERMS), k=40):
                initial = reference_apply(initial, token)
            for case in self.cases:
                verify_certificate(self.results[case['name']], case, initial)

    def test_pose_gates_are_respected_and_return_to_nonzero_start(self):
        case = {'name': 'nonzero_pose', 'start_pose': [1, 2, 3, 0, 0, 0],
                'samples': [{'slot': s, 'requires_pose': {'F': [0]}} for s in ('F1', 'F2')]}
        result = scan.run_case(case)
        self.assertEqual(result['covered'], 48)
        self.assertTrue(result['gripper_pose_restored'])
        verify_certificate(result, case)

    def test_corrupted_sample_certificate_is_detected(self):
        result = copy.deepcopy(self.results['front_ring'])
        result['steps'][0]['samples'][0]['initial_sticker'] = 'B9'
        with self.assertRaises(AssertionError):
            verify_certificate(result, self.cases[0])

    def test_invalid_inputs_rejected(self):
        for case in [{'name': 'bad_slot', 'samples': ['F0']},
                     {'name': 'bad_move', 'samples': ['F1'], 'allowed_moves': ['X']},
                     {'name': 'bad_pose', 'samples': [{'slot': 'F1', 'requires_pose': {'F': [4]}}]}]:
            with self.assertRaises(ValueError):
                scan.run_case(case)

    def test_all_576_static_corner_edge_pairs_are_reachable(self):
        for corner in scan.CORNERS:
            for edge in scan.EDGES:
                rules = [(corner, {}), (edge, {})]
                _, routes = scan.routing_table(rules, tuple(scan.PERMS))
                self.assertTrue(all((p, ()) in routes for p in scan.MOVABLE))

    def test_pose_gate_changes_which_sticker_type_is_visible(self):
        result = self.results['pose_gated_minimal_view']
        samples = [sample for step in result['steps'] for sample in step['samples']]
        self.assertEqual({s['current_position'] for s in samples}, {'F1', 'F2'})
        for step in result['steps']:
            self.assertLessEqual(len(step['samples']), 1)
            for sample in step['samples']:
                expected = 0 if sample['current_position'] == 'F1' else 1
                self.assertEqual(step['gripper_offsets_URFDLB'][2], expected)

    def test_preferred_view_contains_one_corner_and_three_incident_edges(self):
        case = next(c for c in self.cases if c['name'] == 'corner_view_nine_stickers')
        cubies = {}
        for sample in case['samples']:
            face, cell = divmod(scan.index(sample), 9)
            row, col = divmod(cell, 3)
            position = tuple(scan.NORMALS[face][j] + (col-1)*scan.RIGHT[face][j]
                             + (row-1)*scan.DOWN[face][j] for j in range(3))
            cubies.setdefault(position, []).append(sample)
        self.assertEqual(set(cubies), {(1, 1, 1), (1, 1, 0), (0, 1, 1), (1, 0, 1)})
        self.assertEqual(len(cubies[(1, 1, 1)]), 3)
        self.assertTrue(all(len(samples) == 2 for pos, samples in cubies.items()
                            if pos != (1, 1, 1)))

    def test_dfl_fixed_plan_against_independent_reference(self):
        plan = json.loads((ROOT / 'config/scan/dfl-corner.simulated.json').read_text())
        self.assertEqual(plan['qualification']['status'], 'SIMULATION_ONLY')
        view = plan['view_contract']['sample_to_current_facelet']
        self.assertEqual(set(view.values()), {'D1', 'F7', 'L9', 'D2', 'F8', 'D4', 'L8', 'F4', 'L6'})
        initial = reference_apply(reference_apply(scan.IDENTITY, 'R'), "F'")
        current, seen = initial, set()
        for step in plan['steps']:
            for move in step['moves_before_capture']:
                current = reference_apply(current, move['face'] + {1: '', 2: '2', 3: "'"}[move['quarter_turns']])
            for sample, target in step['sample_to_initial_facelet'].items():
                original = scan.index(target)
                self.assertEqual(current[scan.index(view[sample])], initial[original])
                seen.add(original)
        self.assertEqual(seen, scan.MOVABLE)
        for move in plan['restore_moves']:
            current = reference_apply(current, move['face'] + {1: '', 2: '2', 3: "'"}[move['quarter_turns']])
        self.assertEqual(current, initial)

    def test_bottom_view_d9_hidden_plan_against_independent_reference(self):
        from RPI.scan.reconstruct import reconstruct
        plan = json.loads((ROOT / 'config/scan/d-bottom-d9-hidden.simulated.json').read_text())
        self.assertEqual(plan['qualification']['status'], 'SIMULATION_ONLY')
        view = plan['view_contract']['sample_to_current_facelet']
        self.assertEqual(set(view.values()), {'D1', 'D2', 'D3', 'D4', 'D6', 'D7', 'D8', 'F7', 'L9'})
        self.assertEqual(len(plan['steps']), 21)
        rng = random.Random(20261222)
        for _ in range(10):
            initial = scan.IDENTITY
            for token in rng.choices(list(scan.PERMS), k=25):
                initial = reference_apply(initial, token)
            current, seen, observations = initial, set(), []
            for step in plan['steps']:
                for move in step['moves_before_capture']:
                    current = reference_apply(current, move['face'] + {1: '', 2: '2', 3: "'"}[move['quarter_turns']])
                observations.append({sample: {'color': scan.FACES[current[scan.index(position)] // 9]}
                                     for sample, position in view.items()})
                for sample, target in step['sample_to_initial_facelet'].items():
                    original = scan.index(target)
                    self.assertEqual(current[scan.index(view[sample])], initial[original])
                    seen.add(original)
            self.assertEqual(seen, scan.MOVABLE)
            assembled = reconstruct(plan, observations, {face: face for face in scan.FACES})
            self.assertEqual(assembled['status'], 'COMPLETE_UNVERIFIED')
            self.assertEqual(facelet_string(assembled['facelets']), ''.join(scan.FACES[pos // 9] for pos in initial))
            for move in plan['restore_moves']:
                current = reference_apply(current, move['face'] + {1: '', 2: '2', 3: "'"}[move['quarter_turns']])
            self.assertEqual(current, initial)

    def test_exported_fixed_scan_reconstructs_using_only_configured_routes(self):
        plan = json.loads((ROOT / 'config/scan/ufr-corner.simulated.json').read_text())
        self.assertEqual(plan['qualification']['status'], 'SIMULATION_ONLY')
        self.assertEqual(len(plan['steps']), 13)
        initial = reference_apply(reference_apply(scan.IDENTITY, 'L'), 'D2')
        current = initial
        reconstructed = {}
        completed = 0
        def token(move):
            return move['face'] + {1: '', 2: '2', 3: "'"}[move['quarter_turns']]
        for step in plan['steps']:
            for move in step['moves_before_capture']:
                current = reference_apply(current, token(move))
                completed += 1
            for sample, target in step['sample_to_initial_facelet'].items():
                pos = scan.index(plan['view_contract']['sample_to_current_facelet'][sample])
                original = scan.index(target)
                self.assertEqual(current[pos], initial[original])
                reconstructed[original] = current[pos]
        self.assertEqual(completed, 12)
        self.assertEqual(set(reconstructed), scan.MOVABLE)
        for move in plan['restore_moves']:
            current = reference_apply(current, token(move))
        self.assertEqual(current, initial)
        serialized = json.dumps(plan)
        for forbidden in ('motorId', 'motor_id', 'pulsePin', 'pulse_count'):
            self.assertNotIn(forbidden, serialized)


if __name__ == '__main__':
    unittest.main()
