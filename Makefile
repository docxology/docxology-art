PYTHON ?= python3
WORKERS ?= 8

.PHONY: all sync fetch site check test serve clean-partials

all: sync fetch site check

sync:
	$(PYTHON) scripts/sync_artworks.py

fetch:
	$(PYTHON) scripts/fetch_images.py --workers $(WORKERS)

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
