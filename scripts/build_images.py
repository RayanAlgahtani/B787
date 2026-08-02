"""Render the diagram at high DPI, drop everything that isn't cockpit hardware,
and write two images:

    build/trainer.png              embedded in the HTML trainer
    dist/787-cockpit-900dpi.png    full-resolution version, for printing

Why it works this way
---------------------
The PDF is vector art, so DPI buys real detail. We render at `render_dpi`,
then box-average down by `supersample` — that is cheaper antialiasing than
rendering straight to the target size.

Rendering the whole page at 900 dpi needs ~470 MB, so the page is rendered in
horizontal strips. Strip heights are forced even, and the reduction is an exact
integer box average, so each output pixel comes from one strip only and the
joins are invisible.

Elements are removed by connected component, never by drawing rectangles over
them: a component is either kept whole or dropped whole, so hardware cannot be
half-clipped. The one exception is `cuts`, for artwork that genuinely touches
the cockpit in the source file.
"""
from __future__ import annotations

import numpy as np
from PIL import Image
from scipy import ndimage

from common import BUILD, DIST, ROOT, content_box, load_config, page_size, render

cfg = load_config()
pdf = ROOT / cfg["source_pdf"]
DPI, SS = cfg["render_dpi"], cfg["supersample"]
STRIPS = 4


def keep_mask() -> np.ndarray:
    """Boolean mask, at classify_dpi, of the components we want to keep."""
    dpi = cfg["classify_dpi"]
    page = Image.open(render(pdf, dpi, BUILD / f"classify{dpi}")).convert("RGB")
    arr = np.array(page)
    W, H = page.size

    mask = (arr < cfg["white_threshold"]).any(axis=2)
    k = cfg["bridge_px"]
    labels, _ = ndimage.label(ndimage.binary_dilation(mask, np.ones((k, k), bool)))

    wanted, missing = set(), []
    for seed in cfg["keep_seeds"]:
        x, y = int(seed["x"] * W), int(seed["y"] * H)
        lab = int(labels[y, x])
        if lab == 0:
            missing.append(seed["name"])
        else:
            wanted.add(lab)
            print(f"  keep: {seed['name']:<38} (component {lab})")
    if missing:
        raise SystemExit(
            "Seed point landed on blank page for: "
            + ", ".join(missing)
            + "\nRun `make inspect` and update keep_seeds in config.json."
        )

    keep = np.isin(labels, list(wanted))
    for cut in cfg["cuts"]:
        x_max = int(cut.get("x_max", 1.0) * W)
        y_min = int(cut.get("y_min", 0.0) * H)
        keep[y_min:, :x_max] = False
        print(f"  cut : {cut['name']}")
    return keep


def main() -> None:
    BUILD.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)

    print("classifying artwork")
    keep = keep_mask()
    scale = DPI // cfg["classify_dpi"]  # classify px -> render px

    pw, ph = page_size(pdf, DPI)
    c = cfg["page_crop"]
    cx, cy = int(c["x"] * pw), int(c["y"] * ph)
    cw, ch = int(c["w"] * pw), int(c["h"] * ph)
    cw -= cw % SS  # keep strip maths exact
    ch -= ch % SS

    heights = [ch // STRIPS] * STRIPS
    heights = [h - h % SS for h in heights]
    heights[-1] = ch - sum(heights[:-1])
    if heights[-1] % SS:
        heights[-1] -= heights[-1] % SS
        ch = sum(heights)

    print(f"rendering {cw}x{ch} at {DPI} dpi in {STRIPS} strips")
    reduced, full_strips = [], []
    y_off = 0
    for i, h in enumerate(heights):
        path = render(pdf, DPI, BUILD / f"strip{i}", box=(cx, cy + y_off, cw, h))
        img = Image.open(path).convert("RGB")
        arr = np.array(img)
        img.close()

        top = cy + y_off
        r0, r1 = top // scale, -(-(top + h) // scale)
        block = np.repeat(np.repeat(keep[r0:r1], scale, axis=0), scale, axis=1)
        arr[~block[top - r0 * scale : top - r0 * scale + h, cx : cx + cw]] = 255

        strip = Image.fromarray(arr)
        strip.save(BUILD / f"clean{i}.png")
        full_strips.append(BUILD / f"clean{i}.png")
        reduced.append(strip.reduce(SS))
        print(f"  strip {i + 1}/{STRIPS}  {cw}x{h}")
        y_off += h
        del arr, block

    # trainer image
    trainer = Image.new("RGB", (reduced[0].width, sum(r.height for r in reduced)), "white")
    y = 0
    for r in reduced:
        trainer.paste(r, (0, y))
        y += r.height
    box = content_box(trainer, cfg["white_threshold"])
    pad = cfg["trim_pad"]
    trainer = trainer.crop(
        (
            max(0, box[0] - pad),
            max(0, box[1] - pad),
            min(trainer.width, box[2] + pad),
            min(trainer.height, box[3] + pad),
        )
    )
    trainer.save(BUILD / "trainer.png", optimize=True)
    print(f"wrote build/trainer.png  {trainer.width}x{trainer.height}")

    # print image, stitched at full resolution
    full = Image.new("RGB", (cw, ch), "white")
    y = 0
    for p in full_strips:
        s = Image.open(p)
        full.paste(s, (0, y))
        y += s.height
        s.close()
    box = content_box(full, cfg["white_threshold"])
    pad = cfg["trim_pad"] * SS
    full = full.crop(
        (
            max(0, box[0] - pad),
            max(0, box[1] - pad),
            min(full.width, box[2] + pad),
            min(full.height, box[3] + pad),
        )
    )
    out = ROOT / cfg["out_print_png"]
    full.save(out, optimize=True)
    print(f"wrote {cfg['out_print_png']}  {full.width}x{full.height}")


if __name__ == "__main__":
    main()
