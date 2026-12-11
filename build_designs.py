#!/usr/bin/env python3
"""Validate HARP study-design metadata, build the four Parquet tables and render docs."""

from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
from pathlib import Path

from jsonschema import Draft202012Validator
import pyarrow as pa
import pyarrow.parquet as pq
import yaml

from harp import Archive
from harp_adapters.registry import COHORTS, LOCAL_COMPLETION_COHORTS

ROOT = Path(__file__).resolve().parent
from harp_adapters.resources import resource_path
REGISTER = resource_path("sources/study_designs")
PRIVATE_REGISTER = ROOT / "sources" / "study_designs_private"
REPO = "brain-body-cognition/harp-public"
REVISION = "v0.5.0"

SCHEMAS = {
    "study_designs": pa.schema([
        ("dataset", pa.large_string()),
        ("distribution", pa.large_string()),
        ("title", pa.large_string()),
        ("citation_keys", pa.large_string()),
        ("primary_doi", pa.large_string()),
        ("dataset_doi", pa.large_string()),
        ("source_url", pa.large_string()),
        ("setting", pa.large_string()),
        ("population", pa.large_string()),
        ("clinical_status", pa.large_string()),
        ("coverage_scope", pa.large_string()),
        ("selection_rule", pa.large_string()),
        ("reported_n", pa.large_string()),
        ("age_summary", pa.large_string()),
        ("posture", pa.large_string()),
        ("respiratory_sensor_family", pa.large_string()),
        ("sensor_placement", pa.large_string()),
        ("hardware_model", pa.large_string()),
        ("airflow_calibrated", pa.bool_()),
        ("co_modalities", pa.large_string()),
        ("mri_scanner", pa.large_string()),
        ("mri_field_strength_t", pa.float64()),
        ("mri_tr_s_summary", pa.large_string()),
        ("inclusion_exclusion", pa.large_string()),
        ("preprocessing_notes", pa.large_string()),
        ("source_locator", pa.large_string()),
        ("evidence_tier", pa.large_string()),
        ("details", pa.large_string()),
    ]),
    "condition_designs": pa.schema([
        ("dataset", pa.large_string()),
        ("condition", pa.large_string()),
        ("distribution", pa.large_string()),
        ("breathing_regime", pa.large_string()),
        ("task_domain", pa.large_string()),
        ("task_name", pa.large_string()),
        ("task_description", pa.large_string()),
        ("instructions", pa.large_string()),
        ("protocol_summary", pa.large_string()),
        ("co_modalities", pa.large_string()),
        ("mri_tr_s", pa.float64()),
        ("acquisition_params", pa.large_string()),
        ("source_locator", pa.large_string()),
        ("evidence_tier", pa.large_string()),
        ("details", pa.large_string()),
    ]),
    "field_definitions": pa.schema([
        ("dataset", pa.large_string()),
        ("target_table", pa.large_string()),
        ("json_container", pa.large_string()),
        ("field_name", pa.large_string()),
        ("long_name", pa.large_string()),
        ("description", pa.large_string()),
        ("units", pa.large_string()),
        ("levels_json", pa.large_string()),
        ("term_url", pa.large_string()),
        ("source_file", pa.large_string()),
        ("evidence_tier", pa.large_string()),
    ]),
    "study_evidence": pa.schema([
        ("dataset", pa.large_string()),
        ("scope", pa.large_string()),
        ("field", pa.large_string()),
        ("value", pa.large_string()),
        ("source_locator", pa.large_string()),
        ("evidence_tier", pa.large_string()),
        ("source_url_or_path", pa.large_string()),
    ]),
}


def _json_dumps(value) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def _unique(items, description: str) -> None:
    if len(set(items)) != len(items):
        raise ValueError(f"Repeated {description}")


