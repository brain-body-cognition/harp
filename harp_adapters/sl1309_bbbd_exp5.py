"""BBBD Exp5 respiration, ECG and pupil supplement from already-local BIDS ZIP.

Standalone HARP with the existing bbbd source run IDs. Do not merge as an
independent cohort into a base HARP which already has BBBD runs.
"""
from collections import defaultdict
from pathlib import Path
import gzip,io,json,zipfile,re
import numpy as np
import pandas as pd
from harp_adapters.registry import Cohort
from harp_adapters.wave import save_record

COHORT=Cohort(
    name="bbbd",
    title="Brain, Body and Behavior Dataset Experiment 5 — paired pupil/respiration/ECG supplement",
    upstream="https://doi.org/10.5281/zenodo.24024314",
    access="CC BY 4.0 explicitly in BIDS dataset_description.json",
    layout="experiment5.zip from BBBD v1.2.0",
    module="sl1309_bbbd_exp5",
    role="48 readers, three instructional videos twice, attentive versus intervention; released 128Hz multimodal derivatives",
    version="BBBD Exp5 v1.2.0",
    licence="CC BY 4.0",
)
SUFFIX={"respiration":"_recording-respiration_physio.tsv.gz",
        "ecg":"_recording-ecg_physio.tsv.gz","pupil_area":"_pupil_eyetrack.tsv.gz"}
FIELDS={"respiration":("rawRespiration","mV","rawrespiration","chest belt tension"),
        "ecg":("rawECG","mV","rawecg","source ECG channel"),
        "pupil_area":("pupilSize","camera sensor pixels (area)","pupil_area","left pupil area")}


def stage(source_dir: Path,stage_dir: Path,workers: int=1):
    runs=[]
    p=source_dir/"experiment5.zip"
    with zipfile.ZipFile(p) as z:
        groups=defaultdict(dict)
        for n in z.namelist():
            for tag,suffix in SUFFIX.items():
                if n.endswith(suffix):
                    groups[Path(n).name[:-len(suffix)]][tag]=n
        if len(groups)!=288 or any(set(g)!=set(SUFFIX) for g in groups.values()):
            raise ValueError("Incomplete BBBD Exp5 modality inventory")
        for stem,g in sorted(groups.items()):
            m=re.fullmatch(r"sub-(\d+)_ses-(\d+)_task-stim(\d+)",stem)
            if not m:
                raise ValueError(stem)
            subj,ses,stim=m.groups()
            arrays={};meta={};starts=set();rates=set()
            for role,n in g.items():
                side=json.loads(z.read(n[:-7]+".json"))
                rates.add(float(side["SamplingFrequency"]));starts.add(float(side["StartTime"]))
                source_column,unit,std,measurement=FIELDS[role]
                if side["Columns"]!=[source_column]:
                    raise ValueError(f"{n}: unexpected column {side['Columns']}")
                with z.open(n) as fh,gzip.GzipFile(fileobj=fh) as reader:
                    v=pd.read_csv(reader,header=None,sep="\t",na_values=["n/a","NaN"]).iloc[:,0].to_numpy()
                arrays[role]=v
                meta[role]=dict(source_label=source_column,unit=unit,standard_name=std,
                   measurement=measurement,source_n_samples=len(v),source_member=n,
                   source_release_clock="BIDS SamplingFrequency and StartTime")
                if role=="pupil_area":
                    # Keep source zero values; the reader may decode this explicit missing code.
                    meta[role]["missing_code"]=0
            if rates!={128.0} or starts!={0.0}:
                raise ValueError(f"{stem}: differing released clocks {rates} {starts}")
            sizes={k:len(v) for k,v in arrays.items()}
            longest=max(sizes.values())
            if sizes["respiration"]!=sizes["ecg"]:
                raise ValueError(f"{stem}: respiration/ECG mismatch {sizes}")
            if longest-min(sizes.values())>128:
                raise ValueError(f"{stem}: >1s tail difference {sizes}; inspect before linking")
            # The three BIDS clocks share the supplied start; terminal length
            # differences are explicit. Pad only absent trailing slots, never resample or truncate.
            for role,v in arrays.items():
                arrays[role]=np.pad(v.astype(float),(0,longest-len(v)),constant_values=np.nan)
            condition="attentive" if ses=="01" else "intervention"
            key="exp5_"+stem
            runs.append(save_record(stage_dir,"bbbd",key,f"exp5sub{subj}",condition,
                {128:(arrays,meta)},"respiration",session=f"exp5sub{subj}_ses-{ses}",
                source="experiment5.zip::"+stem,quality="author-derived synchronized 128Hz BIDS grids; terminal missing padding",
                extract_breaths=False,polarity_evidence="chest belt tension, polarity undocumented",
                run_fields=dict(experiment=5,stimulus=stim,source_session=ses,
                    source_n_respiration=sizes["respiration"],source_n_ecg=sizes["ecg"],source_n_pupil=sizes["pupil_area"],
                    source_aligned_start_s=0,source_tail_padding_samples=longest-min(sizes.values()),
                    source_harp_run_id="bbbd_"+key)))
    return runs
