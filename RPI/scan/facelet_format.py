"""Convert scan-result face grids to and from canonical solver facelets."""

FACES = 'URFDLB'


def facelet_string(value):
    """Return canonical labels; accept legacy 54-character scan results."""
    if isinstance(value, dict):
        if set(value) != set(FACES):
            raise ValueError('facelets must contain exactly U, R, F, D, L and B')
        rows = []
        for face in FACES:
            grid = value[face]
            if not isinstance(grid, list) or len(grid) != 3:
                raise ValueError(f'{face} must contain three rows')
            for number, row in enumerate(grid, 1):
                if not isinstance(row, str) or len(row) != 3 or any(c not in FACES for c in row):
                    raise ValueError(f'{face} row {number} must contain three U/R/F/D/L/B labels')
                rows.append(row)
        value = ''.join(rows)
    if not isinstance(value, str) or len(value) != 54 or any(c not in FACES for c in value):
        raise ValueError('facelets must contain exactly 54 U/R/F/D/L/B labels')
    return value


def facelet_grids(value):
    """Return six faces, each represented by three top-to-bottom rows."""
    text = facelet_string(value)
    return {face: [text[offset + row:offset + row + 3] for row in (0, 3, 6)]
            for face, offset in zip(FACES, range(0, 54, 9))}
