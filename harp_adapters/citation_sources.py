"""Import HARP's source-backed bibliographic metadata into shared HaRD relations.

The static CSL source is a lossless structured conversion of the verified
constituent bibliography. It is an input to compilation, never a reader-side
citation registry or formatter.
"""
import collections
import json
from harp_adapters.resources import resource_path
from hard_data.sources import canonical_json


def read_source_bibliography():
    records = json.loads(resource_path("sources/bibliography.csl.json").read_text(encoding="utf8"))
    registry = json.loads(resource_path("sources/dataset_citations.json").read_text(encoding="utf8"))
    by_id = {r["id"]: r for r in records}
    if len(by_id) != len(records):
        raise ValueError("Duplicate source bibliography identifiers")
    missing = {key for item in registry.values() for key in item["references"]} - by_id.keys()
    if missing:
        raise ValueError(f"Missing citation source identifiers: {sorted(missing)}")
    return by_id, registry


def add_citation_metadata(rows, origin_ids, register_source, uid):
    """Enrich existing primary works and explicitly link the required references.

    DOI-bearing works reuse existing publication IDs. Citation selections are
    exact per dataset-version source and direct per study; the shared reader
    needs no HARP-specific lookup table or rendered citation strings.
    """
    bibliography, registry = read_source_bibliography()
    publications = {r["publication_id"]: r for r in rows["publications"]}
    by_doi = {r["doi"].lower(): r["publication_id"] for r in rows["publications"] if r.get("doi")}
    by_source = {source_id: dataset for dataset, source_id in origin_ids.items()}
    studies = collections.defaultdict(set)
    for link in rows["study_sources"]:
        if link["relation"] == "dataset" and link["source_id"] in by_source:
            studies[by_source[link["source_id"]]].add(link["study_id"])
    study_links = {(r["study_id"], r["source_id"], r["relation"]) for r in rows["study_sources"]}
    def record_publication(key):
        item = dict(bibliography[key])
        doi = item.get("DOI")
        canonical_doi = doi.lower() if doi else None
        locator = item.get("URL") or ("https://doi.org/" + doi if doi else None)
        if not locator:
            raise ValueError(f"Citation source has no locator: {key}")
        publication_id = by_doi.get(canonical_doi) if canonical_doi else None
        if publication_id is None:
            publication_id = (uid("publication", canonical_doi) if canonical_doi else
                              uid("publication", locator, item.get("version")))
        item["id"] = publication_id
        parts = item.get("issued", {}).get("date-parts", [])
        year = parts[0][0] if parts and parts[0] else None
        publication = publications.get(publication_id)
        if publication is None:
            publication = {"publication_id": publication_id}
            rows["publications"].append(publication)
            publications[publication_id] = publication
        citation = canonical_json(item)
        existing = publication.get("citation")
        if existing and existing != citation:
            raise ValueError(f"Conflicting source bibliography for {publication_id}")
        publication.update(title=item.get("title"), doi=canonical_doi, url=locator,
                           publication_year=int(year) if year is not None else None, citation=citation)
        if canonical_doi:
            by_doi[canonical_doi] = publication_id
        return publication_id, locator

    # Study-design primary works may be documented independently of the
    # dataset's original required-citation list. Enrich those existing works
    # without expanding the dataset's citation selection or changing links.
    for key, item in bibliography.items():
        if item.get("DOI", "").lower() in by_doi:
            record_publication(key)

    for dataset, dataset_source_id in sorted(origin_ids.items()):
        entry = registry.get(dataset)
        if entry is None:
            # Custom source adapters can supply a locator without unverified
            # bibliographic assertions; do not fabricate metadata.
            continue
        for key in entry["references"]:
            publication_id, locator = record_publication(key)
            source_id = register_source("publication", locator, publication_id=publication_id, access="public")
            rows["source_links"].append(dict(from_source_id=dataset_source_id,to_source_id=source_id,relation="References"))
            for study_id in sorted(studies.get(dataset, ())):
                link_key = (study_id, source_id, "References")
                if link_key not in study_links:
                    rows["study_sources"].append(dict(study_id=study_id,source_id=source_id,relation="References"))
                    study_links.add(link_key)
