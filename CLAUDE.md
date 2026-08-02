# Notes for Claude Code

Read `README.md` first — it explains why the pipeline is built the way it is.

## Ground rules learned the hard way

- **Never remove artwork with rectangles.** Two earlier attempts clipped real
  hardware (the overhead panel's right edge, and pedestal structure) because
  the boundaries were guessed. Use `keep_seeds` in `config.json`; components are
  kept or dropped whole. `cuts` exist only for artwork that physically touches
  hardware, and each one should be justified by a measurement.
- **Measure before cutting.** Boundaries in this diagram are tight: the gap
  between the overhead panel's right edge and the HUD is about 100 px at 600 DPI.
  Scan column/row density on the source render rather than eyeballing.
- **Verify numerically, not visually.** After a change, assert that removed
  elements have zero pixels in their regions and that each kept assembly still
  has content. Screenshots miss subtle clipping.
- **Marker boxes (`w`/`h`) are measured by hand, not detected.** Flood fill,
  outward box growth and centre-out scan lines were all tried and all got
  boundaries wrong — gaps in this artwork are ~10 px, so any threshold that
  bridges a control's own pieces also reaches its neighbours. `measure.py` now
  only verifies stored boxes. If you add switches, read the box off a magnified
  crop and let `make verify-boxes` confirm it. Twin controls (FWD/AFT) must
  measure identically; when they do not, the detection is wrong, not the panel.
- **Strip heights must stay even** and the reduction an exact integer box
  average, or seams appear at the joins.

- **Do not re-render the diagram casually.** `src/diagram.png` is the frozen
  built image and `bundle.py` prefers it. Marker coordinates are percentages of
  its exact trim, so a re-render with a different content box moves every
  marker. `make` only re-bundles; `make images` re-renders and is a retargeting
  operation. If the trim does change, `label_map` in `config.json` changes with
  it — re-derive it with `make verify-labels`.

## Environment

- Memory is the constraint: a full 900 DPI page is ~470 MB. Work in strips.
  ImageMagick's pixel cache blows up on images this size; PIL per-strip is the
  path that works.
- `pdftoppm -x -y -W -H` renders a sub-region, which is how strips stay cheap.
- `build_images.py` and `inspect_components.py` need poppler (`pdftoppm`,
  `pdfinfo`) on PATH. `labels.py` and `bundle.py` do not — `labels.py` renders
  through `pypdfium2`, so label work and rebuilding both run without poppler.

## Checks to run after touching the pipeline

```
make && make test
```

Then confirm the removed elements (logo, both HUDs, both EFBs, aircraft, title
block) report zero pixels, and that the overhead panel, main panel, pedestal and
both side panels still report content.

If you touched the trainer UI and cannot run `make test` (it needs node), drive
`dist/787-cockpit-trainer.html` in a browser instead and check the same things
`test/smoke.js` asserts. Do not claim the suite passed when it did not run.

## Known rough edges

- Markers are stored as percentages of the image, so re-cropping the image
  shifts existing switch data. If the crop changes, migrate exported JSON.
- **A control layered over the viewport must be exempted from pointer capture.**
  `#vp`'s `pointerdown` calls `setPointerCapture`, which retargets the whole
  gesture — so a button inside `#vp` never receives its click and looks simply
  dead. The Back control shipped broken this way. `pointerdown` now returns
  early for anything inside `.back`; add the same exemption for any new overlay
  control, and test it with a real click.
- **Never identify a clicked marker from `e.target` in `pointerup`.** The
  viewport calls `setPointerCapture` on `pointerdown` to keep panning smooth,
  which retargets every later pointer event to the viewport itself, so
  `e.target.closest(".hs")` is always null on release. The marker's id is
  captured into `downId` on `pointerdown` instead. This shipped broken once:
  clicking a switch did nothing, and the smoke test missed it because it
  dispatched synthetic PointerEvents directly onto the marker, which bypasses
  capture. Drive the UI with real clicks (`page.click`) — a synthetic event
  test passes even when the feature is completely broken.
- Reference switches now live in `src/switches.json` and are inlined into the
  build as `SEED`; the old inline `DEMO` placeholders are gone. `boot()` merges
  seeds into an existing save by id, so a user who deletes a built-in switch
  gets it back on the next rebuild. Fixing that needs a record of deletions,
  which would change the stored format — do not add one casually.
- Transcribe FCOM content verbatim and say so when a source page is truncated.
  `press-indications` carries such a note: the EICAS message list ran past the
  bottom of the supplied screenshot.
- **Write nothing the FCOM does not say.** Summaries of "what the control does"
  were written here once and the user removed them: if the document does not
  state it, it does not belong in the data. Do not invent structure either —
  an `indications` section was manufactured for the outflow valve switches by
  splitting "(manual, illuminated amber)" and "AUTO extinguished" out of the
  `MAN` entry, and both belong inside `MAN` where the FCOM puts them.
- **Row colour matches the panel, not taste.** A label is coloured only when
  that legend is painted that colour on the diagram — `MAN` is amber at
  rgb(246,135,18), `AUTO` is white, so `AUTO` must not be tinted. Sample the
  artwork to decide rather than guessing; the default label colour is plain ink
  precisely so an uncoloured row cannot silently imply an annunciator colour.
- `norm()` in the template migrates a legacy free-text `description` into
  `summary` on load, but deliberately does not rewrite stored data until the
  user edits something. Old saves therefore keep the old field on disk.
- **Save stores what was typed, verbatim.** No `.trim()` anywhere on the way in,
  and no dropping of rows left empty — Save trimming labels and silently
  deleting a blank row was a real complaint. Removing a row is the Remove
  button's job. `.trim()` survives only where it feeds a *decision* (spotting a
  bullet marker, a blank line, the search term), never where it feeds storage
  or display.
