# Testing

Tests live under `tests/` and run with:

```bash
python3 -m unittest discover -s tests -v
```

CI configuration: `.github/workflows/pages.yml`, `.github/workflows/tests.yml`. The suite is deterministic and offline; tests use real
files or temporary fixtures and avoid mocking conformance-critical behavior.
The repository-standard checks in `../verification.md` accompany the domain
test suite.
