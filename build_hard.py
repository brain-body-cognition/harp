"""Compile immutable HARP domain staging into the shared HaRD contract.

The input is a source snapshot (either native adapter staging, or the pinned
historic HARP public release). The final archive contains only HaRD common
relations; waveform/breath tables are native and not re-extracted.
"""
import argparse
import collections
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import tempfile

import duckdb
import hard_data
import pyarrow as pa
import pyarrow.parquet as pq

HARD_DATA_REVISION = "de435ab5d29852017e9c61abdc411386c2a9846c"
HARD_DATA_FINGERPRINT = "a823ed8b01695088cd3f03be161bb2f81ff4bdb909647b49516d116f06610679"

from harp_adapters.resources import resource_path
from hard_data.sources import SourceRegistry, stable_id, canonical_json as enc, file_sha256 as file_hash

def uid(kind, *parts):
    return stable_id(kind, *parts, separator="-")

def clean(v):
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, str) and not v.strip():
        return None
    return v

def native_label(value, prefix):
    if re.fullmatch(prefix + r"-[A-Za-z0-9+]+", value):
        return value
    # Reversible encoding of an evidenced source person/session key, not a new person.
    return prefix + "-x" + value.encode().hex()

def doi(v):
    if not v:
        return None
    return re.sub(r"^https?://(?:dx\.)?doi\.org/", "", v).lower() if re.match(r"^(?:https?://(?:dx\.)?doi\.org/)?10\.\d+/", v) else None

def link(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)

def source_rows(source, name):
    p = source / "parquet" / (name + ".parquet")
    if not p.is_file():
        return []
    return [{k: clean(v) for k, v in r.items()} for r in pq.read_table(p).to_pylist()]

