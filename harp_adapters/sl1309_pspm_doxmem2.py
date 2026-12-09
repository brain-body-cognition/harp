"""PsPM-DoxMem2 source MAT adapter, corrected Zenodo v1.0.1.

Read the original WDQ and EyeLink data on their separate native sampling
grids, and use matched CS event markers for explicit eye-to-WDQ clock
alignment. Retain the native marker times and Cogent trial codebook values;
US and startle times are protocol-derived from source trial flags. Source
subject identifiers differ between v1.0.0 and v1.0.1.
"""
from collections import defaultdict
from pathlib import Path
import io
import re
import zipfile

import numpy as np
import pandas as pd
from scipy.io import loadmat

from harp_adapters.registry import Cohort
from harp_adapters.wave import map_items, save_record, stage_atomically

COHORT = Cohort(
    name="pspm_doxmem2",
    title="PsPM-DoxMem2 — threat conditioning, reminder, retention and re-learning",
    upstream="https://doi.org/10.5281/zenodo.3460921",
    access="Zenodo public CC BY 4.0; corrected v1.0.1 (2019-09-25)",
    layout="v1.0.1/Data.zip from Zenodo 3460921; source subject IDs differ by version",
    module="sl1309_pspm_doxmem2",
    role="Repeated-session respiration, ECG, SCR, EMG, pupil, gaze and task markers",
    version="1.0.1",
    licence="CC BY 4.0",
    access_tag="public_redistributable",
)

FILES = re.compile(r"Data/DoxMem2_(wdq|pupil|cogent)_(\d+)_sn(\d+)\.mat")
CONDITIONS = {1: "acquisition", 2: "reminder", 3: "retention_relearning"}
CS_NAMES = {1: "CS_minus", 2: "CS_plus_reminded", 3: "CS_plus_not_reminded"}
CHANNELS = {
    "resp": ("resp", "thoracic respiratory excursion; source polarity undocumented"),
    "scr": ("scr", "skin conductance"),
    "ecg": ("ecg", "ECG"),
    "emg": ("emg", "orbicularis oculi EMG"),
    "snd": ("sound", "recorded startle sound channel; native analogue voltage"),
    "pupil_l": ("pupil_left", "pupil size; MAT labels diameter, paper describes area; not calibrated mm"),
    "pupil_r": ("pupil_right", "pupil size; MAT labels diameter, paper describes area; not calibrated mm"),
    "gaze_x_l": ("gaze_x_left", "gaze position"),
    "gaze_x_r": ("gaze_x_right", "gaze position"),
    "gaze_y_l": ("gaze_y_left", "gaze position"),
    "gaze_y_r": ("gaze_y_right", "gaze position"),
}


def read_mat(archive, name):
    if name is None:
        return {}
    return loadmat(io.BytesIO(archive.read(name)), simplify_cells=True,
                   variable_names=["infos", "data", "dataKey", "subject"])


