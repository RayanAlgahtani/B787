"""Pull the printed labels out of the source diagram, with coordinates.

The diagram is vector art whose panel names, switch names and position labels
are real text, not outlines. That means every labelled control already carries
a position, so markers can be placed from the artwork itself instead of by
hand-clicking several hundred of them.

Text lives in PDF points, origin bottom-left. The trainer image is that page
rendered at `render_dpi`, reduced by `supersample`, then trimmed to content:

    img_x = x_pt * scale - offset_x
    img_y = (page_height_pt - y_pt) * scale - offset_y
    scale = render_dpi / supersample / 72

`scale` follows from config; the offsets are wherever the trim landed and are
stored in `config.json` under `label_map`. `--verify` re-derives them from the
image itself by ink matching, which is how they were found in the first place.

    python3 scripts/labels.py            # write build/labels.json
    python3 scripts/labels.py --verify   # re-derive and check the offsets
"""
from __future__ import annotations

import json
import sys

import pypdfium2 as pdfium

from common import BUILD, ROOT, load_config

# Chars closer than this fraction of their own height are one run.
GAP = 0.55
# Baselines within this fraction of char height count as the same line.
BASELINE = 0.35


def page(cfg):
    doc = pdfium.PdfDocument(ROOT / cfg["source_pdf"])
    return doc[cfg.get("page", 0)]


def runs(pg) -> list[dict]:
    """Group the page's characters into left-to-right text runs."""
    tp = pg.get_textpage()
    out: list[dict] = []
    cur = None
    for i in range(tp.count_chars()):
        ch = tp.get_text_range(i, 1)
        x0, y0, x1, y1 = tp.get_charbox(i)
        if ch in "\r\n" or x1 <= x0:
            cur = None
            continue
        h = max(y1 - y0, 0.1)
        if (
            cur
            and abs(y0 - cur["y0"]) < h * BASELINE
            and x0 - cur["x1"] < h * GAP
        ):
            cur["text"] += ch
            cur["x1"] = max(cur["x1"], x1)
            cur["y1"] = max(cur["y1"], y1)
        else:
            cur = {"text": ch, "x0": x0, "y0": y0, "x1": x1, "y1": y1}
            out.append(cur)
    for r in out:
        r["text"] = " ".join(r["text"].split())
    return [r for r in out if r["text"]]


def mapper(cfg, pg):
    """Return f(x_pt, y_pt) -> (img_x, img_y) for the trainer image."""
    scale = cfg["render_dpi"] / cfg["supersample"] / 72
    page_h = pg.get_size()[1]
    ox = cfg["label_map"]["offset_x"]
    oy = cfg["label_map"]["offset_y"]
    return lambda x, y: (x * scale - ox, (page_h - y) * scale - oy)


def verify(cfg, pg) -> tuple[int, int]:
    """Re-derive the trim offsets by matching diagram ink against the page.

    The trainer image is a crop of the rendered page with unwanted components
    whitened out, so the offset is the position where the most of the image's
    ink lands on ink in the full render. Whitened areas simply do not vote.
    """
    import numpy as np
    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    scale = cfg["render_dpi"] / cfg["supersample"] / 72
    full = np.asarray(pg.render(scale=scale, grayscale=True).to_numpy()) < 200
    img = np.asarray(Image.open(ROOT / cfg["diagram_png"]).convert("L")) < 200
    th, tw = img.shape

    def best(step, cy, cx, span):
        f = full[::step, ::step]
        t = img[::step, ::step]
        h, w = t.shape
        top = None
        for oy in range(max(0, cy - span), min(f.shape[0] - h, cy + span) + 1):
            for ox in range(max(0, cx - span), min(f.shape[1] - w, cx + span) + 1):
                hit = int(np.logical_and(f[oy : oy + h, ox : ox + w], t).sum())
                if top is None or hit > top[0]:
                    top = (hit, oy, ox)
        return top

    step = 8
    _, cy, cx = best(step, full.shape[0] // step // 2, full.shape[1] // step // 2, 10**6)
    hit, oy, ox = best(1, cy * step, cx * step, step + 2)
    print(f"  ink match {hit}/{int(img.sum())} = {100 * hit / img.sum():.2f}%")
    return ox, oy


def main() -> None:
    cfg = load_config()
    pg = page(cfg)

    if "--verify" in sys.argv:
        ox, oy = verify(cfg, pg)
        have = (cfg["label_map"]["offset_x"], cfg["label_map"]["offset_y"])
        print(f"  derived offsets  x={ox} y={oy}")
        print(f"  config says      x={have[0]} y={have[1]}")
        if (ox, oy) != have:
            raise SystemExit("offsets disagree - update label_map in config.json")
        print("  label_map is correct")
        return

    from PIL import Image

    Image.MAX_IMAGE_PIXELS = None
    with Image.open(ROOT / cfg["diagram_png"]) as im:
        iw, ih = im.size

    to_img = mapper(cfg, pg)
    items = []
    for r in runs(pg):
        cx, cy = to_img((r["x0"] + r["x1"]) / 2, (r["y0"] + r["y1"]) / 2)
        if not (0 <= cx <= iw and 0 <= cy <= ih):
            continue  # sits in artwork the pipeline removed
        items.append(
            {
                "text": r["text"],
                "x": round(cx / iw * 100, 4),
                "y": round(cy / ih * 100, 4),
                "size": round(r["y1"] - r["y0"], 2),
            }
        )

    BUILD.mkdir(exist_ok=True)
    out = BUILD / "labels.json"
    out.write_text(json.dumps(items, indent=1))
    print(f"wrote build/labels.json  {len(items)} labels  (image {iw}x{ih})")


if __name__ == "__main__":
    main()
