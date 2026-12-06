"""Open a local or Hugging Face hosted HARP edition."""

import json
import os
import re
from importlib import resources as _resources
from pathlib import Path
from urllib.parse import quote

import duckdb


ROOT = Path(__file__).resolve().parent
CITATIONS_JSON = ROOT / "citations.json"
REFERENCES_BIB = ROOT / "references.bib"


def _read_packaged_text(path: Path, package_name: str) -> str:
    if path.is_file():
        return path.read_text(encoding="utf-8")
    return _resources.files("harp_adapters").joinpath("data", package_name).read_text(encoding="utf-8")

PARQUET_TABLES = (
    "datasets",
    "participants",
    "sessions",
    "runs",
    "channels",
    "sensor_qc",
    "events",
    "breaths",
    "trials",
    "_harp_release",
)


def _sql_string(value):
    return "'" + str(value).replace("'", "''") + "'"


def _token_or_cached(token):
    if token is not None:
        return token
    if os.environ.get("HF_TOKEN"):
        return os.environ["HF_TOKEN"]
    try:
        from huggingface_hub import get_token

        return get_token()
    except ImportError:
        return None


def connect_remote(repo_id, revision="main", token=None, database=":memory:"):
    """Connect to a revision-pinned Hugging Face dataset without downloading waveforms."""
    if not isinstance(repo_id, str) or repo_id.count("/") != 1:
        raise ValueError("repo_id must have the form 'namespace/dataset'")
    if not revision:
        raise ValueError("revision must be a tag, branch or commit")

    con = duckdb.connect(str(database))
    try:
        try:
            con.execute("LOAD httpfs")
        except duckdb.Error:
            con.execute("INSTALL httpfs")
            con.execute("LOAD httpfs")

        hf_token = _token_or_cached(token)
        from huggingface_hub import HfApi

        resolved_revision = HfApi(token=hf_token).dataset_info(
            repo_id, revision=revision
        ).sha
        if not resolved_revision:
            raise RuntimeError(f"Could not resolve {repo_id}@{revision} to a commit")
        revision_path = quote(resolved_revision, safe="")
        root = f"https://huggingface.co/datasets/{repo_id}/resolve/{revision_path}/data"
        if hf_token:
            con.execute(
                "CREATE SECRET harp_hf_http (TYPE http, BEARER_TOKEN ?)",
                [hf_token],
            )

        con.execute("SET VARIABLE resp_archive_root = ?", [root])
        for table in PARQUET_TABLES:
            file_url = f"{root}/parquet/{table}.parquet"
            con.execute(
                f"CREATE OR REPLACE VIEW \"{table}\" AS "
                f"SELECT * FROM read_parquet({_sql_string(file_url)})"
            )
        return con
    except Exception:
        con.close()
        raise


def connect(edition):
    root = Path(edition).resolve()
    con = duckdb.connect(str(root / "resp_archive.duckdb"), read_only=True)
    con.execute("SET VARIABLE resp_archive_root = ?", [str(root)])
    return con


def cite(connection, *datasets, format="url"):
    """Return citations for the datasets used in a query.

    With no dataset IDs, every dataset in the connected edition is cited.
    format="url" returns {dataset: citation_url} from the edition's datasets
    table. format="apa" returns an APA 7 Markdown reference list and
    format="bibtex" returns the matching references.bib entries. Both text
    formats list each reference once, in alphabetical order.
    """
    rows = connection.execute(
        "SELECT dataset, citation FROM datasets ORDER BY dataset"
    ).fetchall()
    citations = dict(rows)
    selected = datasets or tuple(citations)
    if format == "url":
        return {dataset: citations[dataset] for dataset in selected}
    if format not in ("apa", "bibtex"):
        raise ValueError("format must be 'url', 'apa' or 'bibtex'")

    bibliography = json.loads(_read_packaged_text(CITATIONS_JSON, "citations.json"))
    missing = [dataset for dataset in selected if dataset not in bibliography]
    if missing:
        raise KeyError(f"No bibliography entry for: {', '.join(missing)}")

    if format == "apa":
        references = {
            reference
            for dataset in selected
            for reference in bibliography[dataset]["apa"]
        }
        return "\n\n".join(
            sorted(references, key=lambda text: text.lower().replace("*", ""))
        )

    keys = {key for dataset in selected for key in bibliography[dataset]["bibtex_keys"]}
    entries = re.finditer(
        r"^@\w+\{(?P<key>[^,]+),.*?^\}$",
        _read_packaged_text(REFERENCES_BIB, "references.bib"),
        flags=re.MULTILINE | re.DOTALL,
    )
    by_key = {entry["key"]: entry.group(0) for entry in entries}
    return "\n\n".join(by_key[key] for key in sorted(keys))