def device_data(mat, device):
    """Return native channels and sparse marker table; no samples dropped."""
    if not mat:
        return {}, pd.DataFrame(columns=["device", "marker_index", "native_onset_s", "source_name", "source_value"]), []
    grids = {}
    marker_rows = []
    unmatched_metadata = []
    entries = mat["data"]
    if isinstance(entries, dict):
        entries = [entries]
    for channel in entries:
        hd = channel["header"]
        kind = hd["chantype"]
        values = np.atleast_1d(channel["data"]).ravel()
        if kind == "marker":
            info = channel["markerinfo"]
            names = np.atleast_1d(info["name"]).ravel()
            codes = np.atleast_1d(info["value"]).ravel()
            matched_metadata = len(values) == len(names) == len(codes)
            if not matched_metadata:
                # One v1.0.1 WDQ file has 45 marker times but only 43 uniform
                # names/values. It cannot be determined which times lack
                # metadata; preserve the unpaired original arrays verbatim.
                for field, array in (("name", names), ("value", codes)):
                    unmatched_metadata.extend(
                        dict(device=device, source_field=field, source_index=i,
                             source_value=str(value))
                        for i, value in enumerate(array, 1)
                    )
            for i, t in enumerate(values, 1):
                marker_rows.append(dict(
                    device=device, marker_index=i, native_onset_s=float(t),
                    source_name=str(names[i-1]) if matched_metadata else None,
                    source_value=float(codes[i-1]) if matched_metadata else None,
                    source_name_count=len(names), source_value_count=len(codes),
                    source_metadata_aligned=matched_metadata,
                ))
            continue
        name, measurement = CHANNELS[kind]
        if not len(values):
            continue
        fs = int(hd["sr"])
        waves, metadata = grids.setdefault(fs, ({}, {}))
        if waves and len(values) != len(next(iter(waves.values()))):
            raise ValueError(f"{device}: native {fs} Hz channel lengths differ")
        waves[name] = values
        finite = np.isfinite(values)
        nonzero = bool(np.any(values[finite] != 0))
        metadata[name] = dict(unit=str(hd["units"]), measurement=measurement,
                              source_label=kind, source_clock=device,
                              nonfinite_fraction=float(np.mean(~finite)),
                              zero_fraction=float(np.mean(values == 0)),
                              usable_waveform=bool(nonzero))
    marker = pd.DataFrame(marker_rows)
    return grids, marker, unmatched_metadata


def align_clocks(wdq_times, eye_times):
    """Matched ordinal CS markers; estimate affine offset/drift and residuals."""
    w, p = np.asarray(wdq_times, float), np.asarray(eye_times, float)
    aligned = len(w) == len(p) and len(w) > 0 and np.isfinite(w).all() and np.isfinite(p).all()
    aligned = aligned and np.all(np.diff(w) > 0) and np.all(np.diff(p) > 0)
    result = dict(eye_sync_status="unverified_marker_mismatch",
                  eye_sync_n_markers=0, eye_clock_offset_s=None,
                  eye_clock_scale=None, eye_sync_residual_rms_s=None,
                  eye_sync_residual_max_s=None, eye_sync_offset_only_max_s=None)
    if not aligned:
        return result
    if len(w) == 1:
        scale, offset = 1.0, w[0] - p[0]
        status = "single_marker_offset_only"
    else:
        scale, offset = np.polyfit(p, w, 1)
        status = "paired_CS_affine"
    err = w - (offset + scale * p)
    result.update(eye_sync_status=status, eye_sync_n_markers=len(w),
                  eye_clock_offset_s=float(offset), eye_clock_scale=float(scale),
                  eye_sync_residual_rms_s=float(np.sqrt(np.mean(err ** 2))),
                  eye_sync_residual_max_s=float(np.max(np.abs(err))),
                  eye_sync_offset_only_max_s=float(np.max(np.abs((w-p)-np.median(w-p)))))
    # A large residual or grossly inconsistent scale indicates erroneous
    # ordinal alignment; keep native times and do not silently force a fit.
    if len(w) > 1 and (np.max(np.abs(err)) > 0.1 or abs(scale - 1) > 0.01):
        result.update(eye_sync_status="unverified_marker_residual",
                      eye_clock_offset_s=None, eye_clock_scale=None)
    elif len(w) > 1 and np.max(np.abs(err)) > 0.01:
        result["eye_sync_status"] = "paired_CS_affine_marker_outlier"
    return result


