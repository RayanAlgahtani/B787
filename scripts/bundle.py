"""Inline the trainer image into the HTML template to produce a single
self-contained file that runs offline from a file:// URL."""
from __future__ import annotations

import base64
import json

from PIL import Image

from common import BUILD, ROOT, load_config

cfg = load_config()
# The frozen diagram wins over a fresh render: marker coordinates are stored as
# percentages of its exact trim, so re-rendering would shift every marker.
img_path = ROOT / cfg.get("diagram_png", "")
if not img_path.is_file():
    img_path = BUILD / "trainer.png"
if not img_path.exists():
    raise SystemExit("no diagram: expected src/diagram.png, or run `make images` first")

with Image.open(img_path) as im:
    w, h = im.size

seed_path = ROOT / cfg.get("switches", "")
seed = json.loads(seed_path.read_text()) if seed_path.is_file() else []
for i, s in enumerate(seed):
    for key in ("id", "name", "x", "y"):
        if key not in s:
            raise SystemExit(f"{seed_path.name}[{i}]: missing '{key}'")
ids = [s["id"] for s in seed]
dupes = {i for i in ids if ids.count(i) > 1}
if dupes:
    raise SystemExit(f"{seed_path.name}: duplicate ids {sorted(dupes)}")

panels_path = ROOT / cfg.get("panels", "")
panels = json.loads(panels_path.read_text()) if panels_path.is_file() else []
for i, p in enumerate(panels):
    for key in ("id", "name", "x", "y", "w", "h"):
        if key not in p:
            raise SystemExit(f"{panels_path.name}[{i}]: missing '{key}'")

shell_path = ROOT / cfg.get("shell_png", "")
shell_b64 = (
    base64.b64encode(shell_path.read_bytes()).decode() if shell_path.is_file() else ""
)
if shell_b64:
    with Image.open(shell_path) as sh:
        if sh.size != (w, h):
            raise SystemExit(
                f"{shell_path.name} is {sh.size[0]}x{sh.size[1]}, diagram is {w}x{h} - "
                "the layers must match or they will not line up"
            )

b64 = base64.b64encode(img_path.read_bytes()).decode()
html = (ROOT / cfg["template"]).read_text()
html = (
    html.replace("__IW__", str(w))
    .replace("__IH__", str(h))
    # "</" would end the script element early, whatever it sits inside
    .replace("__SEED__", json.dumps(seed, ensure_ascii=False).replace("</", "<\\/"))
    .replace("__PANELS__", json.dumps(panels, ensure_ascii=False).replace("</", "<\\/"))
    .replace("__SHELL__", shell_b64)
    .replace("__B64__", b64)
)

leftover = [
    t
    for t in ("__IW__", "__IH__", "__SEED__", "__PANELS__", "__SHELL__", "__B64__")
    if t in html
]
if leftover:
    raise SystemExit(f"template placeholder not replaced: {leftover}")

out = ROOT / cfg["out_html"]
out.parent.mkdir(exist_ok=True)
out.write_text(html)

# The same data as an importable file. A save always wins on load, so anyone
# who already opened the trainer will not see edits to the built-in switches;
# importing this is how they pick them up.
if seed:
    (out.parent / "787-switches.json").write_text(
        json.dumps(seed, indent=2, ensure_ascii=False) + "\n"
    )
print(
    f"wrote {cfg['out_html']}  {len(html) / 1024 / 1024:.2f} MB  "
    f"(image {w}x{h} from {img_path.relative_to(ROOT)}, "
    f"{len(seed)} switches, {len(panels)} panels)"
)
