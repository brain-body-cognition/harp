#!/usr/bin/env python3
"""Add directly obtained cohorts to a downloaded HARP edition as a separate expanded archive.

`--plan` lists every supported cohort with its upstream source, access terms
and expected local layout. A completion run stages the selected cohorts from
their original files, hardlinks the unchanged base edition into a new output
directory, merges the relational tables and verifies keys, links and time
bounds. The downloaded base edition is left untouched.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import traceback
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.parquet as pq

from catalogue import DESIGN_TABLES
from channel_layout import layout
from event_tables import DERIVED_EVENT_TABLES
from harp_adapters.registry import COHORTS, load_adapter

TABLES = ("datasets", "participants", "sessions", "runs", "channels", "sensor_qc", "events", "breaths", "trials")
GENERATED = {"parquet", "resp_archive.duckdb", "manifest.json", "completion-report.json"}
TRIAL_COLUMNS = dict(
    dataset="VARCHAR", run_id="VARCHAR", trial_number="BIGINT", trial_type="VARCHAR", onset_s="DOUBLE",
    duration_s="DOUBLE", response_time_s="DOUBLE", response_accuracy="VARCHAR", details="VARCHAR",
    block_number="BIGINT", trial_source="VARCHAR",
)
EMPTY_SCHEMAS = dict(
    participants=dict(participant_id="VARCHAR", dataset="VARCHAR", source_person="VARCHAR"),
    sessions=dict(session_id="VARCHAR", participant_id="VARCHAR", session_basis="VARCHAR"),
    events=dict(run_id="VARCHAR", event_number="BIGINT", kind="VARCHAR", onset_s="DOUBLE", duration_s="DOUBLE", time_reference_id="VARCHAR"),
    breaths=dict(run_id="VARCHAR", breath_number="BIGINT", start_s="DOUBLE", end_s="DOUBLE", duration_s="DOUBLE", time_reference_id="VARCHAR"),
    trials=TRIAL_COLUMNS,
)
PRIMARY_KEYS = dict(
    datasets="dataset",
    participants="participant_id",
    sessions="session_id",
    runs="run_id",
    sensor_qc="run_id",
    channels="(run_id, clock_id, channel)",
    events="(run_id, event_number)",
    breaths="(run_id, breath_number)",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_custom_adapter(path: Path) -> None:
    """Register a lab adapter file that defines `COHORT` (a `Cohort`) and `stage`."""
    spec = importlib.util.spec_from_file_location(path.stem, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = module
    spec.loader.exec_module(module)
    cohort = module.COHORT
    if cohort.name in COHORTS:
        raise ValueError(f"Adapter {path} reuses the dataset name {cohort.name!r}")
    COHORTS[cohort.name] = cohort.__class__(**{**cohort.__dict__, "module": path.stem})


def print_plan() -> None:
    for cohort in COHORTS.values():
        print(f"{cohort.name}  {cohort.title}")
        print(f"    source  {cohort.upstream}")
        print(f"    access  {cohort.access}")
        print(f"    layout  {cohort.layout}")


def stage_cohorts(sources: dict[str, Path], stage_root: Path, workers: int) -> dict:
    """Run each adapter into its own staging folder and record the outcome."""
    outcomes = {}
    for name, source_dir in sources.items():
        cohort = COHORTS[name]
        stage_dir = stage_root / name
        stage_dir.mkdir(parents=True)
        outcome = dict(adapter=cohort.module, upstream=cohort.upstream, access=cohort.access, source_dir=str(source_dir))
        try:
            if not source_dir.is_dir():
                raise FileNotFoundError(f"Source directory {source_dir} does not exist")
            run_ids = load_adapter(name)(source_dir, stage_dir, workers)
            if not run_ids:
                raise FileNotFoundError(f"No recordings matched the expected layout under {source_dir}")
            outcome.update(status="staged", records=len(run_ids))
        except Exception as error:
            if isinstance(error, ModuleNotFoundError):
                action = (
                    f"Missing Python dependency ({error.name}). "
                    "Install conversion dependencies with 'uv sync' or 'python -m pip install \".[complete]\"'"
                )
            else:
                action = f"Check the source files against the expected layout: {cohort.layout}"
            outcome.update(
                status="failed",
                error=f"{type(error).__name__}: {error}",
                traceback=traceback.format_exc(limit=4),
                next_action=action,
            )
        outcomes[name] = outcome
    return outcomes


def link_base(base: Path, archive: Path, replaced: set[str]) -> None:
    """Hardlink every base file except generated tables and folders of re-staged datasets.

    A base edition on another filesystem is copied, because hardlinks cannot cross devices.
    """
    place = os.link if os.stat(base).st_dev == os.stat(archive).st_dev else shutil.copy2
    for path in sorted(base.rglob("*")):
        rel = path.relative_to(base)
        if not path.is_file() or rel.parts[0] in GENERATED:
            continue
        if rel.parts[0] in ("waveforms", "supplementary") and len(rel.parts) > 2 and rel.parts[1] in replaced:
            continue
        (archive / rel).parent.mkdir(parents=True, exist_ok=True)
        place(path, archive / rel)


def collect_staged(stage_root: Path, archive: Path, names: list[str]) -> dict:
    """Read staged records, link their waveforms into the archive and lay them out as BIDS paths."""
    frames = {"runs": [], "sensor_qc": [], "channels": [], "participants": {}, "sessions": {}}
    traces_path=archive / "source-traces.json"
    source_traces=json.loads(traces_path.read_text()) if traces_path.is_file() else {}
    source_traces={rid: trace for rid,trace in source_traces.items() if trace.get("dataset_id") not in names}
    tables = {
        "breaths": [],
        "events": [],
        "trials": [],
        "resp_events": [],
        "sensor_events": [],
        "trials_extra": {},
    }
    for name in names:
        # Dataset-level supplementary tables are separate from per-record data.
        for path in sorted((stage_root / name).glob("*.parquet")):
            target = archive / "supplementary" / name / path.name
            target.parent.mkdir(parents=True, exist_ok=True)
            os.link(path, target)
        for record_path in sorted((stage_root / name).glob("*/record.json")):
            folder = record_path.parent
            record = json.loads(record_path.read_text())
            frames["runs"].append(record["run"])
            if record.get("source_trace"):
                source_traces[record["run"]["run_id"]] = {**record["source_trace"],"dataset_id":name}
            frames["sensor_qc"].append(record["sensor_qc"])
            frames["channels"].extend(record["channels"])
            if record["participant"]:
                frames["participants"][record["participant"]["participant_id"]] = record["participant"]
            if record["session"]:
                frames["sessions"][record["session"]["session_id"]] = record["session"]
            waveforms = {c["waveform"] for c in record["channels"]}
            for path in folder.iterdir():
                if path.name in (
                    "breaths.parquet",
                    "events.parquet",
                    "trials.parquet",
                    "resp_events.parquet",
                    "sensor_events.parquet",
                ):
                    tables[path.stem].append(str(path))
                    continue
                if path.name == "trials_extra.parquet":
                    tables["trials_extra"].setdefault(name, []).append(str(path))
                    continue
                rel = next((w for w in waveforms if Path(w).name == path.name), None)
                target = archive / (rel or f"supplementary/{name}/{folder.name}/{path.name}")
                if path.name != "record.json":
                    target.parent.mkdir(parents=True, exist_ok=True)
                    os.link(path, target)
    frames["participants"] = list(frames["participants"].values())
    frames["sessions"] = list(frames["sessions"].values())
    layout(archive, frames)
    if source_traces:
        traces_path.unlink(missing_ok=True)  # never rewrite the base stage hardlink
        traces_path.write_text(json.dumps(source_traces,indent=2)+"\n")
    elif traces_path.exists():
        traces_path.unlink()  # replaced cohorts may no longer have source traces
    return {**frames, **tables}


def tidy(frame: pd.DataFrame) -> pd.DataFrame:
    """Store mixed-type JSON columns as text so Parquet receives one type per column."""
    for column in frame.columns:
        values = frame[column].dropna()
        if frame[column].dtype == "object" and len({type(v) for v in values}) > 1:
            frame[column] = frame[column].astype("string")
    return frame


def merge_table(db, name: str, base: Path | None, new_files: list[str], keep: str) -> None:
    """Union the kept base rows with new rows by column name in one DuckDB table."""
    parts = []
    if base is not None:
        base_path = base / "parquet" / f"{name}.parquet"
        if base_path.exists():
            parts.append(f"SELECT * FROM read_parquet('{base_path}') WHERE {keep}")
    if new_files:
        listed = ", ".join(f"'{path}'" for path in new_files)
        parts.append(f"SELECT * FROM read_parquet([{listed}], union_by_name = true)")
    if not parts:
        schema = EMPTY_SCHEMAS[name]
        columns = ", ".join(f"NULL::{kind} AS {column}" for column, kind in schema.items())
        parts.append(f"SELECT {columns} WHERE false")
    elif name == "trials" and base is None:
        # Ensure standalone builds include every canonical trials column.
        columns = ", ".join(f"NULL::{kind} AS {column}" for column, kind in TRIAL_COLUMNS.items())
        parts.insert(0, f"SELECT {columns} WHERE false")
    db.execute(f"CREATE TABLE {name} AS " + " UNION ALL BY NAME ".join(parts))


def write_tables(db, base: Path | None, archive: Path, staged: dict, datasets: list[dict], replaced: set[str]) -> None:
    work = archive / ".incoming"
    work.mkdir()
    new_files = {}
    for name in ("datasets", "participants", "sessions", "runs", "channels", "sensor_qc"):
        rows = datasets if name == "datasets" else staged[name]
        if rows:
            path = work / f"{name}.parquet"
            tidy(pd.DataFrame(rows)).to_parquet(path, index=False)
            new_files[name] = [str(path)]
    for name in ("breaths", "events", "trials"):
        new_files[name] = staged[name]
    for name in DERIVED_EVENT_TABLES:
        new_files[name] = staged.get(name, [])
    dropped = ", ".join(f"'{d}'" for d in sorted(replaced)) or "NULL"
    if base is not None:
        old_runs = f"(SELECT run_id FROM read_parquet('{base / 'parquet/runs.parquet'}') WHERE dataset IN ({dropped}))"
        keep = dict(
            datasets=f"dataset NOT IN ({dropped})",
            participants=f"dataset NOT IN ({dropped})",
            runs=f"dataset NOT IN ({dropped})",
            sessions=f"session_id NOT IN (SELECT session_id FROM read_parquet('{base / 'parquet/runs.parquet'}') "
            f"WHERE dataset IN ({dropped}) AND session_id IS NOT NULL)",
        )
    else:
        old_runs = "(SELECT NULL::VARCHAR)"
        keep = {}
    for name in TABLES:
        merge_table(db, name, base, new_files.get(name, []), keep.get(name, f"run_id NOT IN {old_runs}"))
    for name in DERIVED_EVENT_TABLES:
        base_has = base is not None and (base / "parquet" / f"{name}.parquet").is_file()
        if base_has or new_files.get(name):
            merge_table(db, name, base, new_files.get(name, []), f"run_id NOT IN {old_runs}")
    for name in ("breaths", "events"):
        columns = [r[0] for r in db.execute(f"DESCRIBE {name}").fetchall()]
        if "time_reference_id" not in columns:
            db.execute(f"ALTER TABLE {name} ADD COLUMN time_reference_id VARCHAR")
        db.execute(f"UPDATE {name} SET time_reference_id = run_id WHERE time_reference_id IS NULL")
    for dataset, extra_paths in sorted(staged["trials_extra"].items()):
        if not extra_paths:
            continue
        target = archive / "supplementary" / dataset / "trials_extra.parquet"
        target.parent.mkdir(parents=True, exist_ok=True)
        listed = ", ".join(f"'{path}'" for path in extra_paths)
        db.execute(
            f"COPY (SELECT * FROM read_parquet([{listed}], union_by_name = true) ORDER BY run_id, trial_number) "
            f"TO '{target}' (FORMAT PARQUET, COMPRESSION ZSTD)"
        )
    shutil.rmtree(work)


def verify(db, archive: Path, new_runs: set[str]) -> dict:
    counts = {}
    for name, key in PRIMARY_KEYS.items():
        total, unique = db.execute(f"SELECT count(*), count(DISTINCT {key}) FROM {name}").fetchone()
        if total != unique:
            raise ValueError(f"{name} has {total - unique} duplicate primary keys")
        counts[name] = total
    counts["trials"] = db.execute("SELECT count(*) FROM trials").fetchone()[0]
    for name in ("channels", "sensor_qc", "events", "breaths", "trials"):
        orphans = db.execute(f"SELECT count(*) FROM {name} ANTI JOIN runs USING (run_id)").fetchone()[0]
        if orphans:
            raise ValueError(f"{name} has {orphans} rows without a run")
    for name, key in (("participants", "participant_id"), ("sessions", "session_id"), ("datasets", "dataset")):
        orphans = db.execute(f"SELECT count(*) FROM runs ANTI JOIN {name} USING ({key}) WHERE {key} IS NOT NULL").fetchone()[0]
        if orphans:
            raise ValueError(f"runs has {orphans} {key} values absent from {name}")
    outside = db.execute(
        "SELECT count(*) FROM breaths b JOIN runs r USING (run_id) "
        "WHERE b.start_s < r.start_s - 0.001 OR b.end_s > r.last_sample_s + 0.05"
    ).fetchone()[0]
    if outside:
        raise ValueError(f"{outside} breaths fall outside their run's time bounds")
    db.execute("CREATE TEMP TABLE new_runs AS SELECT unnest(?::VARCHAR[]) AS run_id", [sorted(new_runs)])
    outside = db.execute(
        "SELECT count(*) FROM events e JOIN runs r USING (run_id) JOIN new_runs USING (run_id) "
        "WHERE e.onset_s < r.start_s - 0.001 OR e.onset_s + e.duration_s > r.start_s + r.duration_s + 0.001"
    ).fetchone()[0]
    if outside:
        raise ValueError(f"{outside} new events fall outside their run's time bounds")
    missing = [w for (w,) in db.execute("SELECT DISTINCT waveform FROM channels").fetchall() if not (archive / w).is_file()]
    if missing:
        raise ValueError(f"{len(missing)} waveform files are missing, for example {missing[:3]}")
    dup_trials = db.execute(
        "SELECT count(*) - count(DISTINCT (run_id, trial_number)) FROM trials JOIN new_runs USING (run_id)"
    ).fetchone()[0]
    if dup_trials:
        raise ValueError(f"trials has {dup_trials} duplicate (run_id, trial_number) keys in new runs")
    for extra_path in sorted(archive.glob("supplementary/*/trials_extra.parquet")):
        orphans = db.execute(
            f"SELECT count(*) FROM read_parquet('{extra_path}') e "
            "ANTI JOIN trials t ON e.run_id = t.run_id AND e.trial_number = t.trial_number"
        ).fetchone()[0]
        if orphans:
            raise ValueError(f"{extra_path.relative_to(archive)} has {orphans} rows without a matching trial")
    return counts


def schema_fingerprint(archive: Path) -> str:
    schemas = {
        table: [{"name": f.name, "type": str(f.type), "nullable": f.nullable} for f in pq.read_schema(archive / "parquet" / f"{table}.parquet")]
        for table in TABLES
    }
    canonical = json.dumps(schemas, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def write_catalogue(db, base: Path | None, archive: Path, counts: dict) -> None:
    (archive / "parquet").mkdir()
    for name in TABLES:
        db.execute(f"COPY {name} TO '{archive / 'parquet' / name}.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")
    tables = list(TABLES)
    existing_tables = {r[0] for r in db.execute("SHOW TABLES").fetchall()}
    for name in DERIVED_EVENT_TABLES:
        if name in existing_tables:
            db.execute(f"COPY {name} TO '{archive / 'parquet' / name}.parquet' (FORMAT PARQUET, COMPRESSION ZSTD)")
            tables.append(name)
    hours = db.execute("SELECT coalesce(round(sum(duration_s) / 3600.0, 2), 0.0) FROM runs").fetchone()[0]
    release_path = (base / "parquet" / "_harp_release.parquet") if base is not None else None
    if release_path is not None and release_path.exists():
        row = pd.read_parquet(release_path).iloc[0].to_dict()
        row.update(
            version=f"{row['version']}+local",
            distribution="local-completion",
            schema_fingerprint=schema_fingerprint(archive),
            created_utc=datetime.now(timezone.utc).isoformat(),
            n_datasets=counts["datasets"], n_runs=counts["runs"], n_hours=float(hours),
            n_breaths=counts["breaths"], n_trials=counts["trials"],
        )
        from harp_adapters.wave import PHRENIC_VERSION

        if "phrenic_version" not in row and PHRENIC_VERSION:
            row["phrenic_version"] = PHRENIC_VERSION
        base_dtypes = pd.read_parquet(release_path).dtypes.to_dict()
        base_dtypes = {k: v for k, v in base_dtypes.items() if k in row}
        pd.DataFrame([row]).astype(base_dtypes).to_parquet(
            archive / "parquet" / "_harp_release.parquet", index=False, compression="zstd"
        )
        tables.append("_harp_release")
    elif base is None:
        from harp_adapters.wave import NEURORESP_VERSION, PHRENIC_VERSION

        pd.DataFrame([dict(
            version="local-standalone",
            distribution="local-standalone",
            repo_id="",
            schema_fingerprint=schema_fingerprint(archive),
            phrenic_version=PHRENIC_VERSION or "",
            neuroresp_version=NEURORESP_VERSION or "",
            created_utc=datetime.now(timezone.utc).isoformat(),
            n_datasets=int(counts["datasets"]),
            n_runs=int(counts["runs"]),
            n_hours=float(hours),
            n_breaths=int(counts["breaths"]),
            n_trials=int(counts["trials"]),
        )]).to_parquet(archive / "parquet" / "_harp_release.parquet", index=False, compression="zstd")
        tables.append("_harp_release")
    if base is not None:
        place = os.link if os.stat(base).st_dev == os.stat(archive).st_dev else shutil.copy2
        for name in DESIGN_TABLES:
            src = base / "parquet" / f"{name}.parquet"
            if src.is_file():
                place(src, archive / "parquet" / f"{name}.parquet")
                tables.append(name)
    with duckdb.connect(str(archive / "resp_archive.duckdb")) as catalogue:
        # Views resolve against the archive root that catalogue.connect() sets on opening.
        catalogue.execute("SET VARIABLE resp_archive_root = ?", [str(archive)])
        for name in tables:
            catalogue.execute(
                f"CREATE VIEW \"{name}\" AS SELECT * FROM read_parquet(getvariable('resp_archive_root') || '/parquet/{name}.parquet')"
            )
        for extra_path in sorted(archive.glob("supplementary/*/trials_extra.parquet")):
            dataset = extra_path.parent.name
            rel = extra_path.relative_to(archive).as_posix()
            catalogue.execute(
                f"CREATE VIEW \"trials_extra_{dataset}\" AS SELECT * FROM read_parquet(getvariable('resp_archive_root') || '/{rel}')"
            )


def write_manifest(base: Path | None, archive: Path, added: list[str]) -> None:
    base_manifest = (
        json.loads((base / "manifest.json").read_text())
        if base is not None and (base / "manifest.json").exists()
        else {}
    )
    known = base_manifest.get("sha256") or base_manifest.get("files") or {}
    known = {k: (v["sha256"] if isinstance(v, dict) else v) for k, v in known.items()}
    hashes = {}
    for path in sorted(p for p in archive.rglob("*") if p.is_file()):
        rel = path.relative_to(archive).as_posix()
        same_file = base is not None and rel in known and (base / rel).exists() and os.path.samefile(base / rel, path)
        hashes[rel] = known[rel] if same_file else sha256_file(path)
    manifest = dict(
        edition="local-standalone" if base is None else "local-completion",
        version="local-standalone" if base is None else base_manifest.get("version"),
        base_manifest_sha256=(
            sha256_file(base / "manifest.json") if base is not None and (base / "manifest.json").exists() else None
        ),
        added_datasets=added,
        sha256=hashes,
    )
    (archive / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


def write_design_metadata(base,archive,datasets):
    """Keep curated study-design evidence for the actual source cohorts.

    The register is optional for an independent laboratory's installed custom
    adapter. In a HARP repository checkout it enriches known cohorts. A base's
    documented source-specific rows are retained even without that register.
    """
    names=("study_designs","condition_designs","field_definitions","study_evidence")
    register=Path(__file__).resolve().parent/"sources/study_designs"
    fresh={}
    if all((register/f).exists() for f in ("schema.json","studies.yaml","conditions.yaml","fields.yaml")):
        from build_designs import load_register,compile_tables,validate_register
        document=load_register(include_private=True)
        validate_register(document)
        fresh=compile_tables(document)
    for name in names:
        parts=[]
        curated=fresh.get(name)
        observed=set()
        if curated is not None:
            curated=curated.filter(pc.is_in(curated["dataset"],value_set=pa.array(sorted(datasets),type=curated["dataset"].type)))
            observed=set(curated["dataset"].to_pylist())
        original=base/"parquet"/(name+".parquet") if base is not None else None
        if original is not None and original.is_file():
            tab=pq.read_table(original)
            tab=tab.filter(pc.is_in(tab["dataset"],value_set=pa.array(sorted(datasets-observed),type=tab["dataset"].type)))
            parts.append(tab)
        if curated is not None: parts.append(curated)
        if parts:
            table=pa.concat_tables(parts,promote_options="permissive")
            pq.write_table(table,archive/"parquet"/(name+".parquet"),compression="zstd")


def _materialize_native_stage(sources: dict[str, Path], base: Path | None, out: Path, workers: int) -> int:
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"Output directory {out} is not empty; choose a fresh location")
    if base is not None:
        if not (base / "parquet" / "runs.parquet").is_file():
            raise FileNotFoundError(f"{base} is not a HARP edition (parquet/runs.parquet is missing)")
        base_channels = pd.read_parquet(base / "parquet" / "channels.parquet", columns=["waveform"])
        base_wfs = base_channels["waveform"].dropna().unique().tolist()
        missing_base = [w for w in base_wfs if not (base / w).is_file()]
        if missing_base:
            raise ValueError(
                f"{base} is a partial HARP download ({len(missing_base)} of {len(base_wfs)} base waveform files are absent). "
                "Download the full public edition with 'harp-download --output <dir>' (without --dataset) before running complete_harp.py."
            )
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".harp-complete-", dir=out.parent) as temporary:
        stage_root = Path(temporary) / "stage"
        archive = Path(temporary) / "archive"
        outcomes = stage_cohorts(sources, stage_root, workers)
        added = [name for name, outcome in outcomes.items() if outcome["status"] == "staged"]
        report = dict(
            created_utc=datetime.now(timezone.utc).isoformat(),
            base=str(base) if base is not None else None,
            standalone=base is None,
            output=str(out),
            datasets=outcomes,
        )
        if not added:
            print(json.dumps(report, indent=2))
            raise SystemExit("No selected dataset staged successfully; the base edition is unchanged")
        archive.mkdir()
        if base is not None:
            link_base(base, archive, set(added))
        staged = collect_staged(stage_root, archive, added)
        db = duckdb.connect()
        write_tables(db, base, archive, staged, [COHORTS[n].dataset_row() for n in added], set(added))
        report["rows"] = verify(db, archive, {r["run_id"] for r in staged["runs"]})
        write_catalogue(db, base, archive, report["rows"])
        write_design_metadata(base,archive,{r[0] for r in db.execute("SELECT dataset FROM datasets").fetchall()})
        db.close()
        write_manifest(base, archive, added)
        (archive / "completion-report.json").write_text(json.dumps(report, indent=2) + "\n")
        if out.exists():
            out.rmdir()
        archive.rename(out)
    print(json.dumps({name: o["status"] for name, o in outcomes.items()}))
    label = "Standalone archive" if base is None else "Expanded archive"
    print(f"{label} written to {out}")
    return int(len(added) != len(outcomes))



def complete(sources: dict[str, Path], base: Path | None, out: Path, workers: int, *, allow_partial: bool = False) -> int:
    """Build canonical HaRD output from exact source adapter staging."""
    from build_hard import compile_archive
    from hard_data.ingestion import publish_archive
    status = 0
    def build(work, target):
        nonlocal status
        stage = work / "source"
        status = _materialize_native_stage(sources,base,stage,workers)
        if status and not allow_partial:
            raise RuntimeError("One or more requested cohorts failed; no canonical output was written. Use --allow-partial only for an intentional subset.")
        revision=sha256_file(stage/"manifest.json")
        compile_archive(stage,target,revision=revision)
    publish_archive(out, build, source_dirs=tuple(sources.values()) + ((base,) if base is not None else ()))
    return status


def build_local_archive(
    sources: dict[str, Path | str],
    out: Path | str,
    *,
    workers: int = 1,
    adapters: tuple[Path | str, ...] = (),
) -> int:
    """Build a standalone HARP archive directly from local adapters without a base download."""
    for path in adapters:
        load_custom_adapter(Path(path).expanduser().resolve())
    resolved = {name: Path(path).expanduser().resolve() for name, path in sources.items()}
    return complete(resolved, None, Path(out).expanduser().resolve(), workers)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--plan", action="store_true", help="List supported cohorts and exit")
    parser.add_argument("--adapter", action="append", type=Path, default=[], help="Register a lab adapter file")
    parser.add_argument("--dataset", action="append", default=[], help="Cohort to add (repeatable)")
    parser.add_argument("--source-dir", action="append", type=Path, default=[], help="Original files for each --dataset, in order")
    parser.add_argument("--sources-json", type=Path, help='JSON mapping such as {"hcp": "/data/hcp"}')
    parser.add_argument("--base", type=Path, default=Path("data/v0.5/public"), help="Frozen native source snapshot (not an existing HaRD release)")
    parser.add_argument("--standalone", action="store_true", help="Build a standalone local HARP archive with no --base edition")
    parser.add_argument("--output", type=Path, default=Path("data/v0.5/expanded"), help="New expanded archive")
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--allow-partial",action="store_true",help="Write only successfully staged cohorts when a requested source fails")
    args = parser.parse_args()
    for path in args.adapter:
        load_custom_adapter(path.resolve())
    if args.plan:
        print_plan()
        return
    if len(args.dataset) != len(args.source_dir):
        parser.error("Give one --source-dir for each --dataset")
    sources = {name: path for name, path in zip(args.dataset, args.source_dir)}
    if args.sources_json:
        sources.update(json.loads(args.sources_json.read_text()))
    unknown = sorted(set(sources) - set(COHORTS))
    if unknown or not sources:
        parser.error(f"Choose datasets from --plan (unknown: {unknown})" if unknown else "Select at least one --dataset")
    resolved = {name: Path(path).expanduser().resolve() for name, path in sources.items()}
    base = None if args.standalone else args.base.expanduser().resolve()
    sys.exit(complete(resolved, base, args.output.expanduser().resolve(), args.workers,allow_partial=args.allow_partial))


if __name__ == "__main__":
    main()
