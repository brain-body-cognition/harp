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
            "<source>/cases.csv[.gz] and <source>/trks.csv[.gz]; missing tracks are fetched from the open API into <source>/waveforms/",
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
            "soroka", "Soroka et al. 24-hour nasal airflow",
            "https://github.com/TimnaSoroka/identification_paper",
            "Author deposit; redistribution unconfirmed",
            "<source>/subj_*/{All,sleep}.mat with retest visits in <source>/subj_*/<visit>/",
            "harp_adapters.soroka", "24-hour bilateral nasal breathing and retest", "97-person author deposit",
            "Redistribution terms unconfirmed",
        ),
    )
}


def load_adapter(name: str):
    """Return the `stage(source_dir, stage_dir, workers=1)` callable for a cohort."""
    return import_module(COHORTS[name].module).stage