- A coloured row draws no marker dot: the tinted label already carries the
  colour, and the dot just repeated it.
- The summary has its own bullet toggle, separate from the two sections'. A
  user unchecking "Bullet points" on a section and seeing the summary's bullets
  stay was a real confusion; every place bullets appear needs its own control.
  Summary bullets are lines starting `•` or `-`, so the intro line above a list
  is not swept into it.
- **`src/diagram.png` is RGBA: the paper around the flight deck is cleared** so
  the trainer shows the panels against a dark interior. `scripts/transparency.py`
  did it and is idempotent. A global "white becomes transparent" rule would
  punch holes through the display faces and legends, so the mask floods inward
  from the border — plus a size rule, because the band under the glareshield
  arch is enclosed by hardware yet still background. Measured on this diagram
  that band is 706,937 px and the largest genuine interior white is 2,044 px,
  so the 50,000 px threshold sits far outside both. Dimensions are unchanged,
  which is what keeps every marker and panel coordinate valid.
- **Markers and panel regions must out-rank the artwork in paint order.** Adding
  the structure layer meant giving `#img` a `z-index`, and a positive z-index
  beats `z-index:auto` regardless of DOM order — so every marker outline
  silently went behind the diagram. Nothing failed: the images are
  `pointer-events:none`, so hit testing still found the markers and every click
  test passed. Asserting a marker exists and is clickable does not prove it is
  visible. `test/smoke.js` now compares computed z-index against both image
  layers, which is the check that catches it.
- **The gaps between panels are a separate layer, not a change to the artwork.**
  `scripts/shell.py` writes `src/shell.png`, drawn under `diagram.png` at the
  same size, so no coordinate moves and the artwork stays re-derivable. It is a
  closing: it must join the overhead to the glareshield (92 px at the centre
  column) and the side panels to the main panel (19 px), while leaving the
  footwell between the side panels and the pedestal (902 px) open. Measure such
  gaps at the centre column — the widest clear band across the whole width said
  63 px for the first one and a radius sized from that fell short.
  Use the distance transform for the morphology, not a structuring element: a
  121 px disk over 34 megapixels takes minutes, the transform takes seconds.
- **Panel regions were measured, not guessed.** Connected-component labelling
  separates the overhead and nothing else: the glareshield, main panel, side
  panels and pedestal are one connected assembly in the artwork. The internal
  boundaries came from row/column ink profiles — the glareshield/main seam is
  the row of minimum ink coverage at y=2991, the main/lower seam at y=3931, and
  the side panels are the outer column runs in the band below. If the diagram is
  ever re-rendered, re-derive `src/panels.json` the same way.
- **The info sheet must never cover the control that was clicked.** `place()`
  tries all four sides and keeps whichever hides least of the marker, then
  `clear()` pans the diagram so the control sits in the strip beside the sheet.
  Measure those strips against `#vp`, not the window — panning a control under
  the index panel hides it just as effectively. The sheet is capped at 62vw so
  a strip always exists.
- `keep_seeds` currently resolves the right side panel to the same component as
  the main assembly at 150 DPI classification; that is harmless, but a different
  `bridge_px` may split them again.
