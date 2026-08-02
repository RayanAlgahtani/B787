"""Shared helpers for the cockpit-diagram pipeline."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from PIL import Image

Image.MAX_IMAGE_PIXELS = None

ROOT = Path(__file__).resolve().parent.parent
BUILD = ROOT / "build"
DIST = ROOT / "dist"


def load_config() -> dict:
    with open(ROOT / "config.json") as fh:
        return json.load(fh)


def page_size(pdf: Path, dpi: int) -> tuple[int, int]:
    """Pixel size of the page at a given DPI, from the PDF's own media box."""
    out = subprocess.run(
        ["pdfinfo", str(pdf)], capture_output=True, text=True, check=True
    ).stdout
    for line in out.splitlines():
        if line.startswith("Page size:"):
            parts = line.split()
            wpt, hpt = float(parts[2]), float(parts[4])
            return round(wpt * dpi / 72), round(hpt * dpi / 72)
    raise RuntimeError("could not read page size from pdfinfo")


def render(pdf: Path, dpi: int, out_prefix: Path, box=None) -> Path:
    """Render the page (or a pixel box of it) to PNG via pdftoppm. Cached."""
    result = Path(str(out_prefix) + "-1.png")
    if result.exists():
        return result
    result.parent.mkdir(parents=True, exist_ok=True)
    cmd = ["pdftoppm", "-png", "-r", str(dpi)]
    if box:
        x, y, w, h = box
        cmd += ["-x", str(x), "-y", str(y), "-W", str(w), "-H", str(h)]
    cmd += [str(pdf), str(out_prefix)]
    subprocess.run(cmd, check=True)
    return result


def content_box(img: Image.Image, threshold: int) -> tuple[int, int, int, int]:
    """Bounding box of everything that is not background white."""
    import numpy as np

    mask = np.array(img.convert("L")) < threshold
    cols = np.where(mask.any(axis=0))[0]
    rows = np.where(mask.any(axis=1))[0]
    if not len(cols) or not len(rows):
        raise RuntimeError("image is blank")
    return int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1