def cogent_trials(mat, marks, duration_s):
    """Keep raw trial code values; classify onsets only if row count matches WDQ."""
    if not mat:
        return pd.DataFrame(), [], pd.DataFrame()
    data = np.atleast_2d(mat["data"])
    codebook = mat["dataKey"]
    if isinstance(codebook, dict):
        codebook = [codebook]
    names = [entry["column_type"] for entry in codebook]
    index = [int(entry["column_index"]) - 1 for entry in codebook]
    raw = pd.DataFrame(data[:, index], columns=names)
    raw.insert(0, "source_trial_row", np.arange(1, len(raw)+1))
    if len(raw) != len(marks) or not np.all(np.diff(marks) > 0):
        raw["wdq_native_CS_onset_s"] = np.nan
        return pd.DataFrame(), [], raw

    raw["wdq_native_CS_onset_s"] = np.asarray(marks, float)
    rows, events = [], []
    last_block = None
    for item, t in zip(raw.itertuples(index=False), marks, strict=True):
        t = float(t)
        cs = CS_NAMES.get(int(item.cs_type), f"CS_source_code_{item.cs_type:g}")
        row = dict(trial_number=int(item.source_trial_row), trial_type=cs,
                   onset_s=t, duration_s=4.0, block_number=int(item.block_number),
                   response_time_s=float(item.key_reaction_time),
                   response_accuracy=("correct" if item.key_response_correct == 1
                                      else "incorrect" if item.key_response_correct == 0 else None),
                   trial_source="Cogent row paired by ordinal to recorded WDQ CS onset; CS duration from protocol",
                   source_trial_index=item.trial_index, source_cs_type=item.cs_type,
                   source_us_presence=item.us_presence, source_st_presence=item.st_presence,
                   source_key_response_number=item.key_response_number,
                   source_key_response_id=item.key_response_id,
                   source_key_reaction_time=item.key_reaction_time,
                   source_key_response_correct=item.key_response_correct)
        rows.append(row)
        # CS onset is recorded. Duration and US/ST onsets are protocol-derived;
        # sound waveform is kept separately, not treated as an actual digital ST trigger.
        if 0 <= t and t + 4.0 <= duration_s:
            events.append((cs, t, 4.0))
        if item.block_number != last_block and 0 <= t <= duration_s:
            events.append((f"block_{int(item.block_number)}_first_CS", t, 0.0))
        last_block = item.block_number
        if item.us_presence == 1 and 0 <= t + 3.5 and t + 4.0 <= duration_s:
            events.append(("US_protocol", t + 3.5, 0.5))
        if item.st_presence == 1 and 0 <= t + 3.5 <= duration_s:
            # README and Cogent codebook disagree about sound duration (40 vs 50 ms).
            events.append(("ST_protocol", t + 3.5, 0.0))
    return pd.DataFrame(rows), events, raw


