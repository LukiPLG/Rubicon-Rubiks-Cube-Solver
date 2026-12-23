#!/usr/bin/env python3
"""Measure the average RGB of a configured region in a saved image."""
import argparse
import json
from pathlib import Path
import sys


def print_diagram():
    print("""Cube net (view each face from outside)

              ┌─────────┐
              │ U       │
              └─────────┘
┌─────────┬─────────┬─────────┬─────────┐
│ L       │ F       │ R       │ B       │
└─────────┼─────────┼─────────┴─────────┘
          │ D       │
          └─────────┘

Bottom-facing scan positions (* marks samples)

          LEFT              FRONT
     ┌────┬────┬────┐  ┌────┬────┬────┐
     │ L1 │ L2 │ L3 │  │ F1 │ F2 │ F3 │
     ├────┼────┼────┤  ├────┼────┼────┤
     │ L4 │ L5 │ L6 │  │ F4 │ F5 │ F6 │
     ├────┼────┼────┤  ├────┼────┼────┤
     │ L7 │ L8 │*L9 │  │*F7 │ F8 │ F9 │
     └────┴────┴────┘  └────┴────┴────┘
                       ┌────┬────┬────┐
                       │*D1 │*D2 │*D3 │
                       ├────┼────┼────┤
                       │*D4 │ D5 │*D6 │
                       ├────┼────┼────┤
                       │*D7 │*D8 │ D9 │
                       └────┴────┴────┘
                              DOWN

D1, F7 and L9 meet at the D/F/L corner. D9 is the hidden opposite
corner; D5 is the center. Each face is numbered row by row as viewed
directly from outside. Verify visibility on camera.""")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('diagram', help='print the cube net and D/F/L sampling positions')
    sample = sub.add_parser('sample', help='print the average RGB in a configured region')
    sample.add_argument('image', type=Path, help='saved camera image')
    sample.add_argument('--region', required=True, help='region name, for example D1')
    sample.add_argument('--regions', type=Path,
                        default=Path(__file__).resolve().parents[1] / 'config/vision/regions.json',
                        help='regions JSON (default: config/vision/regions.json)')
    args = parser.parse_args(argv)
    if args.command == 'diagram':
        print_diagram()
        return
    try:
        from PIL import Image, ImageStat
        regions = json.loads(args.regions.read_text())
        if not isinstance(regions, dict) or args.region not in regions:
            raise ValueError(f'unknown region: {args.region}')
        box = regions[args.region]
        if (not isinstance(box, list) or len(box) != 4
                or any(type(value) is not int for value in box)):
            raise ValueError(f'invalid box for region {args.region}')
        with Image.open(args.image) as image:
            left, top, right, bottom = box
            if not (0 <= left < right <= image.width and 0 <= top < bottom <= image.height):
                raise ValueError(f'box for {args.region} is outside the image')
            mean = ImageStat.Stat(image.convert('RGB').crop(tuple(box))).mean
        print(json.dumps([round(value) for value in mean]))
    except (ImportError, OSError, ValueError, TypeError) as exc:
        parser.exit(2, f'Calibration failed: {exc}\n')


if __name__ == '__main__':
    main()
