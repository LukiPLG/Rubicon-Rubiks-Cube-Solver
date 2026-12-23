"""Diagnostic global brightness normalization for captured images."""
from statistics import median


def normalize_brightness(image, target=128):
    """Scale RGB toward a target median luma, limiting gain and clipping."""
    if not 1 <= target <= 254:
        raise ValueError("target brightness must be between 1 and 254")
    rgb = image.convert("RGB")
    pixels = list(rgb.getdata())
    luma = [0.2126*r + 0.7152*g + 0.0722*b for r, g, b in pixels]
    middle = median(luma)
    gain = min(2.0, max(0.5, target / middle)) if middle else 1.0
    result = []
    for pixel in pixels:
        peak = max(pixel)
        scale = min(gain, 255 / peak) if peak else gain
        result.append(tuple(min(255, round(channel * scale)) for channel in pixel))
    rgb.putdata(result)
    return rgb
