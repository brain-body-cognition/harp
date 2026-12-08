# Rights and access

HARP is a harmonised archive format with adapters for respiratory physiology
studies. Datasets whose licences allow redistribution are published ready to
query on Hugging Face at `brain-body-cognition/harp-public`. Each one keeps
its source licence and citation, listed in [CITATIONS.md](../CITATIONS.md).
HARP's own code and documentation are MIT licensed.

## What the public release includes

A dataset is included when its source licence grants redistribution of every
file HARP copies. Download availability alone is not treated as a grant. The
included licences are CC0 1.0, ODC PDDL 1.0, CC BY 4.0 and ODC-By 1.0.

`SELECT dataset, version, licence FROM datasets` lists the datasets in any
installed release, and `SELECT * FROM _harp_release` gives its totals.

## Datasets with restricted terms

Cohorts under data-use agreements, non-commercial terms, ShareAlike terms or
custom terms that withhold redistribution are left out of the hosted release.
Researchers who hold one of these cohorts can harmonise their own copy with
HARP's adapters and `complete_harp.py`, as described in
[local completion](local-completion.md). The source agreement continues to
govern that copy and anything derived from it.

## Participant age

HARP is an adult archive. Records that source data identify as belonging to
participants younger than 18 are excluded. Each age keeps its source, and ages
missing from source records stay missing.

## Cohort coverage

Bounded studies and population neuroimaging cohorts include every eligible
adult recording that carries a respiratory signal. Large hospital and clinical
repositories contribute reproducible subsets selected for specific sensor
pairings and physiological regimes so no single monitor setup dominates the
archive. Each dataset's scope (`complete_eligible` or `filtered_subset`) and
exact filter rule are recorded in `study_designs.coverage_scope` and
`study_designs.selection_rule`.

## Source conditions

BIDMC contains modified PhysioNet data. Its notice in `data/notices/bidmc.txt`
applies alongside ODC-By 1.0. Dataset-specific corrections are tracked in the
[errata register](errata.md) and summarised in
[source citations](source-citations.md).