def compile_archive(source, destination, *, revision, waveform_base=None, version="0.7.0-hard1", distribution="private"):
    """Build a private HaRD release from a verified HARP native staging snapshot."""
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise FileExistsError(destination)
    if hard_data.__version__ != "0.3.0" or hard_data.SCHEMA_FINGERPRINT != HARD_DATA_FINGERPRINT:
        raise RuntimeError("Unexpected HaRD contract")
    correction = source / "volume-correction.json"
    if correction.is_file() and version == "0.7.0-hard1":
        raise ValueError("A volume-corrected candidate requires a distinct --version")
    snapshot = source_rows(source, "_harp_release")
    if not snapshot:
        raise ValueError("Source snapshot lacks release identity")
    snapshot = snapshot[0]
    src_files = {p.stem: p for p in (source / "parquet").glob("*.parquet")}
    required = {"datasets","participants","sessions","runs","channels","breaths","sensor_qc","events","trials"}
    if required - src_files.keys():
        raise FileNotFoundError(f"Missing native tables: {required - src_files.keys()}")
    rows = collections.defaultdict(list)
    origin_ids = {}
    access_by_ds = {}
    dataset_versions = {}
    study_ids = {}
    sources = SourceRegistry()
    def register_source(source_type, locator, dataset_id=None, publication_id=None,
                        rev=None, licence=None, access=None, sha=None):
        key = uid("source", source_type, locator, dataset_id, rev, publication_id)
        rec = dict(source_id=key, source_type=source_type, dataset_id=dataset_id,
                   publication_id=publication_id, revision=rev, licence=licence,
                   access=access or access_by_ds.get(dataset_id, "private"), sha256=sha)
        rec["url" if str(locator).startswith(("http://","https://")) else "local_ref"] = str(locator)
        sources.add(rec)
        return key

    root_source = register_source("manifest", "HARP snapshot:"+revision, rev=revision, access="private")
    table_sources = {name: register_source("archive_table", str(p.relative_to(source)),
                     rev=revision, sha=file_hash(p), access="private") for name,p in src_files.items()}
    ds_rows = source_rows(source, "datasets")
    if distribution not in {"private", "public"}:
        raise ValueError("Unknown distribution")
    if distribution == "public":
        if any(d.get("access") != "public_redistributable" for d in ds_rows):
            raise ValueError("Public distribution must contain only redistributable datasets")
        if any(d["dataset"] == "bidmc" for d in ds_rows) and not (source/"notices/bidmc.txt").is_file():
            raise ValueError("BIDMC modified-data notice is mandatory")
    study_lookup = {r["dataset"]:r for r in source_rows(source, "study_designs")}
    studies_specialist = []
    for d in ds_rows:
        ds = d["dataset"]
        access_by_ds[ds] = d["access"] or "unknown"
        design = study_lookup.get(ds, {})
        deposit_doi=doi(design.get("dataset_doi"))
        # A version/deposit DOI identifies this upstream snapshot. It is not
        # silently promoted into a stable dataset-concept DOI.
        snapshot_locator=("https://doi.org/"+deposit_doi) if deposit_doi else (d["citation"] or f"dataset:{ds}")
        src = register_source(
            "dataset", snapshot_locator, dataset_id=ds, rev=d["version"] or revision,
            licence=d["licence"], access=access_by_ds[ds])
        if d.get("citation") and d["citation"] != snapshot_locator:
            cite_src=register_source("citation_locator",d["citation"],dataset_id=ds,access=access_by_ds[ds])
            rows["source_links"].append(dict(from_source_id=src,to_source_id=cite_src,relation="IsReferencedBy"))
        ver = uid("dataset-version", ds, src, d["version"] or revision)
        origin_ids[ds], dataset_versions[ds] = src, ver
        rows["datasets"].append(dict(dataset_id=ds, name=ds))
        if d.get("role"):
            evdoc=uid("dataset-role-document",ds,revision)
            rows["evidence_documents"].append(dict(evidence_document_id=evdoc,source_id=table_sources["datasets"],
                hed_schema_version=hard_data.HED_REVISION,payload=enc({"source":"HARP dataset registry","dataset":ds})))
            rows["evidence_sources"].append(dict(evidence_document_id=evdoc,local_source_id="registry",source_id=table_sources["datasets"]))
            rows["assertions"].append(dict(assertion_id=uid("archive-role",ds,revision),entity_table="datasets",
                entity_key=enc({"dataset_id":ds}),evidence_document_id=evdoc,
                hed_evidence=enc([{"source":"registry","where":f"datasets row {ds}, role","quote":d["role"]}]),
                original_value=enc(d["role"]),basis="stated",status="accepted"))
        rows["dataset_versions"].append(dict(dataset_version_id=ver,dataset_id=ds,version=d["version"],source_id=src))
        rows["dataset_aliases"].append(dict(dataset_id=ds,archive_name="harp",source_namespace=ds,source_id=src))
        if design:
            study = uid("study", ds, design.get("primary_doi"), design["title"])
            study_ids[ds] = study
            rows["studies"].append(dict(study_id=study,title=design["title"]))
            rows["study_sources"].append(dict(study_id=study,source_id=src,relation="dataset"))
            if design.get("primary_doi"):
                pd = doi(design["primary_doi"])
                pub = uid("publication",pd)
                if not any(x["publication_id"]==pub for x in rows["publications"]):
                    rows["publications"].append(dict(publication_id=pub,doi=pd,url="https://doi.org/"+pd if pd else None))
                ps = register_source("publication",design["primary_doi"],publication_id=pub,access="public")
                rows["study_sources"].append(dict(study_id=study,source_id=ps,relation="primary_publication"))
            if design.get("population"):
                rows["populations"].append(dict(population_id=uid("population",study),study_id=study,
                    description=design["population"],eligibility=design.get("inclusion_exclusion"),
                    clinical_status=design.get("clinical_status"),setting=design.get("setting")))
            moved={"dataset","title","primary_doi","dataset_doi","population","inclusion_exclusion","clinical_status","setting"}
            studies_specialist.append(dict(dataset_id=ds,study_id=study,source_id=src,**{k:v for k,v in design.items() if k not in moved}))

    # Preserve participant-record keys, never promote an undocumented person.
    records, people, record_meta = {}, {}, {}
    for p in source_rows(source,"participants"):
        ds, native = p["dataset"],p["participant_id"]
        rec = uid("participant-record",dataset_versions[ds],native)
        verified = p.get("source_person")
        pid = native_label(str(verified),"sub") if verified else None
        key = (ds,native)
        records[key]=(rec,pid)
        extra={k:v for k,v in p.items() if k not in {"dataset","participant_id","source_person"} and v is not None}
        rows["participant_records"].append(dict(participant_record_id=rec,dataset_id=ds,participant_id=pid))
        rows["participant_record_keys"].append(dict(participant_record_key_id=uid("record-key",rec),
            participant_record_id=rec,dataset_version_id=dataset_versions[ds],
            source_namespace=ds,source_record=native,source_person=verified,
            source_id=table_sources["participants"],attrs_json=enc(extra)))
        if pid:
            # The source-coded values are preserved verbatim in record evidence;
            # canonical BIDS values are populated only for unambiguous labels.
            sx = str(p.get("sex") or "").casefold()
            sex = {"male":"male","female":"female","m":"male","f":"female","other":"other"}.get(sx)
            hd = str(p.get("handedness") or "").casefold()
            hand = {"right":"right","left":"left","ambidextrous":"ambidextrous"}.get(hd)
            age = p.get("age_years")
            if age is not None and age < 0: age=None
            row=dict(dataset_id=ds,participant_id=pid,age=age,sex=sex,handedness=hand)
            if (ds,pid) in people:
                for k in ("age","sex","handedness"):
                    if people[(ds,pid)][k] != row[k]: people[(ds,pid)][k]=None
            else: people[(ds,pid)]=row
    rows["participants"] = list(people.values())
    run_rows = source_rows(source,"runs")
    run_by_id = {r["run_id"]:r for r in run_rows}
    run_ds = {r["run_id"]:r["dataset"] for r in run_rows}
    record_ds = {p:ds for ds,p in records}
    sessions, native_sessions = {}, []
    session_ds={r["session_id"]:r["dataset"] for r in run_rows if r.get("session_id")}
    for s in source_rows(source,"sessions"):
        native, person = s["session_id"],s["participant_id"]
        ds=record_ds.get(person) or session_ds[native]
        rec,pid=records.get((ds,person),(None,None))
        sid=native_label(native,"ses") if pid else None
        sessions[native]=(ds,rec,pid,sid)
        if sid:
            rows["sessions"].append(dict(dataset_id=ds,participant_id=pid,session_id=sid))
        native_sessions.append(dict(recording_session_id=native,dataset_id=ds,
            participant_record_id=rec,session_id=sid,participant_id=pid,**{k:v for k,v in s.items() if k not in {"session_id","participant_id"}}))

    condition_rows = {(r["dataset"], r["condition"]):r for r in source_rows(source,"condition_designs")}
    conditions, specialist_conditions = {}, []
    experiments={}; experiment_by_condition={}
    for ds,label in sorted({(r["dataset"],r["condition"]) for r in run_rows if r.get("condition")}):
        if ds not in study_ids:
            # No claim of a published study: this is the documented source acquisition context.
            st=uid("study",ds,"source-acquisition")
            study_ids[ds]=st
            rows["studies"].append(dict(study_id=st,title=ds,study_type="source_acquisition"))
            rows["study_sources"].append(dict(study_id=st,source_id=origin_ids[ds],relation="dataset"))
        st=study_ids[ds]
        d=condition_rows.get((ds,label),{})
        # Explicit experiment prefixes are corroborated by the study registry,
        # not inferred from an arbitrary condition number.
        exp=None
        match=re.match(r"exp([1-5])\b",label)
        if ds in {"bbbd","perl2019"} and match:
            number=match.group(1)
            exp=experiments.get((ds,number))
            if exp is None:
                exp=experiments[(ds,number)]=uid("experiment",st,number)
                rows["experiments"].append(dict(experiment_id=exp,study_id=st,experiment_label="Experiment "+number))
            experiment_by_condition[(ds,label)]=exp
        task=uid("task",st,exp,d.get("task_name") or label)
        if not any(x["task_id"]==task for x in rows["tasks"]):
            rows["tasks"].append(dict(task_id=task,study_id=st,experiment_id=exp,task_name=d.get("task_name") or label,
                task_description=d.get("task_description"),instructions=d.get("instructions"),
                protocol_summary=d.get("protocol_summary")))
        cid=uid("condition",st,ds,label)
        conditions[(ds,label)]=cid
        rows["conditions"].append(dict(condition_id=cid,study_id=st,experiment_id=exp,task_id=task,dataset_id=ds,
            condition_label=label,source_condition=label,protocol_summary=d.get("protocol_summary")))
        if d:
            exclude={"dataset","condition","task_name","task_description","instructions","protocol_summary"}
            specialist_conditions.append(dict(condition_id=cid,dataset_id=ds,source_id=origin_ids[ds],
                **{k:v for k,v in d.items() if k not in exclude}))
    # Membership is the observed linked-person subset in this archive, not
    # a claim about enrolled/analysed N, independent samples, or recruitment.
    for ds,study in study_ids.items():
        members=[pid for d,pid in people if d==ds]
        if not members: continue
        design=study_lookup.get(ds,{})
        sample=uid("sample",study,"archive-linked-participants",dataset_versions[ds])
        rows["samples"].append(dict(sample_id=sample,study_id=study,sample_label="Archive respiratory participant subset",
            sample_role="archive_coverage",unit_of_analysis="participant",
            selection_rule=design.get("selection_rule") or design.get("reported_n")))
        rows["sample_members"].extend(dict(sample_id=sample,dataset_id=ds,participant_id=pid) for pid in members)
    # Exact factorial parameters documented by the source condition registry.
    # A repeated-measures role is not asserted unless source design evidence
    # establishes it; the recorded factor values themselves are unambiguous.
    for ds,field,unit in (("canterbury","peep_cmh2o","cmH2O"),("canterbury","simulated_dead_space_ml","mL"),
                          ("cpap","peep_cmh2o","cmH2O"),("cpap","breath_type",None)):
        if ds not in study_ids: continue
        factor=uid("factor",study_ids[ds],field)
        rows["factors"].append(dict(factor_id=factor,study_id=study_ids[ds],factor_name=field,
            variable_type="categorical",unit=unit,design_role="unknown"))
        known=set()
        for (d,label),cid in conditions.items():
            if d!=ds: continue
            raw=condition_rows.get((ds,label),{}).get("details")
            val=json.loads(raw).get(field) if raw else None
            if val is None: continue
            lev=uid("factor-level",factor,val)
            if lev not in known:
                rows["factor_levels"].append(dict(level_id=lev,factor_id=factor,level_label=str(val),
                    value=enc(val),unit=enc(unit) if unit is not None else None))
                known.add(lev)
            rows["condition_levels"].append(dict(condition_id=cid,level_id=lev))
    report_path=source/"completion-report.json"
    completion=json.loads(report_path.read_text()) if report_path.is_file() else {}
    trace_path=source/"source-traces.json"
    source_traces=json.loads(trace_path.read_text()) if trace_path.is_file() else {}
    # Original HARP acquisition manifests retain source member SHA256s from
    # the pinned acquisition. These are documented expected digests, not a
    # claim that this metadata-only migration reread every upstream asset.
    manifest_path=resource_path('sources/source_locations.csv')
    source_manifest={}; manifest_sid=None
    if manifest_path.is_file():
        with manifest_path.open() as f:
            source_manifest={(r['dataset'],r['path']):r for r in csv.DictReader(f)}
        manifest_sid=register_source('manifest','sources/source_locations.csv',sha=file_hash(manifest_path),access='private')
    members_path=resource_path('sources/shafiq_trials.csv')
    member_manifest={}; member_manifest_sid=None
    if members_path.is_file():
        with members_path.open() as f:
            member_manifest={r['archive_member']:r['member_sha256'] for r in csv.DictReader(f)}
        member_manifest_sid=register_source('manifest','sources/shafiq_trials.csv',sha=file_hash(members_path),access='private')
    source_by_run, observations, native_runs = {}, {}, []
    for r in run_rows:
        rid,ds=r["run_id"],r["dataset"]
        rec,pid=records.get((ds,r.get("participant_id")),(None,None))
        sess=sessions.get(r.get("session_id"))
        sid=sess[3] if sess and sess[1]==rec else None
        locator=r.get("source_path") or r["source_record"]
        directory=completion.get("datasets",{}).get(ds,{}).get("source_dir")
        receipt=None
        if directory and locator:
            root=Path(directory).resolve()
            candidate=(root/locator).resolve()
            if candidate.is_relative_to(root) and candidate.is_file():
                receipt=file_hash(candidate)
        prior=source_manifest.get((ds,locator),{}).get('sha256')
        member_doc=None
        if ds=='shafiq' and '#' in locator:
            prior=member_manifest.get(locator.split('#',1)[1]); member_doc=member_manifest_sid
        elif prior: member_doc=manifest_sid
        if receipt and prior and receipt!=prior:
            raise ValueError(f"Original source digest differs from acquisition manifest: {ds}/{locator}")
        src=register_source("recording",locator,dataset_id=ds,rev=revision,sha=receipt or prior)
        if member_doc:
            rows['source_links'].append(dict(from_source_id=src,to_source_id=member_doc,relation='IsDocumentedBy'))
        source_by_run[rid]=src
        rows["source_links"].append(dict(from_source_id=src,to_source_id=origin_ids[ds],relation="IsPartOf"))
        obs=uid("acquisition",dataset_versions[ds],rid)
        observations[rid]=obs
        rows["observation_units"].append(dict(observation_unit_id=obs,dataset_version_id=dataset_versions[ds],
            dataset_id=ds,participant_record_id=rec,participant_id=pid,session_id=sid,
            experiment_id=experiment_by_condition.get((ds,r.get("condition"))),unit_kind="run",source_id=src,native_record_key=enc({"run_id":rid,"source_record":r.get("source_record")})))
        cid=conditions.get((ds,r.get("condition")))
        if cid:
            rows["assignments"].append(dict(assignment_id=uid("assignment",obs,cid),condition_id=cid,
                observation_unit_id=obs,participant_record_id=rec,assignment_unit="run",
                assignment_status="observed",source_id=src,native_key=r["condition"]))
        excluded={"dataset","participant_id","session_id","condition","source_path","source_record","time_reference_id","time_zero"}
        native_runs.append(dict(dataset_id=ds,dataset_version_id=dataset_versions[ds],participant_record_id=rec,
            observation_unit_id=obs,source_id=src,recording_session_id=r.get("session_id"),condition_id=cid,
            **{k:v for k,v in r.items() if k not in excluded}))

    # Native clock names belong to each run. One reference may describe many
    # grids, so no fabricated single sampling frequency is attached to it.
    channel_rows=source_rows(source,"channels")
    ref_group=collections.defaultdict(list)
    for c in channel_rows:
        if c.get("time_reference_id"): ref_group[(c["run_id"],c["time_reference_id"])].append(c)
    ref_ids={}
    for r in run_rows:
        rid=r["run_id"]
        if r.get("time_reference_id"): ref_group.setdefault((rid,r["time_reference_id"]),[])
    ref_counts=collections.Counter(key for rid,key in ref_group)
    for (rid,key),members in ref_group.items():
        ref=key if ref_counts[key]==1 else uid("clock-reference",observations[rid],key)
        ref_ids[(rid,key)]=ref
        run=run_by_id[rid]
        origins={c["time_zero"] for c in members if c.get("time_zero")}
        if run.get("time_reference_id")==key and run.get("time_zero"): origins.add(run["time_zero"])
        rate={c["fs_hz"] for c in members if c.get("fs_hz") is not None}
        clocks={c["clock_id"] for c in members if c.get("clock_id")}
        regular=bool(members) and len(rate)==1 and next(iter(rate))>0 and len(clocks)==1 and all(not c.get("time_column") for c in members)
        rows["time_references"].append(dict(time_reference_id=ref,observation_unit_id=observations[rid],
            source_id=source_by_run[rid],native_reference_key=key,native_clock_key=next(iter(clocks)) if len(clocks)==1 else None,
            native_locator=run.get("waveform") or rid,origin_description="; ".join(sorted(origins)) or "native run time reference; source origin unspecified",
            time_unit="s",grid_kind="regular" if regular else None,fs_hz=next(iter(rate)) if regular else None))
    for x in native_runs:
        old=run_by_id[x["run_id"]].get("time_reference_id")
        x["time_reference_id"]=ref_ids.get((x["run_id"],old))

    # Each actual raw adapter names its original member assets explicitly. A
    # recording is not necessarily a single file (BIDMC headers/data/annotations,
    # separate physiology and pupil sources). Retain each member's source and SHA.
    components={}
    for rid, trace in source_traces.items():
        if rid not in source_by_run: continue
        ds=run_by_id[rid]["dataset"]
        components[rid]={}
        primary=run_by_id[rid].get("source_path") or run_by_id[rid].get("source_record")
        for member in trace.get("members",[]):
            if member["path"]==primary:
                sid=source_by_run[rid]
            else:
                sid=register_source("recording_component",member["path"],dataset_id=ds,rev=revision,sha=member["sha256"])
                rows["source_links"].append(dict(from_source_id=sid,to_source_id=origin_ids[ds],relation="IsPartOf"))
            components[rid][member["role"]]=sid
    # In the frozen BIDMC cohort the original acquisition manifest also names
    # data/annotation components per WFDB record. Register their expected SHA
    # even when source bytes are not present in the migration environment.
    bidmc_roles={'hea':'wfdb_header','dat':'wfdb_signal','breath':'annotation_wfdb','annotations':'annotation_csv'}
    by_record=collections.defaultdict(list)
    for (ds,_),member in source_manifest.items():
        if ds=='bidmc' and member['kind'] in bidmc_roles:
            by_record[member['record']].append(member)
    for rid,row in run_by_id.items():
        if row['dataset']!='bidmc' or rid in components: continue
        components[rid]={}
        for member in by_record.get(row['source_record'],[]):
            role=bidmc_roles[member['kind']]
            if member['path']==row.get('source_path'):
                sid=source_by_run[rid]
            else:
                sid=register_source('recording_component',member['path'],dataset_id='bidmc',rev=revision,sha=member['sha256'])
                rows['source_links'].append(dict(from_source_id=sid,to_source_id=origin_ids['bidmc'],relation='IsPartOf'))
            if manifest_sid: rows['source_links'].append(dict(from_source_id=sid,to_source_id=manifest_sid,relation='IsDocumentedBy'))
            components[rid][role]=sid
    native_channels=[]
    measured={}
    mapped_source_fields=set()
    for c in channel_rows:
        rid=c["run_id"]; ds=run_ds[rid]
        name=c.get("standard_name") or c["channel"]
        key=(ds,name,c.get("unit"),c.get("measurement"),c.get("transducer"))
        mid=measured.get(key)
        if not mid:
            mid=measured[key]=uid("measurement",*key)
            rows["measurements"].append(dict(measurement_id=mid,measurement_kind="acquired",
                dataset_id=ds,name=name,description=c.get("measurement"),unit=c.get("unit"),
                instrument=c.get("transducer"),observation_grain="waveform_sample"))
            rows["measurement_sources"].append(dict(mapping_id=uid("mapping",mid,table_sources["channels"]),
                measurement_id=mid,source_id=table_sources["channels"],native_table="channels",
                native_field="standard_name",source_unit=c.get("unit"),mapping_rule="same dataset, signal, unit and instrument"))
        ref=ref_ids.get((rid,c.get("time_reference_id")))
        declared=source_traces.get(rid,{}).get("channels",{}).get(c["channel"],{})
        roles=declared.get("member_roles",[])
        member_ids=[components.get(rid,{}).get(role) for role in roles]
        fallback=components.get(rid,{}).get('wfdb_signal') if c['channel']!='time_s' else components.get(rid,{}).get('wfdb_header')
        actual=next((sid for sid in member_ids if sid),fallback or source_by_run[rid])
        if not declared and fallback:
            declared={'native_field':c.get('source_label') or c['channel'],
                'description':'Original WFDB source member in pinned acquisition manifest; original source bytes not reread in this frozen migration.'}
        if declared and (mid,actual,declared.get("native_field")) not in mapped_source_fields:
            native_field=declared.get("native_field")
            rows["measurement_sources"].append(dict(mapping_id=uid("mapping",mid,actual,native_field),
                measurement_id=mid,source_id=actual,native_table="source_waveform",native_field=native_field,
                source_unit=c.get("unit"),mapping_rule=declared.get("description")))
            mapped_source_fields.add((mid,actual,native_field))
        native_channels.append(dict(measurement_id=mid,source_id=actual,
            time_reference_id=ref,**{k:v for k,v in c.items() if k!="time_reference_id"}))

    # Timed events use the shared relation, with source-specific kind/accuracy
    # and the original ordinal kept separately. Unplaceable events remain native.
    event_details=[]; unplaced=[]; placed_indices=[]; unplaced_indices=[]
    for idx,e in enumerate(source_rows(source,"events")):
        rid=e["run_id"]; key=e.get("time_reference_id") or run_by_id[rid].get("time_reference_id")
        ref=ref_ids.get((rid,key))
        eid=uid("event",observations[rid],e["event_number"])
        if ref is None or e.get("onset_s") is None or (e.get("duration_s") is not None and e["duration_s"] < 0):
            unplaced.append(dict(observation_unit_id=observations[rid],source_id=source_by_run[rid],native_time_reference_key=e.get("time_reference_id"),**{k:v for k,v in e.items() if k!="time_reference_id"})); unplaced_indices.append(idx); continue
        rows["events"].append(dict(event_id=eid,observation_unit_id=observations[rid],time_reference_id=ref,
            onset=e["onset_s"],duration=e.get("duration_s"),response_time=e.get("response_time_s"),
            source_id=source_by_run[rid]))
        placed_indices.append(idx)
        event_details.append(dict(event_id=eid,run_id=rid,event_number=e["event_number"],
            kind=e.get("kind"),response_accuracy=e.get("response_accuracy"),details=e.get("details")))

    # Trial context is an observation unit, not a second person or a condition
    # by default. Keep actual trial timing, response and source-grain natively.
    native_trials=[]
    for t in source_rows(source,"trials"):
        rid=t["run_id"]; ds=run_ds[rid]; parent=observations[rid]
        ob=uid("trial",parent,t["trial_number"],t.get("block_number"),t.get("trial_source"))
        run=run_by_id[rid]
        rec,pid=records.get((ds,run.get("participant_id")),(None,None))
        ss=sessions.get(run.get("session_id"))
        rows["observation_units"].append(dict(observation_unit_id=ob,dataset_version_id=dataset_versions[ds],
            dataset_id=ds,participant_record_id=rec,participant_id=pid,session_id=ss[3] if ss and ss[1]==rec else None,
            parent_observation_unit_id=parent,unit_kind="trial",experiment_id=experiment_by_condition.get((ds,run.get("condition"))),source_id=source_by_run[rid],
            native_record_key=enc({"trial_number":t["trial_number"],"block_number":t.get("block_number"),"source":t.get("trial_source")})))
        native_trials.append(dict(observation_unit_id=ob,dataset_id=ds,source_id=source_by_run[rid],
            **{k:v for k,v in t.items() if k!="dataset"}))

    for f in source_rows(source,"field_definitions"):
        ds=f["dataset"]
        if ds not in dataset_versions: continue
        src=register_source("field_dictionary",f.get("source_file") or "HARP field definitions",dataset_id=ds,rev=revision)
        rows["field_definitions"].append(dict(field_id=uid("field",ds,f["target_table"],f["json_container"],f["field_name"],f.get("source_file")),
            dataset_id=ds,source_id=src,**{k:v for k,v in f.items() if k!="dataset"}))
    # Retain the curation registry's exact field values and original locator,
    # without claiming paraphrases are verbatim paper quotations.
    for i,e in enumerate(source_rows(source,"study_evidence")):
        ds=e["dataset"]; scope=e.get("scope")
        if ds not in dataset_versions: continue
        doc=uid("evidence-document",revision,ds)
        src=register_source("curated_evidence", "parquet/study_evidence.parquet",dataset_id=ds,rev=revision)
        if not any(x["evidence_document_id"]==doc for x in rows["evidence_documents"]):
            rows["evidence_documents"].append(dict(evidence_document_id=doc,source_id=src,
                hed_schema_version=hard_data.HED_REVISION,payload=enc({"source":"HARP study_evidence","dataset":ds})))
            rows["evidence_sources"].append(dict(evidence_document_id=doc,local_source_id="registry",source_id=src))
        field=e.get("field")
        table="studies" if scope=="study" and ds in study_ids else "datasets"
        entity={"study_id":study_ids[ds]} if table=="studies" else {"dataset_id":ds}
        if scope and scope.startswith("condition:"):
            cid=conditions.get((ds,scope.split(":",1)[1]))
            if cid: table,entity="conditions",{"condition_id":cid}
        rows["assertions"].append(dict(assertion_id=uid("assertion",revision,ds,i),entity_table=table,
            entity_key=enc(entity),field_name=field if field in hard_data.SCHEMAS[table].names else None,
            evidence_document_id=doc,hed_evidence=enc([{"source":"registry","where":f"row {i+1}: {scope}/{field}",
                "quote":str(e.get("value") or "")}]),basis="stated",original_value=enc(e),status="accepted"))
    from harp_provenance import add_field_provenance
    add_field_provenance(rows,source,src_files,table_sources,source_by_run,native_channels,source_traces,components,run_by_id,observations,register_source,revision)
    for sid in table_sources.values():
        rows["source_links"].append(dict(from_source_id=sid,to_source_id=root_source,relation="IsPartOf"))
    from harp_adapters.citation_sources import add_citation_metadata
    add_citation_metadata(rows,origin_ids,register_source,uid)
    rows["source_links"]=list({(r["from_source_id"],r["to_source_id"],r["relation"]):r for r in rows["source_links"]}.values())
    rows["sources"]=sources.rows
    tables={n:hard_data.table(n,rs) for n,rs in rows.items()}
    del rows
    coverage={n:("present" if len(tables.get(n,[])) else "not_collected") for n in hard_data.TABLES if n not in {"releases","release_coverage"}}
    common=hard_data.release_tables(tables,release_id=uid("release",revision,version),archive_name="harp",
        version=version,distribution=distribution,manifest_source_id=root_source,coverage=coverage,revision=revision)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        stage=Path(tmp)/"release"; hard_data.write_release(stage,common)
        native=stage/"native";native.mkdir()
        # Native values keep the original Arrow arrays and physical types.
        # Canonical FKs are the shared string type; never infer an all-null
        # source field's type from Python records or normalise native values.
        def write_native(name,data,source_name,indices=None,renamed=None,empty_names=None):
            if not data and empty_names is None: return
            original=pq.read_table(src_files[source_name])
            if indices is not None: original=original.take(pa.array(indices,type=pa.int64()))
            renamed=renamed or {}
            arrays=[]; names=list(data[0]) if data else empty_names
            assert len(original)==len(data)
            for k in names:
                native_key=renamed.get(k,k)
                if k in {"dataset_id","dataset_version_id","participant_record_id","participant_id","session_id",
                         "condition_id","source_id","observation_unit_id","measurement_id","event_id","study_id","time_reference_id"}:
                    arrays.append(pa.array([r.get(k) for r in data],type=pa.string()))
                elif native_key in original.schema.names:
                    arrays.append(original[native_key])
                else:
                    fallback={"response_accuracy":pa.string(),"details":pa.string(),"kind":pa.string(),
                              "run_id":pa.string(),"event_number":pa.int64()}
                    arrays.append(pa.array([r.get(k) for r in data],type=fallback.get(k)))
            pq.write_table(pa.Table.from_arrays(arrays,names=names),native/(name+".parquet"),compression="zstd")
        write_native("runs",native_runs,"runs",renamed={"recording_session_id":"session_id"})
        write_native("recording_sessions",native_sessions,"sessions",renamed={"recording_session_id":"session_id"},
            empty_names=["recording_session_id","dataset_id","participant_record_id","session_id","participant_id"]+
            [k for k in pq.read_schema(src_files["sessions"]).names if k not in {"session_id","participant_id"}])
        write_native("channels",native_channels,"channels")
        write_native("event_details",event_details,"events",placed_indices,
            empty_names=["event_id","run_id","event_number","kind","response_accuracy","details"])
        write_native("unplaced_events",unplaced,"events",unplaced_indices,renamed={"native_time_reference_key":"time_reference_id"})
        write_native("trials",native_trials,"trials",
            empty_names=["observation_unit_id","dataset_id","source_id"]+
            [k for k in pq.read_schema(src_files["trials"]).names if k!="dataset"])
        study_indices={r["dataset"]:i for i,r in enumerate(source_rows(source,"study_designs"))}
        condition_indices={(r["dataset"],r["condition"]):i for i,r in enumerate(source_rows(source,"condition_designs"))}
        write_native("study_metadata",studies_specialist,"study_designs",[study_indices[r["dataset_id"]] for r in studies_specialist])
        labels={v:k for k,v in conditions.items()}
        write_native("condition_metadata",specialist_conditions,"condition_designs",[condition_indices[labels[r["condition_id"]]] for r in specialist_conditions])
        # Breath/QC/native detector output retains its original dense physical
        # payload, but the common clock FK must be canonical. Use DuckDB to
        # rewrite only that key without loading the large table into Python.
        db=duckdb.connect()
        db.register("refs",pa.Table.from_pylist([dict(run_id=k[0],native_reference_key=k[1],canonical_reference_id=v) for k,v in ref_ids.items()]))
        for name in ("breaths","sensor_qc","resp_events","sensor_events"):
            if name not in src_files: continue
            schema=pq.read_schema(src_files[name])
            if "time_reference_id" in schema.names and (any(k[1]!=v for k,v in ref_ids.items()) or schema.field("time_reference_id").type!=pa.string()):
                sql="SELECT b.* REPLACE (CAST(r.canonical_reference_id AS VARCHAR) AS time_reference_id) FROM read_parquet(?) b LEFT JOIN refs r ON (b.run_id=r.run_id AND b.time_reference_id=r.native_reference_key)"
                missing=db.execute("SELECT count(*) FROM read_parquet(?) b LEFT JOIN refs r ON (b.run_id=r.run_id AND b.time_reference_id=r.native_reference_key) WHERE b.time_reference_id IS NOT NULL AND r.canonical_reference_id IS NULL",[str(src_files[name])]).fetchone()[0]
                if missing: raise ValueError(f"{name}: {missing} unresolved native clock references")
                db.execute("COPY ("+sql+") TO ? (FORMAT PARQUET, COMPRESSION ZSTD)",[str(src_files[name]),str(native/(name+".parquet"))])
            else: link(src_files[name],native/(name+".parquet"))
        db.close()
        for folder in ("waveforms","notices","supplementary","provenance"):
            if (source/folder).exists():
                for path in (source/folder).rglob("*"):
                    if path.is_file(): link(path,stage/path.relative_to(source))
        waveform_files={str(p.relative_to(stage)):file_hash(p) for p in (stage/"waveforms").rglob("*.parquet")}
        frozen_manifest=source/"frozen-manifest.json"
        waveform_members=dict(waveform_files)
        if frozen_manifest.is_file():
            frozen=json.loads(frozen_manifest.read_text())
            entries=frozen.get("sha256") or frozen.get("files")
            if not isinstance(entries,dict):
                raise ValueError("Frozen data manifest does not describe members")
            for name, value in entries.items():
                if name.startswith("waveforms/"):
                    digest=value["sha256"] if isinstance(value,dict) else value
                    if not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest):
                        raise ValueError(f"Invalid source member digest: {name}")
                    if name in waveform_files and waveform_files[name] != digest:
                        raise ValueError(f"Waveform differs from frozen manifest: {name}")
                    waveform_members[name]=digest
            link(frozen_manifest,stage/"provenance/frozen-manifest.json")
        referenced={c["waveform"] for c in native_channels if c.get("waveform")}
        missing=referenced-waveform_members.keys()
        if distribution=="public" and (missing or (referenced-waveform_files.keys() and not waveform_base)):
            raise ValueError("Public waveform references require an authenticated source member manifest and immutable source base")
        assets={}
        meta={"source_revision":revision,"source_release":snapshot,"waveform_base":waveform_base,
              "hard_data_source_revision":HARD_DATA_REVISION,"hard_data_package_version":hard_data.__version__,
              "waveform_files":waveform_files,"waveform_members":waveform_members,"auxiliary_files":assets,
              "waveform_refs_without_digest":len(missing)}
        if correction.is_file():
            link(correction, stage/"provenance/volume-correction.json")
            meta["volume_correction"] = json.loads(correction.read_text())
            meta["auxiliary_files"]["provenance/volume-correction.json"] = file_hash(correction)
        if (source/"completion-report.json").is_file():
            meta["source_completion_report"]=json.loads((source/"completion-report.json").read_text())
        extensions={p.stem:p.relative_to(stage) for p in native.glob("*.parquet")}
        # These native per-trial extras join the canonical trial observation;
        # preserve their source columns and exact values, but not the old
        # archive dataset-ID dialect. Other supplementary source members are
        # untouched, since they are provenance rather than archive relations.
        trial_ids={(x["run_id"],x["trial_number"]):x["observation_unit_id"] for x in native_trials}
        for p in stage.glob("supplementary/*/trials_extra.parquet"):
            tbl=pq.read_table(p)
            if {"run_id","trial_number"}<=set(tbl.column_names):
                keys=zip(tbl["run_id"].to_pylist(),tbl["trial_number"].to_pylist())
                obs=pa.array([trial_ids[k] for k in keys],type=pa.string())
                if "observation_unit_id" not in tbl.column_names:
                    tbl=tbl.append_column("observation_unit_id",obs)
            if "dataset" in tbl.column_names:
                ds=tbl["dataset"].cast(pa.string())
                tbl=tbl.drop(["dataset"]).append_column("dataset_id",ds)
            target=native/f"trials_extra_{p.parent.name}.parquet"
            pq.write_table(tbl,target,compression="zstd")
            p.unlink()
            extensions[target.stem]=target.relative_to(stage)
        meta["auxiliary_files"]={str(p.relative_to(stage)):file_hash(p)
                for folder in ("notices","supplementary","provenance")
                for p in (stage/folder).rglob("*") if p.is_file()}
        hard_data.write_native_manifest(stage,extensions,metadata=meta)
        stage.rename(destination)
    return destination

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--revision",required=True);p.add_argument("--waveform-base")
    p.add_argument("--version",default="0.7.0-hard1")
    p.add_argument("--distribution", choices=("private","public"), default="private")
    a=p.parse_args();compile_archive(a.source,a.out,revision=a.revision,waveform_base=a.waveform_base,version=a.version,distribution=a.distribution)
if __name__=="__main__":main()
