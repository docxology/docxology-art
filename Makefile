PYTHON ?= python3
WORKERS ?= 3
RESOLVE_INTERVAL ?= 1
FETCH_INTERVAL ?= 1
ANALYSIS_DEPS ?= --with numpy --with scikit-learn --with pillow

.PHONY: all sync resolve fetch analyze site check test serve clean-partials

all: sync resolve fetch site analyze check

sync:
	$(PYTHON) scripts/sync_artworks.py

resolve:
	$(PYTHON) scripts/resolve_flickr_downloads.py --min-interval $(RESOLVE_INTERVAL)

fetch:
	$(PYTHON) scripts/fetch_images.py \
		--resolved data/flickr-downloads.json \
		--thumb-mode local \
		--workers $(WORKERS) \
		--min-interval $(FETCH_INTERVAL) \
		--upgrade

analyze:
	uv run $(ANALYSIS_DEPS) python3 scripts/analyze_images.py

site:
	$(PYTHON) scripts/build_site.py

check:
	$(PYTHON) scripts/validate.py

test:
	$(PYTHON) -m unittest discover -s tests -v

serve:
	$(PYTHON) scripts/serve.py

clean-partials:
	find . -name '*.part' -delete
