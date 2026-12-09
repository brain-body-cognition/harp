"""Open a local or Hugging Face hosted HARP edition."""

import json
import math
import os
import re
from fractions import Fraction
from importlib import resources as _resources
from pathlib import Path
from urllib.parse import quote

import duckdb

from event_tables import DERIVED_EVENT_TABLES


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

DESIGN_TABLES = (
    "study_designs",
    "condition_designs",
    "field_definitions",
    "study_evidence",
)

OPTIONAL_TABLES = DESIGN_TABLES + DERIVED_EVENT_TABLES

CHANNEL_ROLES = {
    "airflow": (
        "airflow",
        "flow",
        "spiro",
        "rawflow",
        "flusso",
        "nasal_airflow",
        "nasal_pressure",
        "cannula",
        "canula",
        "nasal_1",
        "nasal_2",
        "nasal_thermal",
        "nasal_therm",
        "oral_therm",
        "ther",
        "termistore",
        "therm_neew",
    ),
    "belt": (
        "respiratory_belt",
        "respiratory",
        "respiration",
        "rawrespiration",
        "inductance_belt",
        "thoracic_effort",
        "torace",
        "toracico",
        "ribcage",
        "chest_displacement",
        "piezoelectric_belt",
        "force_belt",
        "thoracic_impedance",
        "sum",
        "abdominal_effort",
        "abdo",
        "addome",
        "adddome",
        "abdominal_displacement",
    ),
    "rip_abdomen": (
        "abdominal_effort",
        "abdo",
        "addome",
        "adddome",
        "abdominal_displacement",
    ),
    "capnogram": (
        "carbon_dioxide",
        "capnogram",
    ),
    "ecg": (
        "ecg",
        "rawecg",
        "ecg_ii",
        "ii",
        "ecg_v5",
        "v",
        "ecg1_ecg2",
        "ecg1",
        "ecg2",
        "ekg",
        "i",
        "iii",
        "avr",
        "mcl",
    ),
    "ppg": (
        "ppg",
        "ppg_ear",
        "pulse",
        "pleth",
        "cardiac",
        "psg_pulse",
    ),
    "motion": (
        "trans_y",
        "trans_z",
        "trans_x",
        "framewise_displacement",
        "pe_mm",
        "rot_x",
        "rot_y",
        "rot_z",
    ),
}

_RATE_ONLY_UNITS = frozenset({"bpm", "1/min"})


