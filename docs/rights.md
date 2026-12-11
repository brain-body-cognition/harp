# Rights and access

HARP harmonises respiratory physiology studies collected by their original research teams. Every source retains its own licence and citation. HARP code and documentation are MIT licensed.

The [published historical v0.6 dataset](https://huggingface.co/datasets/brain-body-cognition/harp-public/tree/429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4) is redistributable under its constituent source terms. Use the matching historical reader; canonical editions retain the same source rights and identify the data revision in their manifest.

## What the hosted archive includes

A source is included when its licence grants redistribution of the files HARP copies and its terms are compatible with the release's distribution policy. Download availability alone is not a grant. Included source licences have been CC0 1.0, ODC PDDL 1.0, CC BY 4.0 and ODC-By 1.0. The exact source terms and citations are accessible from the archive and [CITATIONS.md](../CITATIONS.md).

For a canonical edition, inspect the source and version catalogue:

```sql
SELECT d.dataset_id, v.version, s.licence, s.url
FROM datasets d
JOIN dataset_versions v USING (dataset_id)
JOIN sources s USING (source_id)
ORDER BY d.dataset_id;
```

The `releases` relation identifies the edition. The [errata register](errata.md) describes release-specific corrections and coverage.

## Other sources

Some source agreements do not permit redistribution; others have additional licensing conditions or do not provide clear redistribution permission. They are not included in the hosted distribution. Researchers who obtain their own original copies in compliance with those terms can use [HARP's local adapters](local-completion.md). The original terms continue to govern their copy and derived data.

## Participant age and study scope

HARP focuses on adult respiratory recordings. Source-identified minors are excluded. Missing ages remain missing. Bounded studies and neuroimaging cohorts aim to include eligible adult recordings with respiratory signals; large clinical collections may instead contribute reproducible subsets chosen for sensor combinations and physiological regimes. Consult the [study designs](study-designs.md) for the source-specific selection rules.

## Source notices

BIDMC contains modified PhysioNet data. Its source notice applies alongside ODC-By 1.0. Retain source notices and attribution when redistributing eligible material. The source-specific citations, documented corrections and coverage are available through [CITATIONS.md](../CITATIONS.md) and the [errata register](errata.md).
