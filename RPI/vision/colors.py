"""Calibrated patch classification of an existing image, independent of capture."""
import colorsys
from math import cos, hypot, pi, sin

DISTANCE_METRIC = "hsv_hs_v1"


def validate_references(references):
    if not isinstance(references, dict) or len(references) < 2:
        raise ValueError("at least two color references are required")
    for label, rgb in references.items():
        if (not isinstance(label, str) or not label.strip() or label == "UNKNOWN"
                or not isinstance(rgb, list) or len(rgb) != 3
                or any(type(value) is not int or not 0 <= value <= 255 for value in rgb)):
            raise ValueError("references must be named RGB triples; UNKNOWN is reserved")


def hue_saturation(rgb):
    """Map RGB to a two-dimensional hue/saturation color wheel."""
    hue, saturation, _ = colorsys.rgb_to_hsv(*(value / 255.0 for value in rgb))
    return (255.0 * saturation * cos(2 * pi * hue),
            255.0 * saturation * sin(2 * pi * hue))


def classify(image, profile, regions, *, verbose=False):
    """Classify rectangular samples using measured RGB references and thresholds.

    Results are diagnostic observations, not logical faces or validated cube state.
    No default references or thresholds are supplied for a physical robot.
    """
    if (not isinstance(profile, dict) or type(profile.get("version")) is not int
            or profile["version"] != 2 or not isinstance(profile.get("id"), str)
            or not profile["id"].strip()):
        raise ValueError("expected a version 2 color profile with an id")
    if profile.get("distance_metric") != DISTANCE_METRIC:
        raise ValueError("profile must specify distance_metric hsv_hs_v1 and thresholds calibrated for it")
    if list(image.size) != profile.get("image_size"):
        raise ValueError("image dimensions do not match profile")
    if any(key in profile for key in ("regions", "references", "face_references")):
        raise ValueError("color profile must use separate regions and facelet_references")
    if not isinstance(regions, dict) or not regions:
        raise ValueError("a nonempty regions mapping is required")
    facelet_references = profile.get("facelet_references", {})
    if not isinstance(facelet_references, dict) or set(facelet_references) != set(regions):
        raise ValueError("color calibration must contain exactly the configured region names")
    expected = None
    for name, refs in facelet_references.items():
        validate_references(refs)
        if expected is None:
            expected = set(refs)
        elif set(refs) != expected:
            raise ValueError(f"color names for {name} do not match other regions")
    distance_limit = profile.get("max_distance")
    margin_limit = profile.get("min_margin")
    if any(type(n) not in (int, float) or not 0 <= n <= 510 for n in (distance_limit, margin_limit)):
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
        crop = rgb_image.crop(tuple(box))
        mean = ImageStat.Stat(crop).mean
        active_references = facelet_references[name]
        observed = hue_saturation(mean)
        distances = sorted((hypot(observed[0] - reference[0], observed[1] - reference[1]), label)
                           for label, rgb in active_references.items()
                           for reference in (hue_saturation(rgb),))
        distance, label = distances[0]
        margin = distances[1][0] - distance
        accepted = distance <= distance_limit and margin >= margin_limit and margin > 0
        output[name] = {
            "color": label if accepted else "UNKNOWN",
            "mean_rgb": mean,
            "distance": distance,
            "margin": margin,
            "distance_metric": DISTANCE_METRIC,
            "rejection_reason": (None if accepted else
                                 "DISTANCE_THRESHOLD" if distance > distance_limit else
                                 "MARGIN_THRESHOLD"),
        }
        if verbose:
            hue, saturation, value = colorsys.rgb_to_hsv(*(channel / 255.0 for channel in mean))
            pixels = list(crop.getdata())
            output[name]["details"] = {
                "box": box,
                "sample_hsv": {"hue_degrees": hue * 360.0, "saturation": saturation, "value": value},
                "sample_hue_saturation_vector": list(observed),
                "references": [
                    {"color": label, "rgb": active_references[label],
                     "hue_saturation_vector": list(hue_saturation(active_references[label])),
                     "distance": distance}
                    for distance, label in distances
                ],
                "max_distance": distance_limit,
                "min_margin": margin_limit,
                "within_max_distance": distance <= distance_limit,
                "margin_meets_minimum": margin >= margin_limit,
                "unique_nearest": margin > 0,
                "pixel_count": len(pixels),
                "fraction_any_channel_255": sum(max(pixel) == 255 for pixel in pixels) / len(pixels),
                "fraction_all_channels_at_least_250": sum(min(pixel) >= 250 for pixel in pixels) / len(pixels),
            }
    return output