class Archive:
    """Read channels by their harmonised name, source label or stored column."""

    def __init__(self, edition):
        self.root = Path(edition).resolve()
        self.db = connect(self.root)
        self.remote = False

    @classmethod
    def connect_remote(cls, repo_id, revision="main", token=None, database=":memory:"):
        """Open a streaming archive pinned to a Hugging Face revision."""
        archive = cls.__new__(cls)
        archive.db = connect_remote(
            repo_id=repo_id,
            revision=revision,
            token=token,
            database=database,
        )
        archive.root = archive.db.execute(
            "SELECT getvariable('resp_archive_root')"
        ).fetchone()[0]
        archive.revision = archive.root.split("/resolve/", 1)[1].split("/data", 1)[0]
        archive.remote = True
        return archive

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def channel(self, run_id, channel):
        rows = self.db.execute(
            "SELECT * FROM channels WHERE run_id=? AND ? IN (standard_name, source_label, channel)",
            [run_id, channel],
        ).df()
        if len(rows) != 1:
            raise KeyError(f"{run_id}/{channel} matches {len(rows)} channels")
        return rows.iloc[0]

    def read_waveform(self, run_id, channel):
        import numpy as np
        import pandas as pd

        row = self.channel(run_id, channel)
        col = row.channel
        time = row.time_column
        columns = [col] if pd.isna(time) or col == time else [col, time]
        if self.remote:
            quoted_columns = ", ".join(
                '"' + name.replace('"', '""') + '"' for name in columns
            )
            samples = self.db.execute(
                "SELECT "
                + quoted_columns
                + " FROM read_parquet(getvariable('resp_archive_root') || '/' || ?)",
                [row.waveform],
            ).df()
            values = physical_values(samples[col].to_numpy(), row)
            explicit_times = samples[time].to_numpy() if not pd.isna(time) else None
        else:
            import pyarrow.parquet as pq

            table = pq.read_table(self.root / row.waveform, columns=columns)
            values = physical_values(table[col].to_numpy(), row)
            explicit_times = table[time].to_numpy() if not pd.isna(time) else None
        times = (
            row.start_s + np.arange(len(values)) / row.fs_hz
            if explicit_times is None
            else explicit_times
        )
        frame = pd.DataFrame({"time": times, "values": values})
        frame.attrs = row.dropna().to_dict()
        return frame

    def _sensor(self, run_id, channel, source):
        import numpy as np

        wave = self.read_waveform(run_id, channel)
        meta = wave.attrs.copy()
        fs = float(meta["fs_hz"])
        times = wave.time.to_numpy(dtype=float)
        if (not np.isfinite(fs) or fs <= 0 or not len(times)
                or not np.isfinite(times).all() or np.any(np.diff(times) <= 0)
                or not np.allclose(times - times[0], np.arange(len(times)) / fs,
                                   atol=0.05 / fs, rtol=0)):
            raise ValueError("Sensor handoff requires a regular native clock")
        meta["start_s"] = float(times[0])
        name = meta["standard_name"].lower()
        if source is None:
            if name in {"airflow", "flow", "rawflow", "nasal_airflow", "nasal_pressure"}:
                source = "airflow"
            elif name in {"respiration", "rawrespiration", "respiratory", "thoracic_impedance",
                          "chest_displacement", "abdominal_displacement"} or name.endswith(("_belt", "_effort")):
                source = "belt"
            elif name.startswith(("ecg", "rawecg")) and "respiration" not in name:
                source = "ecg"
            elif name in {"trans_x", "trans_y", "trans_z"}:
                source = "motion"
            elif name in {"carbon_dioxide", "capnogram"}:
                source = "capnogram"
            else:
                raise ValueError(f"Unknown sensor {name!r}; specify source explicitly")
        return wave, meta, source

    def to_neuroresp(self, run_id, channel, *, source=None, **options):
        """Return (native neuroresp result, channel metadata) for one sensor."""
        import numpy as np

        wave, meta, source = self._sensor(run_id, channel, source)
        values = wave["values"].to_numpy()
        fs, start = meta["fs_hz"], meta["start_s"]
        if source == "airflow":
            from neuroresp.airflow import analyse_airflow

            values, calibrated, positive = _flow_input(values, meta, options.pop("inspiration_positive", None))
            options.setdefault("calibrated", calibrated)
            options.setdefault("sensor", "nasal_pressure" if meta["standard_name"] == "nasal_pressure" else "flow")
            result = analyse_airflow(values, fs, start_time=start, inspiration_positive=positive,
                                     units="L/s" if calibrated else meta.get("unit"), **options)
            meta["result_time_offset_s"] = 0.0
        elif source == "belt":
            from neuroresp.belt import clean_belt

            values, polarity_known = _belt_input(values, meta, options.pop("polarity_known", None))
            if polarity_known is not None:
                options["polarity_known"] = polarity_known
            result = clean_belt(values, fs, start_time=start, **options)
            meta["result_time_offset_s"] = 0.0
        elif source == "ecg":
            from neuroresp.meg import respiration_from_ecg

            result = respiration_from_ecg(values, fs, **options)
            meta["result_time_offset_s"] = start
        elif source == "motion":
            from neuroresp.motion import track_breaths_from_motion

            axes = ("trans_x", "trans_y", "trans_z", "rot_x", "rot_y", "rot_z")
            axis = axes[:3].index(meta["standard_name"])
            columns = []
            for name in axes:
                trace = wave if name == axes[axis] else self.read_waveform(run_id, name)
                if trace.attrs["clock_id"] != meta["clock_id"] or not trace.time.equals(wave.time):
                    raise ValueError("Motion columns must share a clock")
                columns.append(trace["values"])
            meta["result_time_offset_s"] = start - 0.5 / fs
            result = track_breaths_from_motion(np.column_stack(columns), 1 / fs, pe_axis=axis, **options)
        else:
            raise ValueError(f"Unsupported neuroresp sensor {source!r}")
        return result, meta

    def to_phrenic(self, run_id, channel, *, source=None, inspiration_positive=None, **options):
        """Return (native phrenic replay, channel metadata). Replay times start at zero."""
        from phrenic import replay_sensor_array

        wave, meta, source = self._sensor(run_id, channel, source)
        values = wave["values"].to_numpy()
        if source == "airflow":
            values, calibrated, positive = _flow_input(values, meta, inspiration_positive)
            if not calibrated:
                raise ValueError("Phrenic airflow replay requires volumetric flow")
            if not positive:
                values = -values
        elif source == "capnogram" and meta.get("unit") != "mmHg":
            raise ValueError("Phrenic capnogram replay requires mmHg")
        elif source not in {"belt", "ecg", "capnogram"}:
            raise ValueError(f"Unsupported phrenic single sensor {source!r}")
        meta["result_time_offset_s"] = meta["start_s"]
        return replay_sensor_array(values, meta["fs_hz"], source=source, **options), meta

    def close(self):
        self.db.close()


