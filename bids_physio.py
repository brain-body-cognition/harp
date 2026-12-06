"""Import and export native-clock BIDS Physio recordings."""

import argparse
import gzip
import json
import os
from tempfile import TemporaryDirectory
from pathlib import Path

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.csv as csv
import pyarrow.parquet as pq

from catalogue import Archive, physical_values


def read_physio(path):
    """Return numeric samples and sidecar metadata from a BIDS TSV.GZ/JSON pair."""
    path = Path(path)
    meta = json.loads(
        path.with_name(path.name.removesuffix(".tsv.gz") + ".json").read_text()
    )
    names = meta["Columns"]
    if len(names) != len(set(names)) or meta["SamplingFrequency"] <= 0:
        raise ValueError(f"Invalid clock or column names in {path}")
    with gzip.open(path, "rb") as f:
        data = csv.read_csv(
            f,
            read_options=csv.ReadOptions(column_names=names),
            parse_options=csv.ParseOptions(delimiter="\t"),
            convert_options=csv.ConvertOptions(
                column_types={n: pa.float64() for n in names},
                null_values=["n/a", "nan", "NaN", ""],
            ),
        )
    return data, meta


def _write_physio(archive, run_id, dest, *, include_breaths=False):
    """Export native grids as separate recordings on a single run reference clock."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    study = archive.db.execute(
        "SELECT d.dataset,d.licence,d.citation FROM runs r JOIN datasets d USING(dataset) WHERE run_id=?",
        [run_id],
    ).fetchone()
    if study is None:
        raise KeyError(run_id)
    notice_src = archive.root / "notices" / f"{study[0]}.txt"
    notice_note = ""
    if not archive.remote and notice_src.is_file():
        notice_dst = dest / "notices" / notice_src.name
        notice_dst.parent.mkdir(parents=True, exist_ok=True)
        if not notice_dst.exists():
            os.link(notice_src, notice_dst)
        notice_note = f" Accompanying source notice: notices/{notice_src.name}."
    (dest / "README").write_text(
        "Standalone physiology export from "
        + study[0]
        + ". Source citation: "
        + study[2]
        + notice_note
        + "\n"
    )
    desc = dest / "dataset_description.json"
    if not desc.exists():
        desc.write_text(
            json.dumps(
                dict(
                    Name="Respiratory archive physiology export",
                    BIDSVersion="1.10.0",
                    License=study[1],
                    ReferencesAndLinks=[study[2]],
                    DatasetType="raw",
                    Authors=["Respiratory archive contributors"],
                ),
                indent=2,
            )
        )
    channels = archive.db.execute(
        "SELECT * FROM channels WHERE run_id=?", [run_id]
    ).df()
    if channels.empty:
        raise KeyError(run_id)
    result = []
    for rel, grid in channels.groupby("waveform", sort=False):
        src = archive.root / rel
        # Each export is one constituent dataset; keep its participant/session hierarchy.
        path = (
            dest
            / Path(*Path(rel).parts[2:-2])
            / "beh"
            / Path(rel).with_suffix(".tsv.gz").name
        )
        path.parent.mkdir(exist_ok=True, parents=True)
        if path.exists():
            raise FileExistsError(path)
        rate = float(grid.fs_hz.iloc[0])
        start = float(grid.start_s.iloc[0])
        # The TSV stores calibrated physical values. Retain original channel labels as metadata.
        meta = dict(
            SamplingFrequency=rate,
            StartTime=start,
            Columns=grid.standard_name.tolist(),
            TimeReference=grid.time_zero.iloc[0],
        )
        if len(meta["Columns"]) != len(set(meta["Columns"])):
            raise ValueError(f"Ambiguous names in {rel}")
        for _, c in grid.iterrows():
            info = {"SourceLabel": c.source_label}
            for key, name in [
                ("unit", "Units"),
                ("polarity_evidence", "PolarityEvidence"),
                ("prefilter", "HardwareFilter"),
            ]:
                if pd.notna(c.get(key)) and c[key] not in ("", "source units"):
                    info[name] = c[key]
            meta[c.standard_name] = info
        index = 0
        with (
            path.open("wb") as stream,
            gzip.GzipFile(
                filename="", fileobj=stream, mode="wb", compresslevel=1, mtime=0
            ) as output,
        ):
            writer = None
            for batch in pq.ParquetFile(src).iter_batches(batch_size=65536):
                data = pa.Table.from_batches([batch])
                time = grid.time_column.iloc[0]
                if pd.notna(time):
                    expected = start + (index + np.arange(len(batch))) / rate
                    if not np.allclose(
                        data[time].to_numpy(), expected, atol=1e-6, rtol=1e-7
                    ):
                        raise ValueError(
                            f"{run_id} has an irregular source clock; continuous BIDS export requires a fixed grid"
                        )
                table = pa.table(
                    {
                        c.standard_name: physical_values(data[c.channel].to_numpy(), c)
                        for _, c in grid.iterrows()
                    }
                )
                if writer is None:
                    writer = csv.CSVWriter(
                        output,
                        table.schema,
                        write_options=csv.WriteOptions(
                            include_header=False, delimiter="\t"
                        ),
                    )
                writer.write_table(table)
                index += len(batch)
            if writer:
                writer.close()
        path.with_name(path.name.removesuffix(".tsv.gz") + ".json").write_text(
            json.dumps(meta, indent=2)
        )
        result.append(path)
    events = archive.db.execute(
        "SELECT onset_s AS onset,duration_s AS duration,kind AS trial_type FROM events WHERE run_id=?",
        [run_id],
    ).df()
    if include_breaths:
        breaths = archive.db.execute(
            "SELECT start_s AS onset,end_s-start_s AS duration,'extracted_breath' AS trial_type FROM breaths WHERE run_id=?",
            [run_id],
        ).df()
        events = pd.concat([events, breaths], ignore_index=True)
    if len(events):
        event_path = result[0].with_name(
            result[0].name.split("_recording-")[0] + "_events.tsv"
        )
        events.sort_values("onset", kind="stable").to_csv(
            event_path, sep="\t", index=False
        )
        event_path.with_suffix(".json").write_text(
            json.dumps(
                {
                    "trial_type": {
                        "Description": "Publisher event label or explicitly requested extracted breath."
                    }
                }
            )
        )
    return result


def write_physio(archive, run_id, dest, *, include_breaths=False):
    """Publish complete TSV/JSON groups together, leaving earlier exports intact on failure."""
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=dest.parent) as tmp:
        base = Path(tmp)
        files = _write_physio(archive, run_id, base, include_breaths=include_breaths)
        added = []
        try:
            for p in sorted(base.rglob("*")):
                if not p.is_file():
                    continue
                target = dest / p.relative_to(base)
                target.parent.mkdir(exist_ok=True, parents=True)
                if (
                    target.exists()
                    and (p.name in ("README", "dataset_description.json") or p.parent.name == "notices")
                    and p.read_bytes() == target.read_bytes()
                ):
                    continue
                os.link(p, target)
                added.append(target)
        except Exception:
            for p in added:
                p.unlink()
            raise
        return [dest / p.relative_to(base) for p in files]


def read_events(physio):
    """Import associated task events on the StartTime reference, including inherited run events."""
    p = Path(physio)
    stem = p.name.split("_recording-")[0].removesuffix("_physio.tsv.gz")
    candidates = [p.with_name(stem + "_events.tsv")]
    if "_run-" in stem:
        candidates.append(p.with_name(stem.split("_run-")[0] + "_events.tsv"))
    for path in candidates:
        if path.exists():
            return pd.read_csv(path, sep="\t", float_precision="round_trip")
    return pd.DataFrame(columns=["onset", "duration", "trial_type"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("edition")
    p.add_argument("run_id")
    p.add_argument("destination")
    p.add_argument("--include-breaths", action="store_true")
    a = p.parse_args()
    print(
        *write_physio(
            Archive(a.edition),
            a.run_id,
            a.destination,
            include_breaths=a.include_breaths,
        ),
        sep="\n",
    )
