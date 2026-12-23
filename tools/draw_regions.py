#!/usr/bin/env python3
"""Draw configured camera sampling regions on a saved image."""
import argparse
import json
from pathlib import Path


DEFAULT_REGIONS = Path(__file__).resolve().parents[1] / 'config/vision/regions.json'


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('image', type=Path, help='saved camera image')
    parser.add_argument('--regions', type=Path, default=DEFAULT_REGIONS,
                        help='regions JSON (default: config/vision/regions.json)')
    parser.add_argument('--output', type=Path, default=Path('regions-overlay.png'),
                        help='new PNG file (default: regions-overlay.png)')
    parser.add_argument('--scale', type=int, default=3, choices=range(1, 9),
                        help='image enlargement factor from 1 to 8 (default: 3)')
    args = parser.parse_args(argv)
    if args.output.suffix.lower() != '.png':
        parser.error('output must have a .png extension')
    try:
        from PIL import Image, ImageDraw, ImageFont
        regions = json.loads(args.regions.read_text())
        if not isinstance(regions, dict) or not regions:
            raise ValueError('regions file must contain a nonempty object')
        with Image.open(args.image) as original:
            source = original.convert('RGB')
        for name, box in regions.items():
            if (not isinstance(name, str) or not name.strip() or not isinstance(box, list)
                    or len(box) != 4 or any(type(value) is not int for value in box)):
                raise ValueError('each region must have a name and four integer coordinates')
            left, top, right, bottom = box
            if not (0 <= left < right <= source.width and 0 <= top < bottom <= source.height):
                raise ValueError(f'region {name} is outside the {source.width}x{source.height} image')
        try:
            font = ImageFont.load_default(size=18)
        except TypeError:
            font = ImageFont.load_default()
        lines = [f'{index}. {name}  {box}' for index, (name, box) in enumerate(regions.items(), 1)]
        probe = ImageDraw.Draw(Image.new('RGB', (1, 1)))
        legend_width = max(int(probe.textlength(line, font=font)) for line in lines) + 32
        legend_width = max(legend_width, 260)
        line_height = 30
        display = source.resize((source.width * args.scale, source.height * args.scale), Image.Resampling.NEAREST)
        canvas = Image.new('RGB', (display.width + legend_width, max(display.height, 60 + line_height * len(lines))), 'white')
        canvas.paste(display, (0, 0))
        draw = ImageDraw.Draw(canvas)
        draw.text((display.width + 12, 12), f'Regions ({source.width} x {source.height} px)', fill='black', font=font)
        for index, ((name, box), line) in enumerate(zip(regions.items(), lines), 1):
            left, top, right, bottom = (value * args.scale for value in box)
            draw.rectangle((left, top, right - 1, bottom - 1), outline='magenta', width=2)
            label = str(index)
            text_box = draw.textbbox((0, 0), label, font=font)
            label_width = text_box[2] - text_box[0] + 8
            label_height = text_box[3] - text_box[1] + 8
            x = max(0, min(left, display.width - label_width))
            y = max(0, top - label_height)
            draw.rectangle((x, y, x + label_width, y + label_height), fill='black')
            draw.text((x + 4, y - text_box[1] + 4), label, fill='white', font=font)
            draw.text((display.width + 12, 45 + (index - 1) * line_height), line, fill='black', font=font)
        with args.output.open('xb') as output:
            canvas.save(output, format='PNG')
        print(f'Saved {args.output}')
    except (ImportError, OSError, ValueError, TypeError) as exc:
        parser.exit(1, f'Could not draw regions: {exc}\n')


if __name__ == '__main__':
    main()
