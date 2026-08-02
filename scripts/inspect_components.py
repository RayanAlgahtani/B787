"""Print every connected component in the diagram, with a suggested seed point.

Run this when pointing the pipeline at a different aircraft's diagram:

    make inspect

Read the table, decide which rows are cockpit hardware, and copy their
suggested seeds into `keep_seeds` in config.json. Anything you do not seed
gets dropped whole.
"""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage

from common import BUILD, ROOT, load_config, render

cfg = load_config()
pdf = ROOT / cfg["source_pdf"]
dpi = cfg["classify_dpi"]

page = Image.open(render(pdf, dpi, BUILD / f"classify{dpi}")).convert("RGB")
arr = np.array(page)
W, H = page.size

mask = (arr < cfg["white_threshold"]).any(axis=2)
k = cfg["bridge_px"]
bridged = ndimage.binary_dilation(mask, np.ones((k, k), bool))
labels, count = ndimage.label(bridged)

print(f"page {W}x{H} at {dpi} dpi   {count} components\n")
print(f"{'area':>9}  {'bbox x':>13}  {'bbox y':>13}  {'mean RGB':>15}   suggested seed")
print("-" * 84)

rows = []
for i, sl in enumerate(ndimage.find_objects(labels), start=1):
    if sl is None:
        continue
    sel = labels[sl] == i
    area = int(sel.sum())
    if area < 400:
        continue
    ys, xs = sl
    cx, cy = (xs.start + xs.stop) / 2, (ys.start + ys.stop) / 2
    rows.append((area, xs, ys, arr[sl][sel].mean(axis=0).round(0), cx / W, cy / H))

for area, xs, ys, rgb, fx, fy in sorted(rows, key=lambda r: -r[0]):
    print(
        f"{area:>9}  {xs.start:>5}-{xs.stop:<7}  {ys.start:>5}-{ys.stop:<7}"
        f"  {str(rgb):>15}   "
        f'{{ "x": {fx:.4f}, "y": {fy:.4f} }}'
    )

print(
    "\nNote: a seed at the bbox centre can fall in a hole. If a component is "
    "hollow or L-shaped, pick a point you know is on solid hardware instead."
)
