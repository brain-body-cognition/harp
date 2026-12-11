"""Declarative catalogue of cohorts that researchers obtain directly and harmonise locally."""

from __future__ import annotations

from dataclasses import dataclass
from importlib import import_module


@dataclass(frozen=True)
class Cohort:
    name: str
    title: str
    upstream: str
    access: str
    layout: str
    module: str
    role: str
    version: str
    licence: str
    access_tag: str = "build_script_only"

    def dataset_row(self) -> dict:
        """Return the `datasets` table row added by a completed local run."""
        return dict(
            dataset=self.name,
            role=self.role,
            version=self.version,
            licence=self.licence,
            access=self.access_tag,
            citation=self.upstream,
        )


COHORTS = {
    cohort.name: cohort
    for cohort in (
        Cohort(
            "hcp", "HCP Young Adult physiology logs",
            "https://www.humanconnectome.org/study/hcp-young-adult",
            "HCP Open Access Data Use Terms through a ConnectomeDB account",
            "<source>/**/<subject>_3T_<scan>_Physio_log.txt[.gz]; retest files carry 'retest' in a folder or file name",
            "harp_adapters.hcp", "MRI rest, task, retest and diffusion belt and pulse",
            "HCP-YA unprocessed physiology", "HCP Open Access Data Use Terms",
        ),
        Cohort(
            "aabc", "Ageing Adult Brain Connectome Release 2 physiology",
            "https://balsa.wustl.edu/project?project=AABC2",
            "AABC Release 2 Data Use Terms",
            "<source>/<subject>_<V1-V4>_MR/unprocessed/<scan>/LINKED_DATA/PHYSIO/*.csv plus optional <source>/AABC_Release2_Non-imaging_Data-XL.csv",
            "harp_adapters.aabc", "lifespan ageing MRI rest and task physiology",
            "Release 2", "AABC Release 2 Data Use Terms",
        ),
        Cohort(
            "nki_rockland", "NKI-Rockland Sample open physiology",
            "https://fcp-indi.s3.amazonaws.com/index.html?prefix=data/Projects/RocklandSample/",
            "CC BY-NC 4.0 under the INDI NKI-RS data usage agreement",
            "<source>/participants.tsv, <source>/sub-*/sub-*_sessions.tsv and <source>/sub-*/ses-*/{func,dwi}/*_physio.{tsv.gz,json} from RawDataBIDSLatest",
            "harp_adapters.nki_rockland", "lifespan MRI rest, breath-hold and diffusion physiology (minors excluded)",
            "INDI RawDataBIDSLatest", "CC BY-NC 4.0 (INDI/NKI-RS)",
        ),
        Cohort(
            "vitaldb", "VitalDB perioperative waveforms",
            "https://doi.org/10.13026/czw8-9p62",
            "CC BY-NC-SA 4.0 open data terms",
            "Existing <source> directory (empty allowed); cases/trks tables and exact tracks are cached from the open API; missing tracks go into <source>/waveforms/",
            "harp_adapters.vitaldb", "perioperative capnography, ECG and PPG (zero recorded neuromuscular-blocker bolus)",
            "1.0.0", "CC BY-NC-SA 4.0",
        ),
        Cohort(
            "wand", "Cardiff WAND 7T session 6 physiology",
            "https://doi.org/10.12751/g-node.5mv3bf",
            "CC BY-SA 4.0 (upstream statements also name CC BY 4.0)",
            "<source>/participants.tsv and <source>/sub-*/ses-06/func/sub-*_ses-06_task-rest_physio.tsv LabChart exports",
            "harp_adapters.wand", "7T MRI belt, calibrated CO2/O2 and PPG (minors excluded)",
            "G-Node GIN 10.12751/g-node.5mv3bf", "CC BY-SA 4.0 / CC BY 4.0 (upstream conflict held as ShareAlike)",
            access_tag="public_sharealike",
        ),
        Cohort(
            "capnobase", "CapnoBase IEEE TBME respiratory rate benchmark",
            "https://doi.org/10.5683/SP2/NLB8IT",
            "Borealis Terms of Use without a redistribution grant",
            "<source>/*.mat (MATLAB v7.3 case files)",
            "harp_adapters.capnobase", "calibrated capnography and PPG benchmark",
            "Borealis v1.1", "Borealis custom Terms of Use (no redistribution grant)",
        ),
        Cohort(
            "lemon", "MPI-LEMON resting MRI physiology",
            "https://fcp-indi.s3.amazonaws.com/index.html?prefix=data/Projects/INDI/MPI-LEMON/",
            "INDI MPI-LEMON terms; physiology redistribution unverified",
            "<source>/sub-*/ses-*/func/*resp_physio.{tsv.gz,json} from the MRI_PERPHYS mirror",
            "harp_adapters.lemon", "resting MRI physiology", "INDI MPI-LEMON S3 physiology mirror",
            "Physiology redistribution terms awaiting verification",
        ),
        Cohort(
            "lmu_eeg", "LMU respiration and memory EEG",
            "https://doi.org/10.5282/ubm/data.596",
            "CC BY-NC-SA 4.0",
            "<source>/openData.zip or its extracted <source>/openData/P*_{obj,sce}/{loc,ret1,ret2}/ tree",
            "harp_adapters.lmu_eeg", "respiration and EEG during memory retrieval and localiser",
            "Open Data LMU 596", "CC BY-NC-SA 4.0",
        ),
        Cohort(
            "perez", "Perez et al. narrative attention physiology",
            "https://osf.io/mhvy7/",
            "OSF terms; redistribution unconfirmed",
            "<source>/RAW_RESP_Paris.mat and <source>/RAW_ECG_Paris.mat",
            "harp_adapters.perez", "narrative attention and distraction", "Paris source matrices",
            "OSF redistribution terms unconfirmed",
        ),
        Cohort(
            name="schaefer",
            title="Schaefer et al. (2025) Experiments 4–5 — breathing and pupil size",
            upstream="https://doi.org/10.1113/JP287205",
            access="CC BY 4.0; preprocessed data via article's OSF view-only link; raw on request",
            layout="data_exp4.mat and data_exp5.mat from OSF nk7zh",
            module="harp_adapters.sl1309_schaefer",
            role="controlled breathing and visual-auditory MRI tasks; derived respiratory phase and pupil size",
            version="2025 paper OSF data",
            licence="CC BY 4.0 (OSF node metadata)",
        ),
        Cohort(
            name="kluger",
            title="Kluger, Gross & Keitel (2024) — A Dynamic Link between Respiration and Arousal",
            upstream="https://doi.org/10.1523/JNEUROSCI.1173-24.2024",
            access="Public OSF ysb3g; no data licence specified; use locally",
            layout="preproc_rest.zip, preproc_deepnormal.zip, preproc_task.zip from OSF ysb3g",
            module="harp_adapters.sl1309_kluger",
            role="Continuous chest belt and right-eye pupil area during rest, breathing manipulation and visual task",
            version="2024 OSF data",
            licence="No data licence specified at OSF (MIT refers to analysis code only)",
        ),
        Cohort(
            name="spinal_heat", title="Reliability of task-based fMRI in the dorsal horn of the human spinal cord",
            upstream="https://doi.org/10.18112/openneuro.ds004926.v1.3.1",
            access="CC0",
            layout="<source>/derivatives/sub-*/ses-*/physio/*_{physio,eyetrack,eyetrack_events}.tsv",
            module="harp_adapters.sl1309_spinal_heat",
            role="Two consecutive days of spinal heat pain with respiration, ECG and pupil size",
            version="1.3.1", licence="CC0", access_tag="public_redistributable",
        ),
        Cohort(
            name="stetza_kayser",
            title="Stetza & Kayser — spontaneous perceptual reversals, respiratory and pupil signals",
            upstream="https://doi.org/10.5281/zenodo.17868201",
            access="Open Zenodo; MIT licence attached to software deposit, separate raw-data redistribution scope unconfirmed; local research",
            layout="Eye_data.mat and Resp_data.mat from Zenodo 17868201, V1.0",
            module="harp_adapters.sl1309_stetza",
            role="Necker cube perceptual reversal trials; nasal thermistor, respiratory phase, preprocessed left pupil",
            version="V1.0 (preprint data; final paper DOI 10.1038/s41598-026-53388-5)",
            licence="MIT (software-deposit metadata); data redistribution scope unconfirmed",
        ),
        Cohort(
            name="pspm_fer02",
            title="PsPM-FER02 — threat conditioning, reminder/extinction and return of fear",
            upstream="https://doi.org/10.5281/zenodo.5573760",
            access="Public Zenodo; CC BY 4.0",
            layout="Data.zip with Data/FER02_{wdq,pupil,cogent}_XX_snY.mat",
            module="harp_adapters.sl1309_pspm_fer02",
            role="Repeated-day threat conditioning with native pupil, ECG, SCR and respiratory signal",
            version="Zenodo 5573760 v1.1.0 (2021-11-06)",
            licence="CC BY 4.0",
            access_tag="public_redistributable",
        ),
        Cohort(
            name="pspm_doxmem2",
            title="PsPM-DoxMem2 — threat conditioning, reminder, retention and re-learning",
            upstream="https://doi.org/10.5281/zenodo.3460921",
            access="Zenodo public CC BY 4.0; corrected v1.0.1 (2019-09-25)",
            layout="v1.0.1/Data.zip from Zenodo 3460921; source subject IDs differ by version",
            module="harp_adapters.sl1309_pspm_doxmem2",
            role="Repeated-session respiration, ECG, SCR, EMG, pupil, gaze and task markers",
            version="1.0.1",
            licence="CC BY 4.0",
            access_tag="public_redistributable",
        ),
        Cohort(
            "soroka", "Soroka et al. 24-hour nasal airflow",
            "https://github.com/TimnaSoroka/identification_paper",
            "Author deposit; redistribution unconfirmed",
            "<source>/subj_*/{All,sleep}.mat with retest visits in <source>/subj_*/<visit>/",
            "harp_adapters.soroka", "24-hour bilateral nasal breathing and retest", "97-person author deposit",
            "Redistribution terms unconfirmed",
        ),
    )
}

