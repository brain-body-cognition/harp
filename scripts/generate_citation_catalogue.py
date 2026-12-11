"""Regenerate the human-readable HARP reference list from shared HaRD metadata."""
from collections import defaultdict
from pathlib import Path
import argparse
import duckdb
import hard_data
from hard_data.sources import stable_id
from harp_adapters.citation_sources import read_source_bibliography, add_citation_metadata


def render_catalogue_references():
    bibliography, registry = read_source_bibliography()
    rows = defaultdict(list)
    origins, sources = {}, {}
    def uid(kind, *parts):
        return stable_id(kind, *parts, separator="-")
    def register_source(source_type, locator, dataset_id=None, publication_id=None, access="public"):
        sid = uid("source", source_type, locator, dataset_id, publication_id)
        sources[sid] = dict(source_id=sid,source_type=source_type,url=locator,dataset_id=dataset_id,
                            publication_id=publication_id,access=access)
        return sid
    for dataset, item in registry.items():
        sid = register_source("dataset", item["url"], dataset_id=dataset)
        origins[dataset] = sid
        rows["datasets"].append(dict(dataset_id=dataset,name=dataset))
        rows["dataset_versions"].append(dict(dataset_version_id="catalogue-"+dataset,dataset_id=dataset,source_id=sid))
        rows["dataset_aliases"].append(dict(dataset_id=dataset,archive_name="harp",source_namespace=dataset,source_id=sid))
    # Two verified source papers are already directly identified by the
    # study-design registry; keep these separate from required dataset cites.
    study_ids = []
    for dataset, key in {"wearable":"alsagri2026wearablepaper","ds005418":"rovai2024cvrmap"}.items():
        study = "catalogue-primary-" + dataset
        paper = bibliography[key]
        pub = uid("publication", paper["DOI"].lower())
        rows["studies"].append(dict(study_id=study,title=paper["title"]))
        rows["publications"].append(dict(publication_id=pub,doi=paper["DOI"].lower()))
        sid = register_source("publication",paper["URL"],publication_id=pub)
        rows["study_sources"].append(dict(study_id=study,source_id=sid,relation="primary_publication"))
        study_ids.append(study)
    add_citation_metadata(rows,origins,register_source,uid)
    rows["sources"]=list(sources.values())
    with duckdb.connect() as con:
        for name, items in rows.items():
            con.register(name,hard_data.table(name,items))
        refs=hard_data.citations(con,*registry,study_id=study_ids)
        if len(refs) != len(bibliography):
            raise ValueError("Citation catalogue did not preserve every source reference")
        return hard_data.cite(con,*registry,study_id=study_ids,format="apa")


def replace_references(path, rendered):
    original=path.read_text(encoding="utf8")
    start=original.index("## References")
    end=original.find("\n## ",start+5)
    suffix=original[end:] if end!=-1 else ""
    path.write_text(original[:start]+"## References\n\n"+rendered.strip()+"\n"+suffix,encoding="utf8")


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths",nargs="*",type=Path,default=[Path("CITATIONS.md"),Path("docs/source-citations.md")])
    args=parser.parse_args()
    rendered=render_catalogue_references()
    for path in args.paths:
        replace_references(path,rendered)
