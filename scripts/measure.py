"""Check that each switch's marker box actually frames its control.

A marker carries `w` and `h` so its highlight traces the control's border
rather than sitting on it as a fixed-size square. Those boxes are measured by
hand from the diagram and stored in `src/switches.json`.

They are not derived automatically, and that is deliberate. Three approaches
were tried and all of them got boundaries wrong: flood filling returns one
piece of a control drawn in several (an AUTO/MAN switch's two segments and its
bezel are not connected); growing a box outward merges the control with the
label leader lines a few pixels away; and scanning outward along lines through
the centre is defeated by the background-coloured gap between those segments.
The gaps here are around ten pixels, so every threshold that bridges a control
also reaches its neighbours. This is the same trap `keep_seeds` exists to avoid,
and the same answer applies: measure, then verify.

So this script verifies instead of guessing. For each marker it asserts the box
holds the control's ink, sits clear of the background on all four sides, and
does not collide with another marker's box.

    python3 scripts/measure.py           # report
    python3 scripts/measure.py --check   # exit non-zero on any failure
"""
from __future__ import annotations

import json
import sys

import numpy as np
from PIL import Image

from common import ROOT, load_config

Image.MAX_IMAGE_PIXELS = None

TOL = 12        # colour distance from the local background that counts as ink
MIN_FILL = 0.04  # a box this empty is not framing anything
EDGE = 3        # border ring that should be clear background, in pixels


def local_bg(arr: np.ndarray, cx: int, cy: int, half: int = 170) -> np.ndarray:
    """The panel colour around a control.

    Sampled locally: the diagram's commonest colour overall is the white paper
    around the panels, which would make every grey pixel count as ink.
    """
    win = arr[max(0, cy - half):cy + half, max(0, cx - half):cx + half]
    cols, counts = np.unique(win.reshape(-1, 3), axis=0, return_counts=True)
    return cols[counts.argmax()].astype(np.int16)


def main() -> None:
    cfg = load_config()
    img = Image.open(ROOT / cfg["diagram_png"]).convert("RGB")
    arr = np.asarray(img)
    W, H = img.size
    seed = json.loads((ROOT / cfg["switches"]).read_text())

    problems, boxes = [], []
    for s in seed:
        if "w" not in s or "h" not in s:
            continue
        cx, cy = s["x"] * W / 100, s["y"] * H / 100
        hw, hh = s["w"] * W / 200, s["h"] * H / 200
        x0, y0 = int(round(cx - hw)), int(round(cy - hh))
        x1, y1 = int(round(cx + hw)), int(round(cy + hh))
        boxes.append((s["id"], x0, y0, x1, y1))

        bg = local_bg(arr, int(cx), int(cy))
        ink = np.abs(arr[y0:y1, x0:x1].astype(np.int16) - bg).max(axis=2) > TOL
        fill = ink.mean()

        ring = np.concatenate([
            ink[:EDGE].ravel(), ink[-EDGE:].ravel(),
            ink[:, :EDGE].ravel(), ink[:, -EDGE:].ravel(),
        ])
        touching = ring.mean()

        flag = ""
        if fill < MIN_FILL:
            flag = "BOX IS EMPTY"
            problems.append(s["id"])
        elif touching > 0.25:
            flag = "CONTROL TOUCHES THE BOX EDGE"
            problems.append(s["id"])
        print(f"  {s['name'][:40]:<40} {x1 - x0:4d}x{y1 - y0:<4d} px   "
              f"fill {fill:5.1%}   edge {touching:5.1%}  {flag}")

    for i, a in enumerate(boxes):
        for b in boxes[i + 1:]:
            if a[1] < b[3] and b[1] < a[3] and a[2] < b[4] and b[2] < a[4]:
                print(f"  OVERLAP: {a[0]} and {b[0]}")
                problems.append(a[0])

    if problems:
        msg = f"{len(problems)} marker box(es) failed: {sorted(set(problems))}"
        if "--check" in sys.argv:
            raise SystemExit(msg)
        print(msg)
    else:
        print("all marker boxes frame their control")


if __name__ == "__main__":
    main()