def physical_values(samples, channel):
    import numpy as np
    import pandas as pd

    values = samples
    missing = channel.get("missing_code")
    if pd.notna(missing):
        values = np.where(values == missing, np.nan, values)
    if pd.notna(channel.get("scale")):
        values = values * channel["scale"] + channel["offset"]
    return values


def _flow_input(values, meta, inspiration_positive):
    evidence = meta.get("polarity_evidence", "").lower()
    if inspiration_positive is None:
        if "inspiration positive" in evidence or "positive inspiration" in evidence:
            inspiration_positive = True
        elif "inspiration negative" in evidence or "negative inspiration" in evidence:
            inspiration_positive = False
        else:
            raise ValueError("Flow orientation unknown; supply inspiration_positive=True or False")
    factor = {"l/s": 1.0, "ml/s": 0.001, "l/min": 1 / 60}.get(
        meta.get("unit", "").lower()
    )
    # Some sources label raw flow in L/min while explicitly disclaiming its calibration.
    calibrated = factor is not None and not (meta["run_id"].startswith("ds005418_") and meta["channel"] == "rawflow")
    return (values * factor if calibrated else values), calibrated, inspiration_positive


def _belt_input(values, meta, polarity_known):
    evidence = str(meta.get("polarity_evidence") or "").lower()
    if polarity_known is None:
        if "unverified" in evidence:
            polarity_known = "false"
        elif "negative" in evidence or "inverted" in evidence:
            values = -values
            meta["polarity_inverted"] = True
            polarity_known = "true"
        elif "positive" in evidence:
            polarity_known = "true"
    return values, polarity_known
