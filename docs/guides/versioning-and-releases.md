# Versioning and releases

Development uses calendar versions. The current draft, `2026.12.30`, is
unreleased. Its version appears in the package manifest, the manuscript,
CodeMeta, the top-level citation, Zenodo draft metadata and the planned
changelog entry. It has no version DOI.

The original [dataset](https://zenodo.org/records/25024930) was published
on 2026-12-09. Its [citation](https://github.com/docxology/docxology-art/blob/509cc3cd255efbae22ea573c4cb4e2bbb7456a12/CITATION.cff),
[Zenodo metadata](https://github.com/docxology/docxology-art/blob/509cc3cd255efbae22ea573c4cb4e2bbb7456a12/.zenodo.json) and
[configuration](https://github.com/docxology/docxology-art/blob/509cc3cd255efbae22ea573c4cb4e2bbb7456a12/docs/manuscript/config.yaml) match the `v1.0.0`
tag. The [later configuration](https://github.com/docxology/docxology-art/blob/ca8dfad7bb1eb91d0d2255c4dfbea9d2fc2bf543/docs/manuscript/config.yaml)
also includes the 2026-12-26 documentation changes. Cite the dataset using
its concept DOI. Cite a correction draft by commit.

The release builder targets the original deposit. It rejects development
metadata by design. Use the tagged sources for historical reconstruction
and the [manuscript workflow](../manuscript/README.md) for draft renders.
Creating a new release requires a separately reviewed version, reserved
identifier, builder and publication preflight.

Before release: run the checks in [../verification.md](../verification.md), add
or update release notes under `docs/releases/`, and tag only with maintainer
authorization. Never move or delete tags or minted DOIs.
