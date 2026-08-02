"""Make the paper around the flight deck transparent, so the trainer can show
the panels against a dark cockpit rather than a white page.

Only the white *outside* the hardware is cleared. A global "white becomes
transparent" rule would punch holes through the artwork: the display faces, the
white legends and the switch guards are all near-white too. So the mask is
flood filled inward from the image border and stops at the first ink it meets,
which leaves anything enclosed by hardware untouched.

The image keeps its exact dimensions - marker and panel coordinates are
percentages of it, so a resize here would move every one of them.

    python3 scripts/transparency.py           # report what it would clear
    python3 scripts/transparency.py --write   # write the alpha channel
"""
from __future__ import annotations

import sys

import numpy as np
from PIL import Image
from scipy import ndimage

from common import ROOT, load_config

Image.MAX_IMAGE_PIXELS = None

WHITE = 250   # a pixel this bright on every channel counts as paper
FEATHER = 1   # pixels of edge softening, so panel rims do not alias harshly

# Some paper is enclosed by hardware and still background - the band under the
# glareshield arch is ringed by the glareshield and the main panel, so a flood
# from the border never reaches it. Size separates the two cleanly: measured on
# this diagram the largest such background region is 706,937 px and the largest
# genuine interior white (a legend plate) is 2,044 px. Anything above this sits
# far outside both.
ENCLOSED_MAX = 50_000


def main() -> None:
    cfg = load_config()
    path = ROOT / cfg["diagram_png"]
    img = Image.open(path)
    size = img.size
    rgb = np.asarray(img.convert("RGB"))

    paper = (rgb >= WHITE).all(axis=2)

    # Flood inward from the border: label the paper, keep only the components
    # that touch an edge. Enclosed white stays opaque.
    lab, n = ndimage.label(paper)
    edge = set(lab[0, :]) | set(lab[-1, :]) | set(lab[:, 0]) | set(lab[:, -1])
    edge.discard(0)

    sizes = ndimage.sum(paper, lab, range(1, n + 1))
    clear = {i + 1 for i in range(n) if sizes[i] > ENCLOSED_MAX}
    clear |= edge
    clear.discard(0)
    outside = np.isin(lab, list(clear))

    alpha = np.where(outside, 0, 255).astype(np.uint8)
    if FEATHER:
        # soften the boundary a touch so panel edges do not stair-step
        a = ndimage.uniform_filter(alpha.astype(np.float32), size=FEATHER * 2 + 1)
        alpha = np.maximum(alpha, 0)
        alpha = np.where(outside, np.minimum(alpha, a).astype(np.uint8), alpha)

    cleared = int(outside.sum())
    total = outside.size
    enclosed = int(paper.sum() - cleared)
    print(f"image        {size[0]}x{size[1]}")
    print(f"paper pixels {paper.sum():,}")
    print(f"  cleared    {cleared:,}  ({cleared / total:.1%} of the image)")
    print(f"  kept       {enclosed:,}  (white enclosed by hardware)")

    if "--write" not in sys.argv:
        print("\ndry run - pass --write to apply")
        return

    out = np.dstack([rgb, alpha])
    result = Image.fromarray(out, "RGBA")
    if result.size != size:
        raise SystemExit("refusing to write: dimensions changed")
    result.save(path, optimize=True)
    print(f"\nwrote {path.relative_to(ROOT)}  (RGBA, {path.stat().st_size / 1e6:.2f} MB)")


if __name__ == "__main__":
    main()
