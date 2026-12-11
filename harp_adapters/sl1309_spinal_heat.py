"""OpenNeuro ds004926 v1.3.1: released continuous physiology and pupil derivatives.

The publisher's pupil_dilation_epoch.m confirms that eye heat-event onsets
refer to sample indices on the 100 Hz grid (MATLAB one-based). Align the pupil
grid to the physiological sample grid from repeated matching heat markers,
never from waveform lengths or presumed simultaneous recording starts.
"""

from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

from harp_adapters.registry import Cohort
from harp_adapters.wave import save_record, stage_atomically

COHORT = Cohort(
    name="spinal_heat", title="Reliability of task-based fMRI in the dorsal horn of the human spinal cord",
    upstream="https://doi.org/10.18112/openneuro.ds004926.v1.3.1",
    access="CC0",
    layout="<source>/derivatives/sub-*/ses-*/physio/*_{physio,eyetrack,eyetrack_events}.tsv",
    module=__name__,
    role="Two consecutive days of spinal heat pain with respiration, ECG and pupil size",
    version="1.3.1", licence="CC0", access_tag="public_redistributable",
)

PHYSIO_FS = 1000.
PUPIL_FS = 100.
N_HEAT = 20
# Source heat markers agree to 1–2 ms in the pilot; permit two pupil samples
# of jitter beyond the fitted constant offset, flag all other recordings.
MAX_MARKER_ERROR_S = .020


def rising(x):
    return np.flatnonzero((x > 0) & np.r_[True, x[:-1] <= 0])


def eye_alignment(marker, n_eye, event_path):
    if not event_path.exists():
        return None, None, "eye event file missing"
    events = pd.read_csv(event_path, sep="\t")
    keep = events["event"].eq("heat")
    eye_sample = pd.to_numeric(events.loc[keep, "onset_eyetrackfile"], errors="coerce").to_numpy()
    eye_s = (eye_sample - 1.) / PUPIL_FS
    if (len(marker) != N_HEAT or len(eye_s) != N_HEAT or not np.isfinite(eye_s).all()
            or np.any(np.diff(eye_s) <= 0) or eye_s[0] < 0 or eye_s[-1] > (n_eye - 1) / PUPIL_FS):
        return None, None, f"heat marker count/order/range failed (physio={len(marker)}, eye={len(eye_s)})"
    delta = marker - eye_s
    start = float(np.median(delta))
    residual = delta - start
    alignment = pd.DataFrame(dict(
        event_number=np.arange(1, len(marker) + 1), reference_heat_s=marker,
        eye_heat_sample=eye_sample, eye_relative_heat_s=eye_s,
        eye_aligned_heat_s=eye_s + start, residual_s=residual,
    ))
    if np.max(np.abs(residual)) > MAX_MARKER_ERROR_S:
        return None, alignment, "nonconstant eye clock offset"
    return start, alignment, "aligned by 20 matching heat marks"


def scan_relative_heat(physio, events_path):
    """BIDS heat onsets have the scanner-start time reference (source sidecar).

    Use them only when the physiology TR channel verifies that its first
    sample is scan start and all 160 volumes are present on a 1.8-s grid.
    """
    tr = rising(physio.TR.to_numpy()) / PHYSIO_FS
    if not (len(tr) == 160 and np.allclose(tr, 1.8*np.arange(160), atol=.020, rtol=0)):
        return None
    if not events_path.exists():
        return None
    sidecar = json.loads(events_path.with_suffix(".json").read_text())
    if "start of the acquisition of the first volume" not in sidecar["onset"]["Description"]:
        return None
    events = pd.read_csv(events_path, sep="\t")
    starts = pd.to_numeric(events.loc[events.trial_type.eq("heat"), "onset"], errors="coerce").to_numpy()
    if not (len(starts) == N_HEAT and np.isfinite(starts).all() and np.all(np.diff(starts) > 0)):
        return None
    if starts[0] < 0 or starts[-1] >= len(physio) / PHYSIO_FS - 1.:
        return None
    return events.loc[events.trial_type.eq("heat")].copy()


def require_rate(path, expected):
    sidecar = json.loads(path.with_suffix(".json").read_text())
    match = re.match(r"([0-9.]+)\s*Hz", str(sidecar.get("SamplingFrequency", "")), re.IGNORECASE)
    if match is None or float(match.group(1)) != expected:
        raise ValueError(f"{path}: expected rate {expected}, got {sidecar.get('SamplingFrequency')}")