def load_register(
    register_dir: Path = REGISTER,
    *,
    include_private: bool = False,
    private_dir: Path = PRIVATE_REGISTER,
) -> dict:
    """Load and schema-validate the structured study-design YAML files."""
    schema = json.loads((register_dir / "schema.json").read_text(encoding="utf-8"))
    studies_doc = yaml.safe_load((register_dir / "studies.yaml").read_text(encoding="utf-8"))
    conditions_doc = yaml.safe_load((register_dir / "conditions.yaml").read_text(encoding="utf-8"))
    fields_doc = yaml.safe_load((register_dir / "fields.yaml").read_text(encoding="utf-8"))

    versions = {
        studies_doc.get("schema_version"),
        conditions_doc.get("schema_version"),
        fields_doc.get("schema_version"),
    }
    if versions != {1}:
        raise ValueError(f"Inconsistent schema_version across YAML sources: {sorted(versions)}")

    document = {
        "schema_version": 1,
        "studies": list(studies_doc["studies"]),
        "conditions": list(conditions_doc["conditions"]),
        "fields": list(fields_doc["fields"]),
    }
    if include_private and private_dir.is_dir():
        for key, fname in (("studies", "studies.yaml"), ("conditions", "conditions.yaml"), ("fields", "fields.yaml")):
            p = private_dir / fname
            if p.is_file():
                extra_doc = yaml.safe_load(p.read_text(encoding="utf-8"))
                if extra_doc.get("schema_version") != 1:
                    raise ValueError(f"Unsupported schema_version in {p}")
                document[key].extend(extra_doc.get(key) or [])
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(document)
    return document


def validate_register(document: dict, db=None, *, canonical=False) -> dict:
    """Verify internal consistency and optional live archive coverage."""
    studies = document["studies"]
    conditions = document["conditions"]
    fields = document["fields"]

    _unique([s["dataset"] for s in studies], "dataset in studies.yaml")
    _unique([(c["dataset"], c["condition"]) for c in conditions], "(dataset, condition) in conditions.yaml")
    _unique(
        [(f["dataset"], f["target_table"], f["field_name"], f["source_file"]) for f in fields],
        "field key in fields.yaml",
    )

    study_by_ds = {s["dataset"]: s for s in studies}
    for s in studies:
        if s["coverage_scope"] == "filtered_subset" and not s["selection_rule"]:
            raise ValueError(f"{s['dataset']} has coverage_scope=filtered_subset without a selection_rule")
        if s["coverage_scope"] == "complete_eligible" and s["selection_rule"] is not None:
            raise ValueError(f"{s['dataset']} has coverage_scope=complete_eligible with a non-null selection_rule")
    local_ds = {s["dataset"] for s in studies if s["distribution"] == "local_completion"}
    if local_ds != LOCAL_COMPLETION_COHORTS:
        raise ValueError(f"local_completion datasets {sorted(local_ds)} do not match COHORTS {sorted(LOCAL_COMPLETION_COHORTS)}")

    cond_datasets = set()
    for c in conditions:
        ds = c["dataset"]
        if ds not in study_by_ds:
            raise ValueError(f"Condition references unknown dataset: {ds}")
        if c["distribution"] != study_by_ds[ds]["distribution"]:
            raise ValueError(f"Distribution mismatch for {ds}/{c['condition']}")
        cond_datasets.add(ds)

    missing_study_conds = set(study_by_ds) - cond_datasets
    if missing_study_conds:
        raise ValueError(f"Studies without any condition rows: {sorted(missing_study_conds)}")

    for f in fields:
        if f["dataset"] not in study_by_ds:
            raise ValueError(f"Field definition references unknown dataset: {f['dataset']}")

    from harp_adapters.citation_sources import read_source_bibliography
    bibliography, _ = read_source_bibliography()
    for s in studies:
        unknown_keys = set(s["citation_keys"]) - bibliography.keys()
        if unknown_keys:
            raise ValueError(f"{s['dataset']} references unknown bibliography keys: {sorted(unknown_keys)}")

    checked_live = 0
    if db is not None:
        dataset_col="dataset_id" if canonical else "dataset"
        observed_ds = {row[0] for row in db.execute(f"SELECT DISTINCT {dataset_col} FROM datasets").fetchall()}
        observed_pairs = {
            (row[0], row[1])
            for row in db.execute("SELECT DISTINCT r.dataset_id, c.condition_label FROM runs r JOIN conditions c USING(condition_id)" if canonical else "SELECT DISTINCT dataset, condition FROM runs").fetchall()
        }
        covered_pairs = {(c["dataset"], c["condition"]) for c in conditions}
        relevant_observed = {pair for pair in observed_pairs if pair[0] in study_by_ds}
        missing_pairs = relevant_observed - covered_pairs
        if missing_pairs:
            raise ValueError(f"Missing (dataset, condition) rows in conditions.yaml: {sorted(missing_pairs)[:10]}")
        public_ds = {s["dataset"] for s in studies if s["distribution"] == "public"}
        if observed_ds == public_ds:
            extra_public = {
                (c["dataset"], c["condition"])
                for c in conditions
                if c["distribution"] == "public"
            } - observed_pairs
            if extra_public:
                raise ValueError(f"Public conditions absent from live runs: {sorted(extra_public)[:10]}")
        checked_live = len(relevant_observed)

    return {
        "studies": len(studies),
        "public_studies": sum(1 for s in studies if s["distribution"] == "public"),
        "local_completion_studies": len(local_ds),
        "private_lab_studies": sum(1 for s in studies if s["distribution"] == "private_lab"),
        "conditions": len(conditions),
        "fields": len(fields),
        "checked_live_pairs": checked_live,
    }


