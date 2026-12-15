# oenology-corpus

An open knowledge base on oenology, from grape reception to bottling: a registry of sources, the full text of openly licensed documents, and single facts extracted from them, each pointing to the exact passage it comes from.

Design in `docs/superpowers/specs/`. Work happens on `develop`; `main` is updated after review.

## Status

- Phase 0 (census of open sources): closed. See `docs/census.md`.
- Phase 1 (collection of full texts): closed, awaiting review. The corpus holds 1,564 documents, 10,961,344 words, 69.5 MB: 345 from OENO One and 1,219 from the Europe PMC open access subset. Per-source numbers, exclusions and choices are in `docs/collection.md`; the spot checks are in `docs/collection-checks.md`.
- Phase 2 (extraction of cited facts): not started.

IVES Technical Reviews is on hold (relevance criterion under review). Fermentation and Beverages (MDPI) are in the registry as references only: no machine-readable full text channel was found.

## Layout

- `sources/registry.jsonl`: every document considered, with licence, licence evidence and whether its text is in the corpus.
- `corpus/<collection>/part-*.jsonl`: full texts, one document per line.
- `sources/excluded.jsonl`: documents left out, with the reason.
- `sources/license-mismatches.jsonl`: cases where the licence in the document and the one declared by the API differ; the document wins.
- `sources/dropped.json`: documents removed by hand, with the reason.

## Rebuilding

`raw/` (downloaded files and fetch state) is not versioned; it is what the build reads. With `raw/` in place:

```
uv run python -m oenocorpus.collect build
uv run python -m oenocorpus.collect report
```

The build is deterministic: the same `raw/` gives the same registry, corpus and report.

## Publication guard

`scripts/guard.sh` runs before every commit and push. If it stops on a false positive inside the text of an article, do not bypass it: for a gitleaks finding add its fingerprint to `.gitleaksignore`; for any other pattern remove the document through `sources/dropped.json` and rebuild.

Nothing enters the corpus without a verified open licence. Each document keeps its own licence, recorded with it.

Code is MIT (`LICENSE`); data is CC BY 4.0 (`LICENSE-DATA`).
