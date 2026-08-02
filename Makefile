.PHONY: all images html test inspect labels verify-labels verify-boxes transparency shell clean distclean

all: html

html:              ## bundle the single-file trainer into dist/
	python3 scripts/bundle.py

images:            ## re-render the diagram from the PDF (slow: ~2-4 min)
	python3 scripts/build_images.py

test: html         ## drive the built file in headless Chrome
	npm test

inspect:           ## list artwork components, for retargeting to another diagram
	python3 scripts/inspect_components.py

labels:            ## extract the diagram's printed labels, with coordinates
	python3 scripts/labels.py

verify-labels:     ## re-derive the PDF->image offsets and check config.json
	python3 scripts/labels.py --verify

verify-boxes:      ## check each marker box still frames its control
	python3 scripts/measure.py --check

transparency:      ## clear the paper around the flight deck (already applied)
	python3 scripts/transparency.py --write

shell:             ## rebuild the structure between the panels
	python3 scripts/shell.py --write

clean:             ## drop intermediates but keep the cached renders
	rm -f build/clean*.png build/trainer.png

distclean:         ## drop everything generated, including cached renders
	rm -rf build dist
