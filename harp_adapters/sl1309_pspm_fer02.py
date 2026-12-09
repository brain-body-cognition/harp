"""PsPM-FER02 v1.1.0, Zenodo 5573760 (Zimmermann & Bach, 2020).

Stage raw WDQ and EyeLink samples, preserving the device clocks and marker
arrays. The release already trims each clock to the first event at 10 s.
A fitted affine map from matching marker events provides the common WDQ
time axis for the native EyeLink grid; no physiological signal is resampled.
Keep raw marker/Cogent records distinct from protocol-derived trial timing.
"""
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from io import BytesIO
import json
from pathlib import Path
import re
from zipfile import ZipFile

import numpy as np
import pandas as pd
from scipy.io import loadmat

from harp_adapters.registry import Cohort
from harp_adapters.wave import save_record

COHORT = Cohort(
    name="pspm_fer02",
    title="PsPM-FER02 — threat conditioning, reminder/extinction and return of fear",
    upstream="https://doi.org/10.5281/zenodo.5573760",
    access="Public Zenodo; CC BY 4.0",
    layout="Data.zip with Data/FER02_{wdq,pupil,cogent}_XX_snY.mat",
    module="sl1309_pspm_fer02",
    role="Repeated-day threat conditioning with native pupil, ECG, SCR and respiratory signal",
    version="Zenodo 5573760 v1.1.0 (2021-11-06)",
    licence="CC BY 4.0",
    access_tag="public_redistributable",
)

CHANNELS = {
    "resp": ("belt", "respiratory voltage signal; transducer type and polarity not documented"),
    "ecg": ("ecg", "ECG amplifier voltage"),
    "scr": ("scr", "skin conductance amplifier voltage"),
    "pupil_l": ("pupil_size_left", "left pupil diameter"),
    "pupil_r": ("pupil_size_right", "right pupil diameter"),
    "gaze_x_l": ("gaze_x_left", "left gaze horizontal"),
    "gaze_y_l": ("gaze_y_left", "left gaze vertical"),
    "gaze_x_r": ("gaze_x_right", "right gaze horizontal"),
    "gaze_y_r": ("gaze_y_right", "right gaze vertical"),
}
BLOCKS = {
    1: (("fear_acquisition", 42), ("fixation", 2)),
    2: (("reminder", 1), ("extinction", 32), ("fixation", 2)),
    3: (("reinstatement", 4), ("reextinction", 30), ("generalization", 3),
        ("reinstatement_startle", 4), ("reextinction_startle", 30), ("relearning", 30),
        ("fixation", 2)),
}
COGENT_BLOCK = {1: "fear_acquisition", 2: "extinction", 3: "reextinction"}
TRIAL_COLUMNS = ("trial_index", "block_number", "cs_type", "us_presence",
                 "key_response_id", "key_reaction_time", "key_response_correct")
CS_NAMES = {1: "CS_minus", 2: "CSa_plus", 3: "CSb_plus"}


def read_mat(z, member):
    return loadmat(BytesIO(z.read(member)), simplify_cells=True)


def source_stream(data, modality):
    """Return a common native grid and the original sparse marker array."""
    channels, meta, lengths, rates = {}, {}, set(), set()
    markers = None
    for item in data["data"]:
        header = item["header"]
        label = header["chantype"]
        samples = np.asarray(item["data"]).reshape(-1)
        if label == "marker":
            # A small number of source marker channels have timestamps but
            # no markerinfo struct. Retain the exact times and null labels.
            info = item.get("markerinfo")
            names = np.atleast_1d(info["name"]).astype(str) if info else [None]*len(samples)
            values = np.atleast_1d(info["value"]) if info else [None]*len(samples)
            markers = pd.DataFrame(dict(
                modality=modality,
                source_marker_index=np.arange(1, len(samples)+1),
                source_time_s=samples,
                source_name=names,
                source_value=values,
            ))
            continue
        if label not in CHANNELS:
            raise ValueError(f"{modality}: unexpected source channel {label}")
        if not len(samples):
            continue
        name, measurement = CHANNELS[label]
        unit = {"Volt": "V", "pixel": "px"}.get(header["units"], header["units"])
        channels[name] = samples
        meta[name] = dict(unit=unit, source_label=label, measurement=measurement,
                          source_unit=header["units"])
        lengths.add(len(samples))
        rates.add(float(header["sr"]))
    if len(lengths) != 1 or len(rates) != 1 or markers is None:
        raise ValueError(f"{modality}: inconsistent lengths/rates or absent marker data")
    if not np.isfinite(markers.source_time_s).all() or not (np.diff(markers.source_time_s) > 0).all():
        raise ValueError(f"{modality}: invalid source marker time order")
    rate, n = rates.pop(), lengths.pop()
    if rate != (1000 if modality == "wdq" else 500):
        raise ValueError(f"{modality}: unexpected native rate {rate}")
    duration = float(data["infos"]["duration"])
    if abs(duration - n / rate) > 1 / rate + 1e-7:
        raise ValueError(f"{modality}: sample count differs from source duration")
    return rate, channels, meta, markers


