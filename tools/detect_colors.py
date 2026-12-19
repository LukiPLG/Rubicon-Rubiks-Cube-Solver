#!/usr/bin/env python3
"""Analyze a previously captured image; this script never opens a device."""
import argparse
import io
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from RPI.vision.colors import classify


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path, help="saved image, such as a camera JPEG")
    parser.add_argument("profile", type=Path, help="version 1 color and pixel-region profile")
    args = parser.parse_args(argv)
    try:
        from PIL import Image
    except ImportError:
        parser.error("Pillow is required; install the project's vision extra")
    try:
        image_bytes = args.image.read_bytes()
        profile_bytes = args.profile.read_bytes()
        profile = json.loads(profile_bytes)
        with Image.open(io.BytesIO(image_bytes)) as image:
            observations = classify(image, profile)
            image_size = list(image.size)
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
