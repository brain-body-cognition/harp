"""Stetza & Kayser released 100 Hz preprocessed, paired trial traces.

Preserve every source participant and array, including source respiratory
phase and support mask. The release precedes the published 20-person analysis;
no final exclusion identities are inferred from participant count alone.
"""
from pathlib import Path
import numpy as np
from scipy.io import loadmat
from harp_adapters.registry import Cohort
from harp_adapters.wave import save_record

COHORT = Cohort(
    name="stetza_kayser",
    title="Stetza & Kayser — spontaneous perceptual reversals, respiratory and pupil signals",
    upstream="https://doi.org/10.5281/zenodo.17868201",
    access="Open Zenodo; MIT licence attached to software deposit, separate raw-data redistribution scope unconfirmed; local research",
    layout="Eye_data.mat and Resp_data.mat from Zenodo 17868201, V1.0",
    module="sl1309_stetza",
    role="Necker cube perceptual reversal trials; nasal thermistor, respiratory phase, preprocessed left pupil",
    version="V1.0 (preprint data; final paper DOI 10.1038/s41598-026-53388-5)",
    licence="MIT (software-deposit metadata); data redistribution scope unconfirmed",
)


def stage(source_dir: Path, stage_dir: Path, workers: int = 1):
    eye=loadmat(source_dir/"Eye_data.mat",simplify_cells=True)["test_Eye"]["Eye_data"]
    resp=loadmat(source_dir/"Resp_data.mat",simplify_cells=True)["test_Resp"]["Resp_data"]
    if len(eye)!=len(resp) or [e["SubjectID"] for e in eye]!=[r["SubjectID"] for r in resp]:
        raise ValueError("Respiration and eye participant identity/order mismatch")
    runs=[]
    for e,r in zip(eye,resp,strict=True):
        sid=str(r["SubjectID"])
        for block in range(4):
            E=np.asarray(e["Eye"][block])
            R=np.asarray(r["Resp"]["RespDispOn"][block])
            # Published MATLAB analysis pairs these same within-block indices.
            if E.shape!=(6,7801) or R.shape!=(6,3,7801):
                raise ValueError(f"Unexpected source dimensions for {sid}, block {block+1}")
            for trial in range(6):
                waves=dict(nasal_thermistor_z=R[trial,0,:], resp_cycle_mask=R[trial,1,:],
                           respiratory_phase_percent=R[trial,2,:], pupil_diameter_preprocessed=E[trial,:])
                meta={
                    "nasal_thermistor_z":dict(unit="z-score",standard_name="nasal_thermal",
                        source_label="RespDispOn col1",measurement="nasal thermistor (temperature surrogate of airflow), source bandpass 0.03–6 Hz and standardised"),
                    "resp_cycle_mask":dict(unit="source code 1/2",source_label="RespDispOn col2",
                        measurement="source cycle support mask; NaN outside accepted phase support"),
                    "respiratory_phase_percent":dict(unit="percent of respiratory cycle",source_label="RespDispOn col3",
                        measurement="source phase, 0–100 cycle convention; author paper reports 0/100 peak inhalation and 50 peak exhalation"),
                    "pupil_diameter_preprocessed":dict(unit="normalised source units",source_label="Eye",
                        standard_name="pupil_diameter",measurement="left pupil diameter, interpolated blinks, exponential detrend, 8 Hz low pass; 500→100 Hz source resampling; no physical scale"),
                }
                key=f"{sid}_block{block+1:02d}_trial{trial+1:02d}"
                runs.append(save_record(stage_dir,COHORT.name,key,sid,"bistable_necker_cube",
                    {100:(waves,meta)},"nasal_thermistor_z",
                    source=f"Resp_data.mat/Eye_data.mat::{sid}:block{block+1}:trial{trial+1}",
                    # Source array has 78.01 s; published visual presentation 75s.
                    # Origin is array index, not asserted stimulus onset.
                    quality="Published preprocessed paired arrays; source missingness and mask retained",
                    extract_breaths=False,polarity_evidence="thermistor, not calibrated airflow or volume; source phase retained",
                    run_fields=dict(source_block=block+1,source_trial=trial+1,
                        source_nominal_stimulus_duration_s=75,source_time_reference="released paired array index",
                        source_publication_final_n=20,source_archive_n=len(resp))))
    return runs
