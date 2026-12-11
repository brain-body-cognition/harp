"""Current raw adapters for the four original, manifest-pinned public cohorts.

The original parsers verify native annotations and source identity. This module
routes their actual records through the current native staging writer, so the
ordinary raw-source command produces HaRD, not a v0.1 catalogue.
"""
from pathlib import Path
from functools import partial
import csv
import pandas as pd
from adapters import digest, impedance, venturi, shafiq
from harp_adapters.resources import resource_path
from harp_adapters.wave import save_record, stage_atomically

ROOT = Path(__file__).resolve().parents[1]
CALIBRATED = {"pressure_cmh2o":"cmH2O","flow_l_s":"L/s","volume_l":"L",
              "chest_mm":"mm","abdomen_mm":"mm"}
SHAFIQ = {"switch":"source sensor scale","belt":"source sensor scale",
          "ecg":"source sensor scale","nasal_thermal":"source sensor scale"}

def records(source_dir, dataset):
    manifest=pd.read_csv(resource_path("sources/source_locations.csv"),dtype=str,keep_default_na=False)
    rows=list(manifest[manifest.dataset==dataset].itertuples())
    present=[r for r in rows if (source_dir/r.path).is_file()]
    for r in present:
        if digest(source_dir/r.path)!=r.sha256:
            raise ValueError("Source checksum mismatch: "+r.path)
    if dataset=="bidmc":
        selected={r.record for r in present if r.kind=="hea"}
        expected=[r for r in rows if r.record in selected and r.kind in {"hea","dat","breath","annotations"}]
        absent=[r.path for r in expected if not (source_dir/r.path).is_file()]
        if absent: raise FileNotFoundError(f"Incomplete source recordings: {absent}")
        return impedance(present,source_dir)
    if dataset in {"cpap","peep"}: return venturi(present,source_dir,dataset)
    return shafiq([r for r in present if r.kind!="documentation"],source_dir,pd.read_csv(resource_path("sources/shafiq_trials.csv")))

def _stage(dataset,source_dir,stage_dir,workers=1):
    # Parsing is streaming and each record is staged atomically. The waveform
    # bytes, event times, identities, source quality and calibration are those
    # returned by the original acquisition parser.
    ids=[]
    for record in records(source_dir,dataset):
        wave=record["wave"]
        units=CALIBRATED if dataset in {"cpap","peep"} else SHAFIQ if dataset=="shafiq" else record.get("units",{})
        meta={name:{"unit":units.get(name,"s" if name=="time_s" else "source units")} for name in wave}
        phenotype={k:v for k,v in record.get("phenotype",{}).items() if pd.notna(v)}
        def write(out):
            return save_record(out,dataset,record["record"],record["person"],record["condition"],
                {record["fs"]:({k:wave[k].to_numpy() for k in wave},meta)},record["signal"],
                events=record["events"],phenotype=phenotype,
                session=record["record"] if dataset=="bidmc" else None,source=record["source"],
                quality=record.get("quality","source recording"),
                source_trace=record.get("source_trace"),
                flow=dataset in {"cpap","peep"})
        ids.append(stage_atomically(stage_dir,write))
    return ids

# Individual module entrypoints preserve the registry protocol.
stage_cpap=partial(_stage,"cpap")
stage_peep=partial(_stage,"peep")
stage_bidmc=partial(_stage,"bidmc")
stage_shafiq=partial(_stage,"shafiq")

