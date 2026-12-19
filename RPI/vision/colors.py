"""Calibrated patch classification of an existing image, independent of capture."""
from math import sqrt


def classify(image, profile):
    """Classify rectangular samples using measured RGB references and thresholds.

    Results are diagnostic observations, not logical faces or validated cube state.
    No default references or thresholds are supplied for a physical robot.
    """
    if (not isinstance(profile, dict) or type(profile.get("version")) is not int
            or profile["version"] != 1 or not isinstance(profile.get("id"), str)
            or not profile["id"].strip()):
        raise ValueError("expected a version 1 profile with an id")
    if list(image.size) != profile.get("image_size"):
        raise ValueError("image dimensions do not match profile")
    references = profile.get("references", {})
    regions = profile.get("regions", {})
    if (not isinstance(references, dict) or len(references) < 2
            or not isinstance(regions, dict) or not regions):
        raise ValueError("at least two measured references and one region are required")
    for label, rgb in references.items():
        if (not isinstance(label, str) or not label.strip() or label == "UNKNOWN"
                or not isinstance(rgb, list) or len(rgb) != 3
                or any(type(value) is not int or not 0 <= value <= 255 for value in rgb)):
            raise ValueError("references must be named RGB triples; UNKNOWN is reserved")
    distance_limit = profile.get("max_distance")
    margin_limit = profile.get("min_margin")
    if any(type(n) not in (int, float) or not 0 <= n <= 442 for n in (distance_limit, margin_limit)):
        raise ValueError("measured distance and margin thresholds are required")
    from PIL import ImageStat

    rgb_image = image.convert("RGB")
    width, height = image.size
    output = {}
    for name, box in regions.items():
        if (not isinstance(name, str) or not name.strip() or not isinstance(box, list)
                or len(box) != 4 or any(type(value) is not int for value in box)):
            raise ValueError("regions must be named integer [left, top, right, bottom] boxes")
        left, top, right, bottom = box
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            raise ValueError(f"region outside image: {name}")
        mean = ImageStat.Stat(rgb_image.crop(tuple(box))).mean
        distances = sorted(
            (sqrt(sum((observed - reference) ** 2 for observed, reference in zip(mean, rgb))), label)
            for label, rgb in references.items()
        )
        distance, label = distances[0]
        margin = distances[1][0] - distance
        accepted = distance <= distance_limit and margin >= margin_limit and margin > 0
        output[name] = {
            "color": label if accepted else "UNKNOWN",
            "mean_rgb": mean,
            "distance": distance,
            "margin": margin,
        }
    return output
