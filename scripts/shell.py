"""Fill the space between the panels so the flight deck reads as one structure.

Clearing the paper left the panels as islands in the dark. This builds the
structure they are mounted on: the gaps *between* nearby panels get filled,
so the overhead joins the glareshield and the side panels join the main panel,
while genuinely open space - the footwell between the side panels and the
pedestal - stays open.

It is a separate layer rather than a change to `diagram.png`, so the artwork
stays the source of truth and this can be re-tuned or dropped without
re-deriving anything. Same dimensions, so no marker or panel coordinate moves.

Bridging is a morphological closing. `REACH` is the radius, so gaps up to twice
it are joined. Measured on this diagram:

    overhead bottom -> glareshield top      92 px   <- at the centre column
    main panel bottom -> side panel top     19 px
    side panel -> pedestal (the footwell)  902 px   <- must stay open

so anything from about 50 to 400 closes the first two and leaves the third.
Measure at the centre, not across the full width: the glareshield is an arch,
so the widest clear band understates the gap where it actually has to bridge.

    python3 scripts/shell.py            # report
    python3 scripts/shell.py --write    # write src/shell.png
"""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image
from scipy import ndimage

from common import ROOT, load_config

Image.MAX_IMAGE_PIXELS = None

REACH = 60          # closing radius in pixels; joins gaps up to 2*REACH
GROW = 10           # a small rim beyond the hardware, so panels sit on it
SHELL = (74, 77, 82)  # structural grey: darker than the panels, so they read raised


def spread(mask: np.ndarray, r: int) -> np.ndarray:
    """Dilate by a disk of radius r, via the distance transform.

    A 2r+1 structuring element over 34 megapixels is minutes of work; the
    distance transform gives the identical result in one linear pass.
    """
    if r <= 0:
        return mask
    return ndimage.distance_transform_edt(~mask) <= r


def shrink(mask: np.ndarray, r: int) -> np.ndarray:
    """Erode by a disk of radius r - the same trick, inside out."""
    if r <= 0:
        return mask
    return ndimage.distance_transform_edt(mask) > r


def main() -> None:
    cfg = load_config()
    src = ROOT / cfg["diagram_png"]
    img = Image.open(src)
    if img.mode != "RGBA":
        raise SystemExit(f"{src.name} has no alpha - run scripts/transparency.py first")
    alpha = np.asarray(img)[:, :, 3]
    solid = alpha > 40

    closed = shrink(spread(solid, REACH), REACH)   # closing: join what is near
    closed = spread(closed, GROW)                  # a rim for the panels to sit on
    gaps = closed & ~solid

    print(f"image        {img.size[0]}x{img.size[1]}")
    print(f"hardware     {solid.sum():,} px")
    print(f"shell fills  {gaps.sum():,} px between and around the panels")

    if "--write" not in sys.argv:
        print("\ndry run - pass --write to build the layer")
        return

    out = np.zeros(alpha.shape + (4,), dtype=np.uint8)
    out[closed, 0], out[closed, 1], out[closed, 2] = SHELL
    out[closed, 3] = 255
    shell = Image.fromarray(out)
    if shell.size != img.size:
        raise SystemExit("refusing to write: dimensions changed")
    dest = ROOT / "src" / "shell.png"
    shell.save(dest, optimize=True)
    print(f"\nwrote {dest.relative_to(ROOT)}  ({dest.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
