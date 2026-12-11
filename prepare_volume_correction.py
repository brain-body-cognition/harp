"""Create a private new staging snapshot with invalid physical labels removed.

This is a deterministic semantic correction of existing derived rows, not
raw re-extraction. Originals and native waveforms stay immutable; run
reextract_phrenic_v06 on the source waveforms for corrected sensor-specific
landmarks before publication.
"""
from pathlib import Path
import argparse
import hashlib
import json
import os
import shutil

import duckdb
import pyarrow as pa
import pyarrow.parquet as pq
from harp_adapters.calibration import channel_metadata, volumetric_factor, PROXY_COLUMNS


def sha(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def prepare(source, out):
    source, out = Path(source), Path(out)
    if out.exists():
        raise FileExistsError(out)
    if (source / "volume-correction.json").exists():
        raise ValueError("Input is already a corrected snapshot; use the pinned original")
    # Copy small metadata; hard-link immutable waveform bytes and untouched
    # tables. Never write through an existing hard link.
    def link_or_copy(src, dst):
        try:
            os.link(src, dst)
        except OSError:
            shutil.copy2(src, dst)
        return dst
    shutil.copytree(source, out, copy_function=link_or_copy)
    old = source / "parquet"
    new = out / "parquet"
    runs = pq.read_table(old / "runs.parquet")
    dataset = dict(zip(runs["run_id"].to_pylist(), runs["dataset"].to_pylist()))
    channels = pq.read_table(old / "channels.parquet")
    rows = [channel_metadata(dataset[c["run_id"]], c["channel"], c) for c in channels.to_pylist()]
    # Preserve original Arrow types and include previously absent provenance metadata.
    schema = channels.schema
    for key in ("calibration_evidence", "calibration_source", "upstream_declared_unit", "measurement", "source_unit"):
        if key not in schema.names:
            schema = schema.append(pa.field(key, pa.string()))
    if "volumetric_flow_calibrated" not in schema.names:
        schema = schema.append(pa.field("volumetric_flow_calibrated", pa.bool_()))
    dest = new / "channels.parquet"
    dest.unlink()
    pq.write_table(pa.Table.from_pylist(rows, schema=schema), dest, compression="zstd")
    eligible = [(c["run_id"], c["channel"]) for c in rows
                if volumetric_factor(dataset[c["run_id"]], c["channel"], c) is not None]
    db = duckdb.connect()
    db.register("eligible_flow", pa.table({"run_id": pa.array([r[0] for r in eligible], type=pa.string()),
                                         "source_channel": pa.array([r[1] for r in eligible], type=pa.string())}))
    condition = "e.run_id IS NOT NULL AND b.source_sensor = 'airflow'"
    fields = pq.read_schema(old / "breaths.parquet").names
    # Preserve old detector-scale integral and peaks for within-sensor relative
    # use; they are not raw native units when the old pipeline rescaled signals.
    pairs = [(a,b) for a,b in PROXY_COLUMNS.items() if a in fields]
    replace = ", ".join(f"CASE WHEN {condition} THEN b.{a} ELSE NULL END AS {a}" for a,b in pairs)
    proxy = ", ".join(f"CASE WHEN {condition} THEN NULL ELSE b.{a} END AS {b}" for a,b in pairs)
    src = str(old / "breaths.parquet")
    dst = new / "breaths.parquet"
    dst.unlink()
    db.execute(f"COPY (SELECT b.* REPLACE ({replace}), {proxy} FROM read_parquet(?) b LEFT JOIN eligible_flow e USING(run_id,source_channel)) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [src, str(dst)])
    check = db.execute("SELECT count(vt_l), count(integrated_signal_proxy), count(*), count(peak_signal_proxy_in), count(peak_signal_proxy_ex) FROM read_parquet(?)", [str(dst)]).fetchone()
    original_rows = db.execute("SELECT count(*) FROM read_parquet(?)", [src]).fetchone()[0]
    if check[2] != original_rows:
        raise RuntimeError("Correction changed breath population")
    invalid = db.execute("SELECT count(*) FROM read_parquet(?) b LEFT JOIN eligible_flow e USING(run_id,source_channel) WHERE (b.vt_l IS NOT NULL OR b.q_peak_in IS NOT NULL OR b.q_peak_ex IS NOT NULL) AND (e.run_id IS NULL OR b.source_sensor IS DISTINCT FROM 'airflow')", [str(dst)]).fetchone()[0]
    if invalid:
        raise RuntimeError("Unsupported litre values remain")
    # Existing runs carry a convenience JSON unit mirror; synchronise it to
    # channel definitions without changing waveform values or locations.
    by_run = {}
    for c in rows:
        by_run.setdefault(c["run_id"], {})[c["channel"]] = c["unit"]
    run_rows = runs.to_pylist()
    for r in run_rows:
        units = json.loads(r.get("units") or "{}")
        units.update(by_run[r["run_id"]])
        r["units"] = json.dumps(units, sort_keys=True)
    dest = new / "runs.parquet"; dest.unlink()
    pq.write_table(pa.Table.from_pylist(run_rows, schema=runs.schema), dest, compression="zstd")
    report = {"method": "semantic correction of archived detector outputs, not raw replay",
              "original_release": pq.read_table(old / "_harp_release.parquet").to_pylist(),
              "source_table_sha256": {n: sha(old / n) for n in ("channels.parquet", "breaths.parquet", "runs.parquet")},
              "corrected_table_sha256": {n: sha(new / n) for n in ("channels.parquet", "breaths.parquet", "runs.parquet")},
              "absolute_volume_remaining": check[0], "relative_integrals_relabelled": check[1],
              "breaths": check[2], "relative_peak_in_relabelled": check[3],
              "relative_peak_ex_relabelled": check[4], "raw_replay_required": True}
    # This must not replace original completion reports in place.
    path = out / "volume-correction.json"
    path.write_text(json.dumps(report, indent=2, default=str) + "\n")
    print(json.dumps(report, indent=2, default=str))
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    prepare(a.source, a.out)
