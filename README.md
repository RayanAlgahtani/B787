# Cockpit trainer

Turns a vector cockpit-diagram PDF into a single self-contained HTML file: an
interactive flight deck where every switch can carry your own description.
Built for the Boeing 787-8/9, but the pipeline is aircraft-agnostic — see
[Retargeting](#retargeting-to-another-aircraft).

```
make          # build dist/787-cockpit-trainer.html
make test     # drive the built file in headless Chrome
make labels   # extract the diagram's printed labels, with coordinates
make inspect  # list artwork components (used when retargeting)
```

Open `dist/787-cockpit-trainer.html` by double-clicking it. It runs offline
from a `file://` URL — no server, no build step at runtime.

## Setup

```
pip install -r requirements.txt
npm install                    # only needed for `make test`
```

Also required on PATH: `pdftoppm` and `pdfinfo` (Debian/Ubuntu:
`apt install poppler-utils`; macOS: `brew install poppler`).

## How the build works

**`scripts/build_images.py`** — the interesting part.

The source PDF is vector art, so DPI buys real detail rather than
interpolation. The page is rendered at 900 DPI and then box-averaged down by 2.
Supersampling like this gives cleaner antialiasing on small switch labels than
rendering straight to the target size.

A full 900 DPI page needs roughly 470 MB in memory, so it is rendered in four
horizontal strips. Strip heights are forced even and the reduction is an exact
integer box average, so every output pixel comes from exactly one strip and the
joins are invisible. Renders are cached in `build/`; delete them or run
`make distclean` to force a re-render.

Removing the parts of the diagram that aren't cockpit hardware — the logo, the
two HUD combiners, the two EFB screens, the aircraft side view, the title
block — is done by **connected-component labelling, not by drawing rectangles**.
Each `keep_seeds` entry in `config.json` is a point known to sit inside an
assembly you want; anything not connected to a seed is dropped whole. This
matters: rectangles get their edges wrong and silently clip real hardware,
which is exactly what went wrong before this approach was adopted.

The one exception is `cuts`. The aircraft side view physically touches the
pedestal in the artwork, so no amount of labelling separates them. That cut is
placed in the measured gap between the aircraft's tail and the pedestal's left
edge, verified against the source render.

**`scripts/bundle.py`** inlines both image layers as base64 into
`src/template.html`.

### The flight deck sits on a structure

`scripts/transparency.py` clears the paper around the hardware so the trainer
shows the panels against a dark interior rather than a white page. That alone
leaves them as islands, so `scripts/shell.py` builds the structure they are
mounted on: a morphological closing joins panels that are near each other — the
overhead to the glareshield, the side panels to the main panel — while genuinely
open space stays open. The footwell between the side panels and the pedestal is
902 px across and must not close; the gaps that should join are 92 px and 19 px,
so the radius has a wide margin either side.

Measure those gaps at the centre, not across the full width: the glareshield is
an arch, so the widest clear band understates the gap where bridging has to
happen. It is a separate layer (`src/shell.png`, ~0.15 MB) drawn under the
artwork, so the diagram stays the source of truth and the structure can be
re-tuned or dropped without re-deriving anything.

### The diagram is frozen

Marker positions are stored as percentages of the trainer image, so re-rendering
it with a different trim silently moves every marker. The built image is
therefore checked in as `src/diagram.png` and `bundle.py` prefers it over a
fresh `build/trainer.png`. `make` only re-bundles; `make images` re-renders from
the PDF and is for retargeting, when you are prepared to migrate marker data.

### Labels carry coordinates

The diagram's panel names, switch names and position labels are real text in the
vector art, not outlines. `scripts/labels.py` extracts all ~2000 of them with
positions and writes `build/labels.json`, mapping PDF points onto the image:

    img_x = x_pt * scale - offset_x          scale = render_dpi / supersample / 72
    img_y = (page_height_pt - y_pt) * scale - offset_y

`scale` follows from `config.json`; the offsets are where the trim landed and
live in `config.json` under `label_map`. They were derived by matching diagram
ink against the rendered page, and `make verify-labels` re-derives them to check
(99.4% ink match — the remainder is renderer antialiasing). This is what lets a
control be placed from its printed name instead of by hand-clicking it.

## The trainer

- **View** — drag to pan, scroll to zoom, or use `+` `-` `0` (fit) and `1` (1:1).
  Markers hold a constant on-screen size at any zoom, so they never cover the
  switch underneath.
- **Add switches** — click a control to drop a marker, then record it the way
  the FCOM does: a short summary of what it controls, a **Positions** list
  (`OFF`, `AUTO`, `OVRD` … each with its meaning), and an **Indications** list
  for the lights on it, each optionally carrying its colour. Drag markers to
  nudge them.
- **Panels** — press a panel and it glides in to fill the screen: overhead,
  glareshield, main instrument panel, control pedestal, and the two side
  panels. Press the same panel again to step closer, centred on where you
  pressed, so you zoom toward whatever caught your eye; after the last step it
  returns to the whole panel. A panel outlines faintly as you point at it, and
  a **← Flight deck** control shows which panel you are in and how far you have
  stepped. Regions live in `src/panels.json`.
  A region may set `"fit": "width"` — used for the glareshield, which is wide
  and shallow. It fills the width rather than being letterboxed, and inside it
  the wheel scrolls along the panel while ⌘/Ctrl-wheel still zooms.
- **Reading a switch** — the info sheet opens beside the control, never on top
  of it, and the diagram slides so the control sits in the strip left clear.
  Nothing is dimmed: the point is to read the sheet while looking at the
  hardware. A control shared by two identical switches (the FWD and AFT outflow
  valves, say) is one marker boxing both.
- **Index** — searchable list down the side; click an entry to fly to it.
- **Export / Import** — JSON. **This is the real backup.** Browser storage is
  tied to the file's location on disk, so moving or renaming the file, or
  clearing browser data, can orphan it.

Switch data lives entirely in the browser and in exported JSON. Rebuilding the
HTML does not touch it, but pointing the trainer at a re-cropped image will
shift marker positions, since they're stored as percentages of the image.

### Built-in reference switches

`src/switches.json` holds switch data transcribed from the FCOM. It is inlined
at build time, so a freshly opened trainer already has it. Ids are stable, and
on load anything already saved wins — so your edits survive a rebuild, and
switches added to the build since your last save are merged in. Deleting a
built-in switch is therefore not permanent; it returns on the next rebuild.

To place a new one, find its printed name in `build/labels.json` (`make labels`)
and use those coordinates rather than clicking by eye.

A marker looks like this. `positions` and `indications` are optional, and a
pre-structured-schema save with a single `description` string is migrated into
`summary` on load, without rewriting what is stored until you next edit it.

```json
{
  "id": "h1", "name": "APU selector", "x": 52.55, "y": 9.10, "w": 1.94, "h": 1.41,
  "summary": "What the control is, in a line or two.",
  "positions":   [{ "label": "OFF", "text": "What this position does." }],
  "indications": [{ "label": "FAULT", "color": "amber", "text": "What it means." }],

  "positionsTitle": "Control",     "indicationsTitle": "EICAS messages",
  "positionsBullets": false,       "indicationsBullets": false,
  "labelWidth": 178
}
```

The last three are per-switch display options, and each is stored only when it
differs from the default, so a switch left alone keeps tracking the default:

- **`…Title`** renames a section heading. An empty string drops the heading.
- **`…Bullets`** turns bullets off for that section — `summaryBullets`,
  `positionsBullets`, `indicationsBullets`, one checkbox each in Edit. Each line
  of a row's text is a bullet by default, which suits an FCOM position; a bare
  list of EICAS messages reads better without them. In the summary, only lines
  that start with `•` or `-` are bullets, so its intro line stays a paragraph.
- **`labelWidth`** is the label column width in pixels. Drag the divider
  between the two columns in the info sheet — it saves as you release.

`color` on a row tints its label. Colour what the panel colours: `MAN` is amber
on the diagram so it is amber here, `AUTO` is white so it is left alone. Sample
the artwork rather than guessing — an invented colour reads as an annunciator
colour that does not exist.

`w` and `h` are the control's measured size, as percentages of the image. With
them the marker outlines the control's own border and stays welded to it at any
zoom; without them it falls back to a fixed 34 px square. `scripts/measure.py`
checks every stored box still frames its control — that the box holds ink, has
clear background on all four sides, and does not collide with a neighbour.

Those boxes are measured by hand and **not** derived automatically. Three
automatic approaches were tried and each got boundaries wrong, because the gaps
in this artwork are around ten pixels: flood filling returns one piece of a
control drawn in several (an AUTO/MAN switch's segments and bezel are not
connected), growing a box outward merges the control with nearby leader lines,
and scanning outward from the centre is defeated by the background-coloured gap
between the segments. Every threshold that bridges a control also reaches its
neighbour. Measure, then verify.

## Retargeting to another aircraft

1. Drop the new PDF in `src/` and point `source_pdf` at it in `config.json`.
2. `make inspect` — prints every component with a suggested seed point.
3. Copy the seeds for the assemblies you want into `keep_seeds`. Sanity-check
   each one: a bbox centre can land in a hole on a hollow or L-shaped part.
4. Set `page_crop` to the region of the page worth rendering, as fractions.
5. `make && make test`.

Add a `cuts` entry only if some unwanted artwork genuinely touches hardware you
are keeping. Prefer seeds; cuts are the blunt instrument.

## Layout

```
config.json               all tunables: DPI, seeds, cuts, label_map, paths
src/787.pdf               source diagram
src/diagram.png           the frozen built image; marker coords are % of this
src/switches.json         reference switch data, built into the trainer
src/panels.json           clickable panel regions, measured from the artwork
src/shell.png             structure filling the gaps between the panels
src/template.html         trainer UI; __IW__ __IH__ __B64__ are filled at build
scripts/build_images.py   render, classify, mask, downsample, trim
scripts/labels.py         extract printed labels with coordinates
scripts/bundle.py         inline the image into the template
scripts/inspect_components.py
test/smoke.js             headless-Chrome checks of the built file
```

`make test` asserts the image loads at full resolution, fit-to-window works,
markers stay 34 px on screen across zoom levels, the info sheet opens, an added
switch survives a page reload, and search filters — and fails on any console
error.

## Note on the source diagram

`src/787.pdf` is © 2018 Cockpit Revolution and marked *Training Use Only — Not
for Operational Use*. It is included so the build reproduces; keep that
restriction in mind before distributing anything built from it. Nothing here is
a substitute for current FCOM/AFM material.