LOCAL_COMPLETION_COHORTS = frozenset(COHORTS)

# Original public raw acquisition parsers, now routed through native staging.
for _name,_title,_citation,_licence in (
    ("cpap","CPAP respiratory perturbation","https://doi.org/10.13026/25q9-y416","CC BY 4.0"),
    ("peep","Step-PEEP respiratory perturbation","https://doi.org/10.13026/d767-e709","CC BY 4.0"),
    ("bidmc","BIDMC PPG and Respiration Dataset","https://physionet.org/content/bidmc/1.0.0/","ODC-By 1.0 plus accompanying modified-data notice"),
    ("shafiq","Shafiq respiratory measurements","https://doi.org/10.6084/m9.figshare.c.3258022.v1","CC0"),
):
    COHORTS[_name]=Cohort(_name,_title,_citation,_licence,
        "Source root and exact members listed in sources/source_locations.csv",
        f"harp_adapters.core_sources:stage_{_name}","dynamic_perturbations" if _name=="peep" else "sensor_physics",
        "v1" if _name=="shafiq" else "1.0.0",_licence,"public_redistributable")



def load_adapter(name: str):
    """Return the `stage(source_dir, stage_dir, workers=1)` callable for a cohort."""
    module,sep,entry=COHORTS[name].module.partition(":")
    return getattr(import_module(module),entry if sep else "stage")
