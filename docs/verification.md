# Verification — docxology-art

Run these checks in a clean, complete development checkout before rendering.

```bash
python3 -m pip install pyyaml
make check
python3 scripts/validate.py --hash
python3 -m unittest discover -s tests -v
python scripts/check_versioning.py --root .
python scripts/build_api_docs.py --check
python scripts/render_manuscript.py --root . --validate-only
python scripts/check_compliance.py --root .
```

| Surface | Verified by |
| --- | --- |
| Repository tests | `python3 -m unittest discover -s tests -v` |
| CI workflows | `.github/workflows/pages.yml`, `.github/workflows/tests.yml` |
| Manuscript sources | `python scripts/render_manuscript.py --root . --validate-only` (and render/check when applicable) |
| API docs freshness | `python scripts/build_api_docs.py --check` |
| Version consistency | `python scripts/check_versioning.py --root .` |
| Standard conformance | `python scripts/check_compliance.py --root .` |

For a fresh PDF and HTML, use the [isolated build](manuscript/README.md#render-and-validate).
The retained editions on disk describe the published archive.

## What this proves

The checks establish that the code tests pass in the documented environment,
that `docs/manuscript/` sources are complete and have no unresolved
placeholders, that `docs/api/index.md` matches the generated source index,
that the planned version `2026.12.30` agrees across package metadata,
top-level citation and changelog, and that all required docxology public-repository standard surfaces
exist. They do not independently validate scientific claims or external
services; repository-specific evidence and limitations live in `docs/` and the
manuscript.