def _rows_to_table(name: str, rows: list[dict]) -> pa.Table:
    schema = SCHEMAS[name]
    columns = {field.name: [row.get(field.name) for row in rows] for field in schema}
    return pa.table(columns, schema=schema)


def compile_tables(document: dict) -> dict[str, pa.Table]:
    """Compile the four deterministic Arrow tables from the validated register."""
    study_rows = []
    evidence_rows = []
    seen_ev = set()

    def add_ev(dataset, scope, field, value, locator, tier, url):
        key = (dataset, scope, field, locator)
        if key in seen_ev:
            return
        seen_ev.add(key)
        evidence_rows.append({
            "dataset": dataset,
            "scope": scope,
            "field": field,
            "value": str(value),
            "source_locator": locator,
            "evidence_tier": tier,
            "source_url_or_path": url,
        })

    study_urls = {}
    for s in sorted(document["studies"], key=lambda x: x["dataset"]):
        study_urls[s["dataset"]] = s["source_url"]
        study_rows.append({
            "dataset": s["dataset"],
            "distribution": s["distribution"],
            "title": s["title"],
            "citation_keys": ",".join(s["citation_keys"]) if s["citation_keys"] else None,
            "primary_doi": s["primary_doi"],
            "dataset_doi": s["dataset_doi"],
            "source_url": s["source_url"],
            "setting": s["setting"],
            "population": s["population"],
            "clinical_status": s["clinical_status"],
            "coverage_scope": s["coverage_scope"],
            "selection_rule": s["selection_rule"],
            "reported_n": s["reported_n"],
            "age_summary": s["age_summary"],
            "posture": s["posture"],
            "respiratory_sensor_family": ",".join(s["respiratory_sensor_family"]),
            "sensor_placement": s["sensor_placement"],
            "hardware_model": s["hardware_model"],
            "airflow_calibrated": bool(s["airflow_calibrated"]),
            "co_modalities": ",".join(s["co_modalities"]) if s["co_modalities"] else None,
            "mri_scanner": s["mri_scanner"],
            "mri_field_strength_t": float(s["mri_field_strength_t"]) if s["mri_field_strength_t"] is not None else None,
            "mri_tr_s_summary": s["mri_tr_s_summary"],
            "inclusion_exclusion": s["inclusion_exclusion"],
            "preprocessing_notes": s["preprocessing_notes"],
            "source_locator": s["source_locator"],
            "evidence_tier": s["evidence_tier"],
            "details": _json_dumps(s["details"]),
        })
        for item in s["evidence"]:
            add_ev(
                s["dataset"],
                item["scope"],
                item["field"],
                item["value"],
                item["source_locator"],
                item["evidence_tier"],
                item["source_url_or_path"],
            )

    condition_rows = []
    for c in sorted(document["conditions"], key=lambda x: (x["dataset"], x["condition"])):
        condition_rows.append({
            "dataset": c["dataset"],
            "condition": c["condition"],
            "distribution": c["distribution"],
            "breathing_regime": c["breathing_regime"],
            "task_domain": c["task_domain"],
            "task_name": c["task_name"],
            "task_description": c["task_description"],
            "instructions": c["instructions"],
            "protocol_summary": c["protocol_summary"],
            "co_modalities": ",".join(c["co_modalities"]) if c["co_modalities"] else None,
            "mri_tr_s": float(c["mri_tr_s"]) if c["mri_tr_s"] is not None else None,
            "acquisition_params": c["acquisition_params"],
            "source_locator": c["source_locator"],
            "evidence_tier": c["evidence_tier"],
            "details": _json_dumps(c["details"]),
        })
        scope = f"condition:{c['condition']}"
        url = study_urls[c["dataset"]]
        if c["instructions"]:
            add_ev(c["dataset"], scope, "instructions", c["instructions"][:240], c["source_locator"], c["evidence_tier"], url)
        if c["task_description"]:
            add_ev(c["dataset"], scope, "task_description", c["task_description"][:240], c["source_locator"], c["evidence_tier"], url)
        if c["mri_tr_s"] is not None:
            add_ev(c["dataset"], scope, "mri_tr_s", f"{c['mri_tr_s']} s", c["source_locator"], c["evidence_tier"], url)

    field_rows = []
    field_sources = {}
    for f in sorted(
        document["fields"],
        key=lambda x: (x["dataset"], x["target_table"], x["field_name"], x["source_file"]),
    ):
        field_rows.append({
            "dataset": f["dataset"],
            "target_table": f["target_table"],
            "json_container": f["json_container"],
            "field_name": f["field_name"],
            "long_name": f["long_name"],
            "description": f["description"],
            "units": f["units"],
            "levels_json": _json_dumps(f["levels"]) if f["levels"] else None,
            "term_url": f["term_url"],
            "source_file": f["source_file"],
            "evidence_tier": f["evidence_tier"],
        })
        field_sources.setdefault((f["dataset"], f["source_file"], f["evidence_tier"]), 0)
        field_sources[(f["dataset"], f["source_file"], f["evidence_tier"])] += 1

    for (ds, src, tier), count in sorted(field_sources.items()):
        add_ev(
            ds,
            "field_dictionary",
            "field_definitions",
            f"{count} variable definition(s) harvested from source dictionary",
            src,
            tier,
            src if src.startswith("http") else study_urls[ds],
        )

    evidence_rows.sort(key=lambda x: (x["dataset"], x["scope"], x["field"], x["source_locator"]))

    return {
        "study_designs": _rows_to_table("study_designs", study_rows),
        "condition_designs": _rows_to_table("condition_designs", condition_rows),
        "field_definitions": _rows_to_table("field_definitions", field_rows),
        "study_evidence": _rows_to_table("study_evidence", evidence_rows),
    }


