#!/usr/bin/env python3
"""Analyze a previously captured image; this script never opens a device."""
import argparse
import io
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from RPI.vision.colors import classify
from RPI.vision.profiles import DEFAULT_COLORS, load_profiles


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="saved image, such as a camera JPEG")
    parser.add_argument("--colors", type=Path, help="color calibration JSON (default: config/vision/colors.json)")
    parser.add_argument("--regions", type=Path, help="regions JSON (default: config/vision/regions.json)")
    parser.add_argument("--region", help="show only one configured region, such as D8")
    parser.add_argument("-v", "--verbose", action="store_true",
                        help="include ranked reference distances, thresholds and pixel diagnostics")
    args = parser.parse_args(argv)
    try:
        from PIL import Image
    except ImportError:
        parser.error("Pillow is required; install the project's vision extra")
    try:
        image_bytes = args.image.read_bytes()
        profile, regions, _ = load_profiles(args.colors or DEFAULT_COLORS, args.regions)
        with Image.open(io.BytesIO(image_bytes)) as image:
            observations = classify(image, profile, regions, verbose=args.verbose)
            image_size = list(image.size)
        if args.region is not None:
            if args.region not in observations:
                raise ValueError(f"unknown region: {args.region}")
            observations = {args.region: observations[args.region]}
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Color analysis failed: {exc}\n")
    print(json.dumps({
        "profile_id": profile["id"],
        "image_size": image_size,
        "freshness": "UNVERIFIED",
        "observations": observations,
    }, indent=2))


if __name__ == "__main__":
    main()