def clock_fit(wdq, pupil):
    """Fit EyeLink seconds to WDQ seconds using common actual marker onsets.

    A few source sessions start late or end early. Candidate offsets based on
    the first six marker coincidences let us recover a verified common
    segment without silently pairing mismatching event schedules.
    """
    w = wdq.source_time_s.to_numpy()
    p = pupil.source_time_s.to_numpy()
    minimum = min(len(w), len(p))
    def diagnose(wi, pi):
        if len(wi) < max(10, .9*minimum) or not np.all(np.diff(wi)>0):
            return {}
        slope, offset = np.polyfit(p[pi], w[wi], 1)
        residual = w[wi] - (offset+slope*p[pi])
        return dict(
            sync_wdq_markers=len(w), sync_pupil_markers=len(p), sync_matched_markers=len(wi),
            sync_offset_s=float(offset), sync_slope=float(slope),
            sync_max_abs_residual_s=float(np.max(np.abs(residual))),
            sync_rms_residual_s=float(np.sqrt(np.mean(residual**2))),
            sync_raw_max_abs_difference_s=float(np.max(np.abs(w[wi]-p[pi]))),
        )
    def valid(d):
        return d and abs(d["sync_slope"]-1) <= .001 and d["sync_max_abs_residual_s"] <= .05
    failed_diag = {}
    if len(w)==len(p):
        wi = pi = np.arange(len(w))
        d = diagnose(wi,pi)
        if valid(d):
            return d,wi,pi
        failed_diag = d
    candidates = []
    shifts = np.unique(np.r_[0., (w[:6,None]-p[None,:6]).ravel()])
    for shift in shifts:
        shifted = p+shift
        candidate = np.searchsorted(w, shifted)
        right = candidate.clip(0, len(w)-1)
        left = (candidate-1).clip(0, len(w)-1)
        nearest = np.where(np.abs(w[left]-shifted) < np.abs(w[right]-shifted), left, right)
        pi = np.flatnonzero(np.abs(w[nearest]-shifted) <= .2)
        wi = nearest[pi]
        d = diagnose(wi,pi)
        if valid(d):
            candidates.append((d,wi,pi))
    if candidates:
        return max(candidates,key=lambda x:(len(x[1]),-x[0]["sync_max_abs_residual_s"]))
    if failed_diag:
        failed_diag["sync_candidate_marker_count"] = failed_diag["sync_matched_markers"]
        failed_diag["sync_matched_markers"] = 0
    return failed_diag, np.array([], dtype=int), np.array([], dtype=int)


def add_grid(rate, waves, metadata, offset=0., slope=1., aligned=False):
    n = len(next(iter(waves.values())))
    source_clock = np.arange(n, dtype=float)/rate
    # Every sample stays on the original device grid; time_s is a coordinate
    # transformation for the EyeLink clock, not interpolation of measurements.
    waves["time_s"] = offset+slope*source_clock
    if aligned:
        waves["device_time_s"] = source_clock
        metadata["device_time_s"] = dict(unit="s", measurement="unaltered EyeLink local clock",
                                         source_label="sample index / 500 Hz")
    metadata["time_s"] = dict(unit="s", measurement="WDQ common time" if aligned else "device time")
    for m in metadata.values():
        m["start_s"] = offset
    return waves, metadata


def marker_block_names(day):
    return np.asarray([block for block, n in BLOCKS[day] for _ in range(n)])