def _role_rank(role, standard_name, unit):
    """Return priority index for a channel matching a role, or None."""
    name = str(standard_name or "").strip().lower()
    if not name:
        return None
    if role == "ppg" and str(unit or "").strip().lower() in _RATE_ONLY_UNITS:
        return None
    names = CHANNEL_ROLES[role]
    try:
        return names.index(name)
    except ValueError:
        pass
    if role == "ecg" and name.startswith(("ecg", "rawecg", "ekg")) and "respiration" not in name:
        return len(names)
    if role == "belt" and name.endswith(("_belt", "_effort")):
        return len(names)
    return None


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

        dataset_info = HfApi(token=hf_token).dataset_info(repo_id, revision=revision)
        resolved_revision = dataset_info.sha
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
        siblings = {
            sibling.rfilename
            for sibling in (getattr(dataset_info, "siblings", None) or ())
            if getattr(sibling, "rfilename", None)
        }
        optional_tables = tuple(
            table for table in OPTIONAL_TABLES if f"data/parquet/{table}.parquet" in siblings
        )
        for table in PARQUET_TABLES + optional_tables:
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
    existing = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    for table in OPTIONAL_TABLES:
        if table not in existing and (root / "parquet" / f"{table}.parquet").is_file():
            con.execute(
                f"CREATE OR REPLACE TEMP VIEW \"{table}\" AS "
                f"SELECT * FROM read_parquet(getvariable('resp_archive_root') || '/parquet/{table}.parquet')"
            )
    for extra_path in sorted(root.glob("supplementary/*/trials_extra.parquet")):
        view_name = f"trials_extra_{extra_path.parent.name}"
        if view_name not in existing:
            rel = extra_path.relative_to(root).as_posix()
            con.execute(
                f"CREATE OR REPLACE TEMP VIEW \"{view_name}\" AS "
                f"SELECT * FROM read_parquet(getvariable('resp_archive_root') || '/{rel}')"
            )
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

    def find_channels(self, run_id, role):
        """Return priority-ordered standard_name values for channels matching role."""
        key = str(role).strip().lower()
        if key not in CHANNEL_ROLES:
            supported = ", ".join(CHANNEL_ROLES)
            raise ValueError(f"Unknown channel role {role!r}; choose from: {supported}")
        rows = self.db.execute(
            "SELECT standard_name, unit FROM channels WHERE run_id=?",
            [run_id],
        ).fetchall()
        ranked = []
        for standard_name, unit in rows:
            rank = _role_rank(key, standard_name, unit)
            if rank is not None:
                ranked.append((rank, standard_name))
        ranked.sort(key=lambda item: (item[0], item[1]))
        return [name for _, name in ranked]

    def find_channel(self, run_id, role):
        """Return the highest-priority standard_name for role in run_id, or None."""
        matches = self.find_channels(run_id, role)
        return matches[0] if matches else None

    def read_waveform(self, run_id, channel, *, fs_hz=None):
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
            else physical_times(explicit_times, row)
        )
        frame = pd.DataFrame({"time": times, "values": values})
        frame.attrs = row.dropna().to_dict()
        if fs_hz is not None:
            frame = _resample_waveform(frame, fs_hz, explicit_times is not None)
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
            unit = meta.get("unit")
            if name in {"trans_x", "trans_y", "trans_z"}:
                source = "motion"
            elif _role_rank("airflow", name, unit) is not None:
                source = "airflow"
            elif _role_rank("belt", name, unit) is not None:
                source = "belt"
            elif _role_rank("ecg", name, unit) is not None:
                source = "ecg"
            elif _role_rank("capnogram", name, unit) is not None:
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

    def detect_respiration(self, run_id, *, channels=None, polarity="auto", **options):
        """Run unified multi-channel phrenic v0.7.0 detection on a run.

        When channels is omitted, discovers all usable respiratory and
        companion (ECG, PPG, SpO2, motion) channels on run_id. Returns
        (DetectionResult, channel_map) where channel_map maps phrenic
        sensor keys to HARP channel metadata dicts.
        """
        import numpy as np
        import phrenic
        from harp_adapters.wave import _decimate_for_detector, sensor_kind_for_channel

        rows = self.db.execute(
            "SELECT * FROM channels WHERE run_id = ? ORDER BY channel",
            [run_id],
        ).df()
        if rows.empty:
            raise KeyError(f"Run {run_id!r} has no channels")
        qc_pol = {}
        tables = {r[0] for r in self.db.execute("SHOW TABLES").fetchall()}
        if "sensor_qc" in tables:
            qc_rows = self.db.execute(
                "SELECT source_channel, polarity_evidence FROM sensor_qc WHERE run_id = ?",
                [run_id],
            ).df()
            if not qc_rows.empty:
                qc_pol = dict(zip(qc_rows["source_channel"], qc_rows["polarity_evidence"]))
        selected = list(channels) if channels is not None else rows["channel"].tolist()
        bundle = {}
        channel_map = {}
        inferred_polarity = polarity
        for ch_name in selected:
            match = rows[rows["channel"] == ch_name]
            if match.empty:
                match = rows[rows["standard_name"].str.lower() == str(ch_name).lower()]
            if match.empty:
                raise KeyError(f"Channel {ch_name!r} not found in run {run_id!r}")
            row = match.iloc[0]
            meta = row.dropna().to_dict()
            kind = sensor_kind_for_channel(row["channel"], meta)
            if kind is None or kind in bundle:
                continue
            wave = self.read_waveform(run_id, row["channel"])
            times = wave["time"].to_numpy(dtype=float)
            vals = wave["values"].to_numpy(dtype=float)
            fs = float(meta["fs_hz"])
            if (
                not np.isfinite(fs)
                or fs <= 0
                or not len(times)
                or not np.isfinite(times).all()
                or np.any(np.diff(times) <= 0)
                or not np.allclose(times - times[0], np.arange(len(times)) / fs, atol=0.05 / fs, rtol=0)
            ):
                continue
            if not np.isfinite(vals).any():
                continue
            pol_text = str(meta.get("polarity_evidence") or qc_pol.get(row["channel"]) or "").lower()
            if kind in {"airflow", "nasal_pressure"}:
                if "inspiration positive" in pol_text or "positive inspiration" in pol_text:
                    vals, _, _ = _flow_input(vals, meta, True)
                    if inferred_polarity == "auto":
                        inferred_polarity = 1
                elif "inspiration negative" in pol_text or "negative inspiration" in pol_text:
                    vals, _, _ = _flow_input(vals, meta, False)
                    vals = -vals
                    if inferred_polarity == "auto":
                        inferred_polarity = 1
                else:
                    vals, _, _ = _flow_input(vals, meta, True)
            elif kind in {"belt", "ac_belt", "rip", "rip_chest", "rip_abdomen"}:
                if "inspiration negative" in pol_text:
                    vals = -vals
                    meta["polarity_inverted"] = True
                    if inferred_polarity == "auto":
                        inferred_polarity = 1
                elif "inspiration positive" in pol_text and inferred_polarity == "auto":
                    inferred_polarity = 1
            det_sig, det_fs, det_t = _decimate_for_detector(vals, fs, float(times[0]), kind)
            bundle[kind] = (det_sig, det_fs, det_t)
            meta["detector_fs_hz"] = det_fs
            channel_map[kind] = meta
        if not bundle:
            raise ValueError(f"No usable regularly sampled respiratory channels found in run {run_id!r}")
        result = phrenic.detect_respiration(bundle, polarity=inferred_polarity, run_id=run_id, **options)
        return result, channel_map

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