def convert(item):
    archive_path, stage_dir, person_id, session_number, files = item
    with zipfile.ZipFile(archive_path) as archive:
        wmat = read_mat(archive, files.get("wdq"))
        pmat = read_mat(archive, files.get("pupil"))
        cmat = read_mat(archive, files.get("cogent"))
    wdq, wdq_mark, wdq_extra = device_data(wmat, "WDQ")
    eye, eye_mark, eye_extra = device_data(pmat, "EyeLink")
    if len(wdq) != 1:
        raise ValueError("WDQ native grid is missing or ambiguous")
    wdq_rate = next(iter(wdq))
    wdq_values = wdq[wdq_rate][0]
    duration = len(wdq_values["resp"]) / wdq_rate
    sync = align_clocks(wdq_mark.native_onset_s, eye_mark.native_onset_s)
    eye_mark["wdq_aligned_onset_s"] = np.nan
    wdq_mark["wdq_aligned_onset_s"] = wdq_mark.native_onset_s
    wdq_mark["paired_marker_index"] = np.nan
    wdq_mark["wdq_pair_residual_s"] = np.nan
    eye_mark["paired_marker_index"] = np.nan
    eye_mark["wdq_pair_residual_s"] = np.nan

    if eye:
        if len(eye) != 1 or set(eye) & set(wdq):
            raise ValueError("EyeLink and WDQ native grids are ambiguous")
        eye_rate = next(iter(eye))
        evalues, emeta = eye[eye_rate]
        aligned = sync["eye_clock_offset_s"] is not None
        if not aligned:
            raise ValueError("Unverified EyeLink clock; retain original MAT rather than falsely sharing WDQ time")
        offset = sync["eye_clock_offset_s"]
        scale = sync["eye_clock_scale"]
        # Explicit affine time coordinates on WDQ clock, with native eye sample
        # index unchanged.
        length = len(next(iter(evalues.values())))
        evalues["time_s"] = offset + scale*np.arange(length, dtype=np.float64)/eye_rate
        emeta["time_s"] = dict(unit="s", source_label="HARP marker-based clock",
                               measurement="WDQ elapsed time")
        for metadata in emeta.values():
            metadata.update(start_s=offset, source_clock="EyeLink", clock_alignment_status=sync["eye_sync_status"])
        eye_mark["wdq_aligned_onset_s"] = offset + scale*eye_mark.native_onset_s
        eye_mark["paired_marker_index"] = wdq_mark.marker_index.to_numpy()
        wdq_mark["paired_marker_index"] = eye_mark.marker_index.to_numpy()
        eye_mark["wdq_pair_residual_s"] = wdq_mark.native_onset_s.to_numpy() - eye_mark.wdq_aligned_onset_s.to_numpy()
    else:
        sync["eye_sync_status"] = "no_eye_waveform"

    trials, events, raw_trials = cogent_trials(cmat, wdq_mark.native_onset_s.to_numpy(), duration)
    for t in wdq_mark.native_onset_s:
        if np.isfinite(t) and 0 <= t <= duration:
            events.append(("WDQ_CS_marker", t, 0.0))
    for t in eye_mark.wdq_aligned_onset_s:
        if np.isfinite(t) and 0 <= t <= duration:
            events.append(("EyeLink_CS_marker_aligned", t, 0.0))
    markers = pd.concat([wdq_mark, eye_mark], ignore_index=True)
    events.sort(key=lambda e: (e[1], e[0]))

    person = f"sub-{person_id:02d}"
    key = f"{person}_sn{session_number}"
    session = f"{person}_sn{session_number}"
    drug = cmat.get("subject", {}).get("drug")
    drug = int(drug) if drug is not None else None
    group = {0: "placebo", 1: "doxycycline"}.get(drug)
    pupil_present = any(metadata.get("usable_waveform", False)
                       for _, (_, mm) in eye.items()
                       for name, metadata in mm.items() if name in ("pupil_left", "pupil_right"))
    fields = dict(source_session_number=session_number, source_release="1.0.1",
                  pupil_signal_present=bool(pupil_present),
                  source_day2_drug_code=drug, day2_drug_group=group,
                  wdq_marker_count=len(wdq_mark), eyelink_marker_count=len(eye_mark),
                  marker_metadata_status="unpaired_source_label_vectors" if wdq_extra or eye_extra else "paired_source_label_vectors",
                  cogent_row_count=len(raw_trials), trial_alignment_status="ordinal_WDQ_CS"
                  if not trials.empty else "unverified_marker_mismatch",
                  **sync)

    def write(to):
        rid = save_record(to, COHORT.name, key, person, CONDITIONS[session_number],
                          {**wdq, **eye}, "resp", events=events, trials=trials,
                          session=session, source="; ".join(files.values()),
                          phenotype=dict(day2_drug_group=group, source_day2_drug_code=drug),
                          extract_breaths=True, polarity_known="false",
                          polarity_evidence="Source thoracic excursion; sensor sign and inspiration polarity undocumented",
                          quality="Native MAT source signals; NaNs and zeros retained",
                          run_fields=fields)
        folder = to / rid
        if not markers.empty:
            markers.to_parquet(folder / "source_markers.parquet", index=False, compression="zstd")
        if wdq_extra or eye_extra:
            pd.DataFrame(wdq_extra + eye_extra).to_parquet(folder / "source_unpaired_marker_metadata.parquet", index=False, compression="zstd")
        if not raw_trials.empty:
            raw_trials.to_parquet(folder / "source_cogent_trials.parquet", index=False, compression="zstd")
        return rid
    return stage_atomically(stage_dir, write)


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    archive_path = source_dir / "v1.0.1" / "Data.zip"
    if not archive_path.exists():
        raise FileNotFoundError(archive_path)
    groups = defaultdict(dict)
    with zipfile.ZipFile(archive_path) as archive:
        for name in archive.namelist():
            match = FILES.fullmatch(name)
            if match:
                device, person, session = match.groups()
                groups[int(person), int(session)][device] = name
    return map_items(convert, [(archive_path, stage_dir, person, session, files)
                               for (person, session), files in sorted(groups.items())], workers)