def protocol_events(day, wdq, pupil, wi, pi, cogent):
    """Only use protocol ordinal labels when source marker counts support them."""
    events, trials = [], []
    wm = wdq.copy()
    wm["matched_pupil_label"] = None
    if len(wi):
        wm.loc[wi, "matched_pupil_label"] = pupil.iloc[pi].source_name.to_numpy()
    expected = marker_block_names(day)
    # A mismatched same-named pupil file invalidates the protocol/Cogent
    # assignment to WDQ. Preserve two independent source clocks instead.
    ordinal = (pupil is None or len(wi)>0)
    mapped_blocks = None
    if ordinal and len(wm)==len(expected):
        mapped_blocks = expected
    elif ordinal and pupil is not None and len(pupil)==len(expected) and len(wi)==len(wm):
        # The pupil stream contains two early markers absent in WDQ. Map the
        # complete pupil protocol order onto the verified common segment.
        mapped_blocks = np.empty(len(wm),dtype=object)
        mapped_blocks[wi] = expected[pi]
    else:
        ordinal = False
    if ordinal:
        wm["protocol_block"] = mapped_blocks
        last_names = wm.loc[wm.protocol_block.eq("fixation"),"matched_pupil_label"].dropna()
        if len(last_names) and not last_names.str.lower().eq("fix").all():
            ordinal = False
    if not ordinal:
        wm["protocol_block"] = None
    for r in wm.itertuples():
        label = r.matched_pupil_label
        kind = "wdq_trigger"
        if label:
            kind += "_" + str(label).lower()
        events.append((kind, r.source_time_s, 0.0))
    data = np.atleast_2d(cogent["data"])
    raw = pd.DataFrame(data, columns=TRIAL_COLUMNS)
    raw["marker_index"] = pd.Series([None]*len(raw), dtype="Int64")
    raw["onset_wdq_s"] = np.nan
    if ordinal:
        indices = np.flatnonzero(wm.protocol_block.eq(COGENT_BLOCK[day]))
        # Cogent contains 42/32/30 labeled CS trials only. Day 3 later
        # generalization/startle/relearning stimuli have markers, but not a
        # released CS identity or trial-level Cogent row.
        if len(indices)==len(raw):
            for j, ix in enumerate(indices):
                label = wm.iloc[ix].matched_pupil_label
                if label is not None and str(label).lower() != "cs":
                    ordinal = False
                    break
            if ordinal:
                raw["marker_index"] = indices+1
                raw["onset_wdq_s"] = wm.iloc[indices].source_time_s.to_numpy()
        else:
            ordinal = False
    for i, r in raw.iterrows():
        onset = r.onset_wdq_s if ordinal else None
        cs = CS_NAMES[int(r.cs_type)]
        trials.append(dict(
            trial_number=int(i+1), trial_type=cs,
            onset_s=onset, duration_s=4.0 if ordinal else None,
            block_number=int(r.block_number),
            response_accuracy=str(int(r.key_response_correct)),
            trial_source="Cogent trial labels + WDQ CS trigger ordinal" if ordinal else "Cogent trial labels (unmapped clock)",
            source_trial_index=int(r.trial_index), cs_type_code=int(r.cs_type),
            us_presence=int(r.us_presence), key_response_id=int(r.key_response_id),
            key_reaction_time_raw=float(r.key_reaction_time),
            key_response_correct=int(r.key_response_correct),
            protocol_block=COGENT_BLOCK[day], source_marker_index=int(r.marker_index) if ordinal else None,
        ))
        if ordinal:
            events.append((cs+"__cogent_label", onset, 0.0))
            if r.us_presence:
                events.append(("US_shock__protocol_scheduled", onset+3.5, .5))
    if ordinal:
        for block, n in BLOCKS[day]:
            t = wm.loc[wm.protocol_block.eq(block),"source_time_s"].to_numpy()
            if len(t):
                kind = "block_"+block+"__marker_span"+("_partial" if len(t)<n else "")
                events.append((kind, t[0], t[-1]-t[0]))
        if day==2:
            events.append(("CSa_plus_reminder__protocol_label", wm.source_time_s.iloc[0], 0.0))
    return events, trials, wm, raw, ordinal


def write_cogent(base, cogent, raw):
    raw.to_parquet(base/"cogent_trials.parquet", index=False)
    post = np.atleast_2d(cogent["postdata"])
    pd.DataFrame(post, columns=("response_order", "cs_type", "shock_expectancy_pct")).to_parquet(
        base/"cogent_postdata.parquet", index=False)
    schema = dict(dataKey=cogent["dataKey"], postdataKey=np.asarray(cogent["postdataKey"]).tolist(),
                  keymap=cogent["keymap"])
    (base/"cogent_schema.json").write_text(json.dumps(schema, ensure_ascii=False))