def physical_times(samples, channel):
    import numpy as np
    import pandas as pd

    times = np.asarray(samples, dtype=float)
    scale = channel.get("time_scale")
    offset = channel.get("time_offset")
    if pd.notna(scale):
        times = times * float(scale) + (0.0 if pd.isna(offset) else float(offset))
    elif pd.notna(offset):
        times = times + float(offset)
    return times


def _resample_waveform(frame, target_fs, has_explicit_times):
    import numpy as np
    import pandas as pd

    if isinstance(target_fs, bool):
        raise ValueError("fs_hz must be a positive finite number")
    target = float(target_fs)
    if not math.isfinite(target) or target <= 0:
        raise ValueError(f"fs_hz must be a positive finite number, got {target_fs!r}")
    native_fs = float(frame.attrs["fs_hz"])
    if not math.isfinite(native_fs) or native_fs <= 0:
        raise ValueError(f"Cannot resample channel with invalid native fs_hz {native_fs!r}")
    if math.isclose(target, native_fs, rel_tol=1e-6, abs_tol=1e-9):
        return frame

    times = frame["time"].to_numpy(dtype=float)
    values = frame["values"].to_numpy(dtype=float)
    if not len(values):
        return frame
    if has_explicit_times and (
        not np.isfinite(times).all()
        or (len(times) > 1 and not np.allclose(np.diff(times), 1 / native_fs, atol=0.05 / native_fs, rtol=0))
    ):
        raise ValueError("fs_hz resampling requires a regularly sampled native clock")

    try:
        from scipy.signal import resample_poly
    except ImportError as exc:
        raise ImportError(
            "Resampling with fs_hz requires scipy (install scipy or the [complete] extra)"
        ) from exc

    ratio = Fraction(target / native_fs).limit_denominator(1000)
    actual_fs = native_fs * ratio.numerator / ratio.denominator
    finite = np.isfinite(values)
    if finite.all():
        resampled = resample_poly(values, ratio.numerator, ratio.denominator, padtype="line")
        out_times = times[0] + np.arange(len(resampled)) / actual_fs
    elif not finite.any():
        n_out = math.ceil(len(values) * ratio.numerator / ratio.denominator)
        resampled = np.full(n_out, np.nan, dtype=float)
        out_times = times[0] + np.arange(n_out) / actual_fs
    else:
        idx = np.arange(len(values), dtype=float)
        bridged = np.interp(idx, idx[finite], values[finite])
        resampled = resample_poly(bridged, ratio.numerator, ratio.denominator, padtype="line")
        out_times = times[0] + np.arange(len(resampled)) / actual_fs
        # Restore NaN wherever the target sample overlaps non-finite native samples.
        step = max(native_fs / actual_fs, 1.0)
        pos = (out_times - times[0]) * native_fs
        lo = np.clip(np.floor(pos - 0.5 * step).astype(int), 0, len(values) - 1)
        hi = np.clip(np.ceil(pos + 0.5 * step).astype(int) + 1, 1, len(values))
        prefix = np.concatenate(([0], np.cumsum(~finite, dtype=np.int64)))
        resampled[(prefix[hi] - prefix[lo]) > 0] = np.nan

    out = pd.DataFrame({"time": out_times, "values": resampled})
    attrs = frame.attrs.copy()
    attrs["native_fs_hz"] = native_fs
    attrs["fs_hz"] = float(actual_fs)
    attrs["n_samples"] = int(len(resampled))
    attrs["resampled"] = True
    out.attrs = attrs
    return out


def _flow_input(values, meta, inspiration_positive):
    raw_ev = meta.get("polarity_evidence")
    evidence = "" if raw_ev is None or (isinstance(raw_ev, float) and math.isnan(raw_ev)) else str(raw_ev).lower()
    if inspiration_positive is None:
        if "inspiration positive" in evidence or "positive inspiration" in evidence:
            inspiration_positive = True
        elif "inspiration negative" in evidence or "negative inspiration" in evidence:
            inspiration_positive = False
        else:
            raise ValueError("Flow orientation unknown; supply inspiration_positive=True or False")
    raw_unit = meta.get("unit")
    unit = "" if raw_unit is None or (isinstance(raw_unit, float) and math.isnan(raw_unit)) else str(raw_unit).lower()
    factor = {"l/s": 1.0, "ml/s": 0.001, "l/min": 1 / 60}.get(unit)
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
