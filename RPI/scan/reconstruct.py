"""Reconstruct an initial logical cube from independently acquired scan images.

This is an offline interpreter, not a motion controller or a physical validation.
"""
from RPI.domain.cube import Cube
from RPI.domain.face import FaceletIndex
from RPI.domain.moves import LogicalMove
from RPI.domain.permutations import permute
from RPI.domain.validation import CubeValidator
from RPI.scan.facelet_format import facelet_grids


def reconstruct(plan, observations, face_colors):
    if plan.get('schema_version') != 1 or plan.get('requires', {}).get('cube_convention') != 'URFDLB-v1':
        raise ValueError('unsupported scan plan or cube convention')
    if set(face_colors) != set('URFDLB') or len(set(face_colors.values())) != 6 or any(not isinstance(c, str) or not c or c == 'UNKNOWN' for c in face_colors.values()):
        raise ValueError('provide six distinct registered center colors keyed by URFDLB')
    inverse_colors = {color: face for face, color in face_colors.items()}
    view = plan['view_contract']['sample_to_current_facelet']
    if not view:
        raise ValueError('empty view contract')
    indices = {sample: FaceletIndex.parse(slot).value for sample, slot in view.items()}
    if len(set(indices.values())) != len(indices) or any(i % 9 == 4 for i in indices.values()):
        raise ValueError('view must map samples to distinct non-center facelets')
    steps = plan['steps']
    if len(observations) != len(steps) or not steps:
        raise ValueError('one observation set per scan step is required')
    identities = tuple(range(54))
    evidence = {i: [] for i in range(54)}
    moves = []
    for number, (step, sample_set) in enumerate(zip(steps, observations)):
        if step['step'] != number:
            raise ValueError('scan steps must be ordered and contiguous')
        for entry in step['moves_before_capture']:
            move = LogicalMove(entry['face'], entry['quarter_turns'])
            identities = permute(identities, move)
            moves.append(move)
        mapping = step['sample_to_initial_facelet']
        if set(mapping) != set(indices) or set(sample_set) != set(indices):
            raise ValueError(f'step {number}: sample names do not match view contract')
        for sample, pos in indices.items():
            target = FaceletIndex.parse(mapping[sample]).value
            if identities[pos] != target:
                raise ValueError(f'step {number}: invalid initial-facelet mapping for {sample}')
            item = sample_set[sample]
            color = item['color']
            if color != 'UNKNOWN' and color not in inverse_colors:
                raise ValueError(f'step {number}: unregistered color {color!r}')
            evidence[target].append({'step': number, 'sample': sample, **item})
    restored = identities
    for entry in plan['restore_moves']:
        restored = permute(restored, LogicalMove(entry['face'], entry['quarter_turns']))
    if restored != tuple(range(54)):
        raise ValueError('restoration moves do not restore sticker identities')
    labels, problems = [], {}
    for i in range(54):
        if i % 9 == 4:
            labels.append('URFDLB'[i // 9])
            continue
        colors = {item['color'] for item in evidence[i] if item['color'] != 'UNKNOWN'}
        if len(colors) != 1:
            problems[str(FaceletIndex(i))] = 'missing or unknown' if not colors else 'conflicting colors'
            labels.append('?')
        else:
            labels.append(inverse_colors[colors.pop()])
    result = {'source': 'camera', 'status': 'INCOMPLETE' if problems else 'COMPLETE_UNVERIFIED',
              'facelets': None, 'problems': problems,
              'evidence': {str(FaceletIndex(i)): items for i, items in evidence.items() if items},
              'freshness': 'UNVERIFIED'}
    if not problems:
        cube = Cube.from_facelets(''.join(labels))
        validation = CubeValidator().validate(cube)
        result['facelets'] = facelet_grids(cube.to_facelets())
        result['legality_issues'] = [dict(code=i.code, message=i.message) for i in validation.issues]
        if not validation.valid:
            result['status'] = 'INVALID'
    return result