def stage_run(item, archive, stage_dir):
    person, day, files = item
    with ZipFile(archive) as z:
        wdq = read_mat(z, files["wdq"])
        cogent = read_mat(z, files["cogent"])
        pupil = read_mat(z, files["pupil"]) if "pupil" in files else None
    wrate, wwaves, wmeta, wm = source_stream(wdq, "wdq")
    grids = {wrate: add_grid(wrate, wwaves, wmeta)}
    key=f"sub-{person}_day{day}"
    participant=f"sub-{person}"
    sync = {}
    pi = wi = np.array([], dtype=int)
    pm = None
    if pupil is not None:
        prate, pwaves, pmeta, pm = source_stream(pupil, "pupil")
        sync, wi, pi = clock_fit(wm, pm)
        if len(wi):
            grids[prate] = add_grid(prate, pwaves, pmeta, sync["sync_offset_s"],
                                    sync["sync_slope"], aligned=True)
    paired = bool(len(wi))
    situation = "verified_affine_marker_alignment" if paired else (
        "pupil_missing" if pupil is None else "pupil_clock_unverified")
    events, trials, wm, raw, ordinal = protocol_events(day, wm, pm, wi, pi, cogent)
    if pm is not None:
        pm["matched_wdq_marker_index"] = pd.Series([None]*len(pm), dtype="Int64")
        if paired:
            pm.loc[pi, "matched_wdq_marker_index"] = wi+1
    condition = f"fear_conditioning_day_{day}"
    rid = save_record(
        stage_dir, COHORT.name, key, participant, condition, grids, "belt",
        events=events, trials=trials, session=key,
        source="Data.zip:"+files["wdq"]+(" & "+files["pupil"] if paired else ""),
        quality=f"PsPM raw release; {situation}; respiratory sensor/polarity undocumented",
        polarity_known="false", polarity_evidence="Source respiratory voltage; inspiration polarity undocumented",
        run_fields=dict(experiment_day=day, pupil_clock_alignment=situation,
                        protocol_ordinal_valid=ordinal, **sync),
    )
    base = stage_dir/rid
    wm.to_parquet(base/"wdq_markers.parquet", index=False)
    write_cogent(base, cogent, raw)
    if pm is not None and paired:
        pm["wdq_time_estimated_s"] = sync["sync_offset_s"]+sync["sync_slope"]*pm.source_time_s
        pm.to_parquet(base/"pupil_markers.parquet", index=False)
    ids=[rid]
    if pupil is not None and not paired:
        # Retain an unverified pupil clock as its own run. This prevents
        # accidental cross-device lag analyses on an assumed shared axis.
        pgrid = add_grid(prate, pwaves, pmeta)
        primary = next(name for name in pwaves if name.startswith("pupil_size_"))
        pupil_id = save_record(
            stage_dir, COHORT.name, key+"_pupil_only", participant, condition,
            {prate:pgrid}, primary, session=key, extract_breaths=False,
            source="Data.zip:"+files["pupil"],
            events=[("pupil_trigger_"+str(r.source_name).lower(), r.source_time_s, 0.) for r in pm.itertuples()],
            quality="EyeLink raw release; WDQ clock verification failed",
            run_fields=dict(experiment_day=day, pupil_clock_alignment="pupil_only_unverified", **sync),
        )
        pm.to_parquet(stage_dir/pupil_id/"pupil_markers.parquet", index=False)
        ids.append(pupil_id)
    return ids


def stage(source_dir: Path, stage_dir: Path, workers: int = 1) -> list:
    archive = source_dir / "Data.zip"
    sessions = {}
    pat = re.compile(r"FER02_(wdq|pupil|cogent)_(\d+)_sn([123])\.mat$")
    with ZipFile(archive) as z:
        for member in z.namelist():
            m = pat.match(Path(member).name)
            if m:
                modality, person, day = m.groups()
                sessions.setdefault((person, int(day)), {})[modality] = member
    if any(not {"wdq", "cogent"} <= set(files) for files in sessions.values()):
        raise ValueError("Raw FER02 sessions missing the expected WDQ/Cogent source")
    items = [(person, day, files) for (person, day), files in sorted(sessions.items())]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        return [rid for result in pool.map(partial(stage_run, archive=archive, stage_dir=stage_dir), items)
                for rid in result]