from harp_adapters.raw_source_trace import source_members

def process(physio_path: Path, stage_dir: Path, source_dir: Path):
    key = physio_path.name.removesuffix("_physio.tsv")
    person, day, _, acq, _ = key.split("_")
    pupil_path = physio_path.with_name(key + "_eyetrack.tsv")
    pupil_events = physio_path.with_name(key + "_eyetrack_events.tsv")
    require_rate(physio_path, PHYSIO_FS)
    physio = pd.read_csv(physio_path, sep="\t")
    assert set(physio.columns) == {"ecg", "resp", "Rpeak", "TR", "stim"}, (key, physio.columns)
    rising_heat = rising(physio.stim.to_numpy()) / PHYSIO_FS
    bids_path = source_dir / person / day / "func" / (key + "_events.tsv")
    bids_events = scan_relative_heat(physio, bids_path)
    bids_heat = bids_events.onset.to_numpy() if bids_events is not None else None
    trials = None
    if bids_events is not None:
        trials = bids_events.rename(columns={
            "trial_id": "trial_number", "onset": "onset_s", "duration": "duration_s",
            "temperature": "temperature_c", "reliabilityrun": "reliability_run",
            "TE": "echo_time_ms", "rating": "run_intensity_rating",
            "onset_scr": "scr_event_native_onset",
        })
        trials["trial_source"] = str(bids_path.relative_to(source_dir))
    event_heat = rising_heat
    grids = {
        PHYSIO_FS: (dict(
            respiration=physio.resp.to_numpy(), ecg=physio.ecg.to_numpy(),
            Rpeak=physio.Rpeak.to_numpy(), TR=physio.TR.to_numpy(), stim=physio.stim.to_numpy(),
        ), {
            "respiration": {"source_label": "resp", "unit": "a.u.", "measurement": "raw breathing belt (polarity unverified)"},
            "ecg": {"unit": "a.u.", "measurement": "MRI artefact-cleaned ECG"},
            "Rpeak": {"unit": "1", "measurement": "source R peak detection binary marker"},
            "TR": {"unit": "1", "measurement": "MRI volume-acquisition trigger"},
            "stim": {"unit": "1", "measurement": "heat stimulus trigger"},
        }),
    }
    audit = dict(source_physio=str(physio_path.relative_to(source_dir)),
                 n_physio=len(physio), eye_present=pupil_path.exists(),
                 n_heat_physio=int(len(rising_heat)), eye_status="eye trace missing",
                 heat_event_reference="physio stim edges")
    alignment = None
    pupil = None
    start = None
    if pupil_path.exists():
        require_rate(pupil_path, PUPIL_FS)
        pupil = pd.read_csv(pupil_path, sep="\t")
        assert set(pupil.columns) == {"pupil_size", "blinks", "artifacts_manual"}, (key, pupil.columns)
        start, alignment, status = eye_alignment(rising_heat, len(pupil), pupil_events)
        mask = (pupil.blinks.ne(0) | pupil.artifacts_manual.ne(0) | ~np.isfinite(pupil.pupil_size))
        audit.update(eye_status=status, direct_marker_status=status, n_eye=len(pupil), eye_origin_s=start,
                     pupil_flagged_fraction=float(mask.mean()))
        if alignment is not None:
            audit["max_marker_error_s"] = float(alignment.residual_s.abs().max())
        if start is None and bids_heat is not None:
            recovered, bids_alignment, bids_status = eye_alignment(bids_heat, len(pupil), pupil_events)
            audit["bids_fallback_status"] = bids_status
            if recovered is not None:
                # Source-trial timing and the pupil agree, while the stim
                # markers are absent or invalid; TR independently verifies
                # the scanner origin of the physiological grid.
                start, alignment = recovered, bids_alignment
                audit.update(eye_origin_s=start, eye_status="aligned by BIDS heat marks and verified scan TR origin",
                             max_bids_marker_error_s=float(alignment.residual_s.abs().max()),
                             heat_event_reference="BIDS onset; physiology scan TR verified")
                event_heat = bids_heat
        if start is not None:
            eye_meta = {
                "pupil_size": {"unit": "a.u.", "measurement": "source processed pupil size", "prefilter": "4 Hz low-pass; source blink interpolation"},
                "blinks": {"unit": "1", "measurement": "source automated blink flag"},
                "artifacts_manual": {"unit": "1", "measurement": "source manual artefact flag"},
            }
            for info in eye_meta.values():
                info["start_s"] = start
            grids[PUPIL_FS] = ({col: pupil[col].to_numpy() for col in pupil}, eye_meta)

    trace={"members":source_members(source_dir, {
        "physio":physio_path,"physio_sidecar":physio_path.with_suffix(".json"),
        "pupil":pupil_path,"pupil_sidecar":pupil_path.with_suffix(".json"),
        "pupil_events":pupil_events,"pupil_events_sidecar":pupil_events.with_suffix(".json"),
        "bids_events":bids_path,"bids_events_sidecar":bids_path.with_suffix(".json")}),
        "channels":{}, "events":{"origin":"archive_derived","operation":"derived",
        "description":"Heat onset from rising edges of source stim marker on 1000 Hz grid" if audit["heat_event_reference"]=="physio stim edges" else "Source BIDS heat onset on verified scan TR reference", "member_roles":["physio","physio_sidecar"] if audit["heat_event_reference"]=="physio stim edges" else ["bids_events","bids_events_sidecar","physio"]}}
    for channel,native,origin,desc in (
        ("respiration","resp","source_recorded","Raw breathing signal; no source preprocessing. HARP renames resp to respiration, numeric values unchanged."),
        ("ecg","ecg","source_derived","Source ECG cleaned with EEGLAB/FMRIB plug-in to remove MRI artefacts; HARP leaves distributed values unchanged."),
        ("Rpeak","Rpeak","source_derived","Source R-peak detection by MATLAB scripts with manual corrections when necessary; sidecar calls this peaks."),
        ("TR","TR","source_recorded","Source MRI volume-acquisition indicator; sidecar calls this trigger."),
        ("stim","stim","source_recorded","Source heat stimulus indicator; sidecar calls this heat.")):
        trace["channels"][channel]=dict(origin=origin,native_field=native,member_roles=["physio","physio_sidecar"],description=desc)
    if start is not None and pupil is not None:
        for channel,origin,desc in (
            ("pupil_size","source_derived","Source blink removal, manual artefact correction, linear interpolation, downsample to 100 Hz and 4 Hz low-pass filtering."),
            ("blinks","source_derived","EyeLink source automatic blink detection."),
            ("artifacts_manual","source_derived","Source manual artefact mask.")):
            trace["channels"][channel]=dict(origin=origin,native_field=channel,member_roles=["pupil","pupil_sidecar"],description=desc)
        trace["alignment"]=dict(origin="archive_derived",description=audit["eye_status"],
            member_roles=["pupil_events","pupil_events_sidecar","physio","physio_sidecar"]+(["bids_events","bids_events_sidecar"] if 'BIDS' in audit["eye_status"] else []),
            parameters={k:v for k,v in audit.items() if k in ("eye_origin_s","max_marker_error_s","max_bids_marker_error_s")})
    if trials is not None:
        trace["trials"]=dict(origin="source_reported",operation="standardised",description="Source BIDS heat trials; scanner-start clock verified by all 160 TR markers before use",member_roles=["bids_events","bids_events_sidecar","physio"])

    def write(out):
        rid = save_record(
            out, COHORT.name, key, person, f"heat {acq.removeprefix('acq-')}",
            grids, "respiration",
            events=[("heat", t, 1.) for t in event_heat],
            session=f"{person}_{day}", source=audit["source_physio"], trials=trials,source_trace=trace,
            polarity_known="false", polarity_evidence="Raw breathing belt (Dabbagh et al. 2024, doi:10.1162/imag_a_00273); sensor polarity and physical units undocumented",
        )
        base = out / rid
        (base / "pupil_alignment.json").write_text(json.dumps(audit, indent=2, allow_nan=False))
        if alignment is not None:
            alignment.to_parquet(base / "pupil_heat_clock_markers.parquet", index=False)
        # Keep an unmatched pupil trace as a native-grid supplementary array
        # without assigning it the physiology recording's time origin.
        if pupil is not None and PUPIL_FS not in grids:
            pupil.to_parquet(base / "unaligned_pupil_100Hz.parquet", index=False)
        return rid

    return stage_atomically(stage_dir, write)


def stage(source_dir: Path, stage_dir: Path, workers: int = 1):
    paths = sorted(source_dir.glob("derivatives/sub-*/ses-*/physio/*_physio.tsv"))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(lambda p: process(p, stage_dir, source_dir), paths))
