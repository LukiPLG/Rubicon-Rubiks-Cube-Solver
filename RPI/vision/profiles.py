"""Load separate color calibration and pixel-region files."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_COLORS = ROOT / 'config/vision/colors.json'
DEFAULT_REGIONS = ROOT / 'config/vision/regions.json'


def load_profiles(color_path=DEFAULT_COLORS, regions_path=None):
    color_path = Path(color_path)
    colors = json.loads(color_path.read_text())
    path = Path(regions_path) if regions_path is not None else DEFAULT_REGIONS
    regions = json.loads(path.read_text())
    return colors, regions, path