def write_parquet(tables: dict[str, pa.Table], out_dir: Path) -> list[Path]:
    """Write the four Zstd-compressed Parquet tables atomically."""
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, table in tables.items():
        target = out_dir / f"{name}.parquet"
        tmp = out_dir / f".{name}.parquet.tmp"
        pq.write_table(table, tmp, compression="zstd")
        tmp.replace(target)
        written.append(target)
    return written


SENSOR_LABELS = {
    "respiratory_belt_unspecified": "respiratory belt",
    "respiratory_belt_pneumatic": "pneumatic belt",
    "respiratory_belt_strain": "strain belt",
    "respiratory_belt_inductance": "inductance belt",
    "respiratory_belt_piezo": "piezo belt",
    "respiratory_belt_force": "force belt",
    "respiratory_belt_rotary_encoder": "rotary-encoder belt",
    "nasal_oronasal_thermistor": "oronasal thermistor",
    "pneumotachograph_venturi": "Venturi pneumotachograph",
}


def _fmt_label(value: str | None) -> str:
    if not value:
        return "unreported"
    return value.replace("_", " ").replace("mri", "MRI").replace("icu", "ICU")


def _fmt_sensor(value: str) -> str:
    return SENSOR_LABELS.get(value, value.replace("_", " "))


def render_markdown(document: dict) -> str:
    """Render a concise UK-English reference page for HARP study-design metadata."""
    studies = sorted(document["studies"], key=lambda x: x["dataset"])
    regimes = {}
    for c in document["conditions"]:
        regimes.setdefault(c["dataset"], set()).add(c["breathing_regime"].replace("_", " "))

    lines = [
        "# HARP study designs",
        "",
        "HARP captures paper-level methods, condition protocols, variable dictionaries and field-level provenance in four Parquet tables compiled from [sources/study_designs/studies.yaml](../sources/study_designs/studies.yaml). "
        "Genuinely unreported details remain null, and verbatim task instructions are stored only where the source study published them directly.",
        "",
        "## Design tables in DuckDB",
        "",
        "| Table | One row per | Primary join key |",
        "|---|---|---|",
        "| `study_designs` | source study, with posture, sensors, hardware, MRI parameters and eligibility notes | `dataset` |",
        "| `condition_designs` | observed `(dataset, condition)` pair, with breathing regime, task domain and protocol summary | `(dataset, condition)` |",
        "| `field_definitions` | documented source variable from BIDS sidecars and dataset codebooks | `(dataset, field_name)` |",
        "| `study_evidence` | field-level provenance assertion linking a recorded value to its source locator and evidence tier | `(dataset, scope, field)` |",
        "",
        "When the four design Parquet files are present in a hosted or local edition, `Archive` and `Archive.connect_remote` expose them automatically in DuckDB.",
        "",
        "```sql",
        "SELECT r.dataset, s.posture, s.respiratory_sensor_family, c.breathing_regime, count(*) AS runs",
        "FROM runs r",
        "JOIN study_designs s USING (dataset)",
        "JOIN condition_designs c USING (dataset, condition)",
        "WHERE c.breathing_regime = 'spontaneous'",
        "  AND s.co_modalities LIKE '%fmri%'",
        "GROUP BY ALL",
        "ORDER BY runs DESC;",
        "```",
        "",
        "To build the four Parquet files locally for an existing download, run `uv run python build_designs.py --out data/harp/parquet`.",
        "",
    ]

    sections = [
        (
            "## Hosted public cohorts",
            "public",
            "These redistributable studies ship in HARP Public on Hugging Face.",
        ),
        (
            "## Local-completion cohorts",
            "local_completion",
            "These cohorts are harmonised locally with `complete_harp.py` once you obtain the original data under their upstream terms.",
        ),
    ]
    if any(s["distribution"] == "private_lab" for s in studies):
        sections.append((
            "## Private laboratory cohorts",
            "private_lab",
            "Unpublished laboratory cohorts kept strictly in private local or institutional complete editions until cleared for open release.",
        ))
    for heading, dist_key, intro in sections:
        lines.extend([
            heading,
            "",
            intro,
            "",
            "| Dataset | Coverage | Setting | Posture | Sensors | Calibrated flow | Breathing regimes | Evidence tier |",
            "|---|---|---|---|---|---|---|---|",
        ])
        for s in studies:
            if s["distribution"] != dist_key:
                continue
            cov = "subset" if s["coverage_scope"] == "filtered_subset" else "complete"
            sensors = ", ".join(_fmt_sensor(x) for x in s["respiratory_sensor_family"])
            cal = "Yes" if s["airflow_calibrated"] else "No"
            reg_str = ", ".join(sorted(regimes[s["dataset"]]))
            lines.append(
                f"| `{s['dataset']}` | {cov} | {_fmt_label(s['setting'])} | {_fmt_label(s['posture'])} | "
                f"{sensors} | {cal} | {reg_str} | `{s['evidence_tier']}` |"
            )
        lines.append("")

    lines.extend([
        "## Evidence tiers",
        "",
        "- `primary_fulltext`. Verified directly from the published primary article or data descriptor Methods and Data Records.",
        "- `bids_sidecar`. Harvested directly from official BIDS JSON sidecars and dataset README files.",
        "- `source_documentation`. Verified from PhysioNet, Zenodo, Figshare, Borealis or repository metadata pages and EDF headers.",
        "- `adapter_observed`. Observed directly from source file structure and channel headers during harmonisation.",
        "",
        "Full column definitions for all four tables appear in the [schema dictionary](schema-dictionary.md).",
        "",
    ])
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Skip live archive coverage check")
    parser.add_argument("--edition", type=Path, metavar="DIR", help="Check coverage against a local HARP edition")
    parser.add_argument("--repo-id", default=REPO, help="Hugging Face dataset repo for live coverage check")
    parser.add_argument("--revision", default=REVISION, help="Hugging Face revision for live coverage check")
    parser.add_argument("--out", type=Path, metavar="DIR", help="Directory to write the four Parquet tables")
    parser.add_argument("--render", type=Path, metavar="PATH", help="Write the rendered Markdown overview")
    parser.add_argument("--include-private", action="store_true", help="Merge private laboratory metadata from sources/study_designs_private/")
    args = parser.parse_args()

    document = load_register(include_private=args.include_private)
    if args.offline:
        connection = nullcontext()
    elif args.edition:
        connection = Archive(args.edition)
    else:
        parser.error("Provide a canonical --edition or --offline; historical releases are source staging, not live HaRD archives")

    with connection as archive:
        summary = validate_register(document, None if archive is None else archive.db,canonical=archive is not None)

    tables = compile_tables(document)
    if args.out:
        write_parquet(tables, args.out)
    if args.render:
        args.render.write_text(render_markdown(document), encoding="utf-8")

    counts = ", ".join(f"{name}={table.num_rows}" for name, table in tables.items())
    print(
        f"Validated {summary['studies']} studies "
        f"({summary['public_studies']} public, {summary['local_completion_studies']} local completion, "
        f"{summary['private_lab_studies']} private lab), "
        f"checked {summary['checked_live_pairs']} live (dataset, condition) pairs; "
        f"compiled {counts}"
    )


if __name__ == "__main__":
    main()
