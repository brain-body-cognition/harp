"""HARP's evidenced field semantics, expressed exclusively in HaRD provenance.

Native waveform and cycle tables retain their scientific grain. These are field
and scope declarations, not annotations duplicated across samples or breaths.
"""
from collections import defaultdict
import duckdb
import pyarrow.parquet as pq
from hard_data.sources import stable_id, canonical_json

# Units here distinguish a clock or dimensionless observation from a physical
# quantity conditional on documented sensor calibration. The historical nominal
# vt_l column is deliberately not silently changed by a provenance-only build.
DICTIONARY = {
    'channels': {
        'waveform': ('Waveform member containing the named source or processed signal; samples are native to that member.', None),
        'channel': ('Stored column name in the waveform member.',None),
        'source_label': ('Original distributed source channel label, where documented.',None),
        'standard_name': ('HARP harmonised signal name; does not establish calibration or acquisition method.',None),
        'unit': ('Documented source or decoded physical signal unit; source units are not a physical calibration.',None),
        'scale': ('Multiplicative conversion from stored digital values to documented physical units, when available.',None),
        'offset': ('Additive conversion from stored digital values to documented physical units, when available.',None),
        'fs_hz': ('Native sample frequency for this waveform channel.', 'Hz'),
        'n_samples': ('Number of values in the stored channel.', 'samples'),
        'start_s': ('Time of first sample on the named reference clock.', 's'),
        'time_column': ('Explicit stored sample-time column, if present; otherwise consult native regular grid.',None),
        'polarity_evidence': ('Source or archive evidence for signal orientation; not proof of physical calibration.',None),
        'measurement': ('Descriptive measurement family/source interpretation.',None),
        'calibration_evidence': ('Source-specific evidence for or against volumetric flow.',None),
        'calibration_source': ('Source locator for volumetric calibration claim.',None),
        'volumetric_flow_calibrated': ('Documented eligibility for physical flow and derived volume, not a signal quality decision.',None),
        'upstream_declared_unit': ('Original nominal source unit retained when unsupported physical labels are corrected.',None),
        'prefilter': ('Documented acquisition or upstream preprocessing filter.',None),
    },
    'breaths': {
        **{field:(meaning,'s') for field,meaning in {
           'start_s':'Extracted cycle start on the native time reference.', 'end_s':'Extracted cycle end on the native time reference.',
           'insp_start_s':'Extracted inspiratory onset, conditional on known/inferred phase orientation.', 'insp_peak_s':'Extracted inspiratory peak time.',
           'insp_end_s':'Extracted inspiratory end time.', 'exp_start_s':'Extracted expiratory onset.', 'exp_peak_s':'Extracted expiratory peak time.',
           'exp_end_s':'Extracted expiratory end time.', 'duration_s':'Duration of the extracted respiratory cycle.',
           'ti_s':'Extracted inspiratory duration; interpretation depends on polarity evidence.', 'te_s':'Extracted expiratory duration; interpretation depends on polarity evidence.',
           'peak_dwell_s':'Duration of estimated peak dwell.', 'trough_dwell_s':'Duration of estimated trough dwell.',
           'post_sigh_pause_s':'Detector-derived pause following a candidate sigh.',
           'start_s_hdi_lo':'Lower onset timing uncertainty bound.', 'start_s_hdi_hi':'Upper onset timing uncertainty bound.',
           'insp_end_s_hdi_lo':'Lower inspiratory end timing uncertainty bound.', 'insp_end_s_hdi_hi':'Upper inspiratory end timing uncertainty bound.'}.items()},
        'inst_rate_bpm': ('Instantaneous cycle rate, reciprocal duration expressed per minute.', 'breaths/min'),
        'excursion': ('Cycle excursion in sensor/source scale unless a documented physical transformation applies; not interchangeable across sensors.',None),
        'vt_l': ('Nominal tidal volume field from historical extractor. Litres are interpretable ONLY with documented calibrated volumetric airflow. Some archived uncalibrated columns have invalid litre interpretation; this provenance build preserves those values pending corrective re-extraction.', 'L (calibrated volumetric flow only)'),
        'integrated_signal_proxy': ('Integral from the historical or current detector on a non-volumetric airflow-like signal; detector scale × time, not litres. Compare only within compatible source/sensor/preprocessing.', None),
        'peak_signal_proxy_in': ('Inspiratory peak of a non-volumetric signal in detector scale, not L/s.', None),
        'peak_signal_proxy_ex': ('Expiratory peak of a non-volumetric signal in detector scale, not L/s.', None),
        'q_peak_in': ('Inspiratory peak flow, physical L/s only for documented calibrated volumetric flow; historical snapshots require calibration screening.', 'L/s (calibrated volumetric flow only)'),
        'q_peak_ex': ('Expiratory peak flow, physical L/s only for documented calibrated volumetric flow; historical snapshots require calibration screening.', 'L/s (calibrated volumetric flow only)'),
        'log_peak_flow_ratio': ('Dimensionless detector peak ratio; for uncalibrated signals this is a waveform shape proxy, not a physical flow ratio.', '1'),
        'duty_cycle': ('Extracted inspiratory fraction of cycle; phase orientation matters.', '1'),
        'ie_ratio': ('Extracted inspiratory/expiratory duration ratio; phase orientation matters.', '1'),
        'depth_ratio': ('Detector relative depth compared with its reference; dimensionless, not tidal volume.', '1'),
        'duration_ratio': ('Detector relative duration compared with its reference.', '1'),
        'is_sigh': ('Algorithmically detected candidate sigh under the extractor specification, not a manually confirmed clinical event.',None),
        'sigh_confidence': ('Algorithm-specific candidate sigh confidence.',None),
        'sigh_strength': ('Algorithm-specific candidate sigh strength.',None),
        'qc_pass': ('Extractor breath-level signal-quality decision; not a test of physiological quantity eligibility or calibration.',None),
        'polarity_known': ('Detector-recorded orientation status; true/inferred/unknown remain distinct.',None),
        'source_sensor': ('Sensor interpretation used by extractor, not independently verified physical calibration.',None),
        'extractor': ('Software that produced the extracted breath.',None),
        'extractor_version': ('Recorded version label of the breath extractor.',None),
    },
    'sensor_qc': {
        'source_quality': ('Curated source or recording-quality status supplied by adapter/source.',None),
        'polarity_evidence': ('Documented/inferred signal orientation evidence.',None),
        'qc_status': ('Detector run-level quality classification.',None),
        'qc_pass_fraction': ('Fraction of extracted breaths passing breath-level QC.','1'),
        'nonfinite_fraction': ('Fraction of nonfinite stored samples.','1'),
        'observed_fraction': ('Detector reported observation coverage.','1'),
        'clip_fraction': ('Fraction of detector-flagged clipped samples.','1'),
        'sqi_mean': ('Mean continuous detector signal-quality index.','1'),
        'sqi_p10': ('10th percentile of detector signal-quality index.','1'),
        'spectral_f0_bpm': ('Estimated spectral fundamental rate expressed in breaths per minute.','breaths/min'),
    },
    'events': {'onset': ('Placed event onset on the named reference clock. Source annotations and HARP-derived event times have distinct provenance.','s'),
               'duration': ('Placed event duration on the reference clock; unknown duration remains distinct from zero.','s')},
    'trials': {'onset_s': ('Trial onset on its documented source time reference.','s'),
               'duration_s': ('Source trial duration.','s'),
               'response_time_s': ('Source response-time observation, in seconds.','s'),
               'response_accuracy': ('Source response accuracy encoding; retain missingness.',None),
               'trial_source': ('Identified source trial file or extraction origin.',None)},
    'resp_events': {'onset_s': ('Detector candidate respiratory event onset.','s'),
                    'duration_s': ('Detector candidate respiratory event duration.','s'),
                    'kind': ('Algorithm-defined respiratory event category.',None)},
    'sensor_events': {'onset_s': ('Detector-defined sensor QC event onset.','s'),
                      'duration_s': ('Detector-defined sensor QC event duration.','s'),
                      'kind': ('Algorithm-defined sensor event category.',None)},
}


def add_field_provenance(rows, source, src_files, table_sources, source_by_run,
                         native_channels, traces, components, run_by_id, observations, register_source, revision):
    from hard_data import ProvenanceBuilder, declare_source_field, declare_derivation, define_field
    builder=ProvenanceBuilder(rows)
    def source_assert(table,field,sid,scope,origin,where,*,basis='stated',quote=''):
        declare_source_field(builder,entity_table=table,field_name=field,source_id=sid,
                             scope=scope,where=where,origin=origin,basis=basis,quote=quote)
    def derive(table,fields,inputs,scope,activity='derived',software=None,version=None,parameters=None,code=None):
        if not fields or not inputs: return
        declare_derivation(builder,activity_type=activity,entity_table=table,fields=fields,
            inputs=inputs,scope=scope,software=software,software_version=version,
            code_source_id=code,parameters=parameters)
    def inputs_for(rid,roles):
        return [{'source_id':components.get(rid,{}).get(role), 'locator':role} for role in roles if components.get(rid,{}).get(role)]
    def detector_inputs(rid):
        source_members=components.get(rid,{})
        roles=('wfdb_signal','wfdb_header') if 'wfdb_signal' in source_members else ('physio','physio_sidecar')
        found=[{'source_id':source_members[role],'locator':role} for role in roles if role in source_members]
        if not found: found=[{'source_id':source_by_run[rid]}]
        for item in found:
            item.update(entity_table='runs',entity_key=canonical_json({'run_id':rid}))
        return found
    # HARP's data dictionary is a documented field-level definition. Existing
    # source-specific definitions remain intact; do not replace source semantics.
    from pathlib import Path
    from hard_data.sources import file_sha256
    doc=register_source('field_dictionary','harp_provenance.py',sha=file_sha256(Path(__file__)),access='private')
    correction = source / 'volume-correction.json'
    if correction.is_file():
        import json
        correction_report = json.loads(correction.read_text())
        correction_id = register_source('curated_evidence','provenance/volume-correction.json',sha=file_sha256(correction),access='private')
        original_breaths = register_source('archive_table','https://huggingface.co/datasets/brain-body-cognition/harp-public/resolve/429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4/data/parquet/breaths.parquet',
            rev='429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4',sha=correction_report['source_table_sha256']['breaths.parquet'],access='public')
        derive('breaths',['vt_l','q_peak_in','q_peak_ex','integrated_signal_proxy','peak_signal_proxy_in','peak_signal_proxy_ex'],
            [{'source_id':original_breaths},{'source_id':correction_id}],{},'harmonised','HARP',parameters={'operation':'Physical eligibility correction of archived detector outputs; no timing replay; source classifier determines volumetric calibration','erratum_id':'HARP-E0026','original_values':'Unsupported fields retain exact old values in relative proxies; original full table remains immutable'})
    existing={(x['dataset_id'],x.get('target_table'),x['field_name']) for x in rows['field_definitions']}
    for ds in sorted({r['dataset'] for r in run_by_id.values()}):
        for table,fields in DICTIONARY.items():
            physical=pq.read_schema(src_files[table]).names if table in src_files else []
            if table=='events' and 'events' in src_files: physical=['onset','duration']
            for field,(description,unit) in fields.items():
                if field == "vt_l" and correction.is_file():
                    description = "Tidal volume in litres extracted from source-documented calibrated volumetric flow only; unsupported values are null."
                if field not in physical or (ds,table,field) in existing: continue
                # Define only fields that actually exist in this archive; source
                # applicability/observed coverage remains in the native relation.
                define_field(builder,dataset_id=ds,entity_table=table,field_name=field,long_name=field,
                    description=description,units=unit,source_id=doc,source_file='harp_provenance.py',evidence_tier='archive_definition')
    code_layout=register_source('code','channel_layout.py',access='private')
    if correction.is_file():
        for c in native_channels:
            if not c.get("calibration_evidence"):
                continue
            scope={"run_id":c["run_id"],"channel":c["channel"]}
            sid=register_source("calibration_evidence",c["calibration_source"],dataset_id=run_by_id[c["run_id"]]["dataset"],access="public") if c.get("calibration_source") else correction_id
            derive("channels",["calibration_evidence","volumetric_flow_calibrated"],[{"source_id":sid},{"source_id":correction_id}],scope,"harmonised","HARP",parameters={"operation":"source instrument eligibility, independent of detector QC","erratum_id":"HARP-E0026"})
            if c.get("upstream_declared_unit") and c.get("unit")=="source units":
                key=scope
                declare_source_field(builder,entity_table="channels",field_name="unit",source_id=correction_id,key=key,where="HARP-E0026: nominal historical unit retained but not physically calibrated",origin="correction_evidence",original_value=c["upstream_declared_unit"],basis="inferred")
                declare_derivation(builder,activity_type="corrected",entity_table="channels",fields=["unit"],key=key,inputs=[{"source_id":correction_id},{"source_id":table_sources["channels"]}],software="HARP",parameters={"operation":"physical label corrected; waveform samples and numerical decoding unchanged","erratum_id":"HARP-E0026"})
    # Historical waveform origins are not assumed to be acquired raw signals.
    # Group identical measurement definitions: no per-sample or per-breath claims.
    by_measurement=defaultdict(list)
    for c in native_channels: by_measurement[c['measurement_id']].append(c)
    for measurement,group in by_measurement.items():
        traced=[c for c in group if traces.get(c['run_id'],{}).get('channels',{}).get(c['channel'])]
        remaining=[c for c in group if c not in traced and not (c['channel']=='time_s' and traces.get(c['run_id'],{}).get('clock'))]
        for c in traced:
            rid=c['run_id']; detail=traces[rid]['channels'][c['channel']]
            role_ids=inputs_for(rid,detail.get('member_roles',[]))
            if not role_ids: continue
            scope={'run_id':rid,'channel':c['channel']}
            # Source description is paraphrased in the locator, not a false quotation.
            evidence=role_ids[-1]['source_id'] if len(role_ids)>1 else role_ids[0]['source_id']
            source_assert('channels','waveform',evidence,scope,detail['origin'],
                f"{detail.get('native_field')}: {detail.get('description')}")
            if c.get('source_label')==detail.get('native_field'):
                source_assert('channels','source_label',role_ids[0]['source_id'],scope,'source_reported',f"Distributed column/channel label: {detail.get('native_field')}")
            else:
                derive('channels',['source_label'],role_ids,scope,'harmonised','HARP',parameters={'operation':'normalise source label','original_label':detail.get('native_field')})
            if detail.get('operation')=='calibrated':
                source_assert('channels','unit',evidence,scope,'source_reported','WFDB header physical unit for this source channel')
                derive('channels',['waveform'],role_ids,scope,'harmonised','wfdb',parameters={
                    'operation':'physical_calibration','native_field':detail.get('native_field'),**detail.get('parameters',{})})
        if remaining:
            # Archive measurement metadata establishes what is distributed, not
            # necessarily how the source produced it. Explicit upstream derived
            # Auricle measures are separately identified in original adapter metadata.
            c=remaining[0]; ds=run_by_id[c['run_id']]['dataset']; description=c.get('measurement') or ''
            known_derived=ds=='auricle' and description.startswith('derived ')
            scope={'measurement_id':measurement} if not traced else None
            scopes=[scope] if scope is not None else [{'run_id':x['run_id'],'channel':x['channel']} for x in remaining]
            for where in scopes:
                source_assert('channels','waveform',table_sources['channels'],where,
                    'source_derived' if known_derived else 'source_unspecified',
                    f"HARP native metadata: {c.get('source_label') or c['channel']}; {description or 'upstream processing not specified'}",
                    basis='inferred' if known_derived else 'stated')
        # HARP applies a channel-name mapping independent of how samples were
        # acquired. Scaling metadata describes decoder operation rather than
        # proving physiological calibration.
        scope={'measurement_id':measurement}
        derive('channels',['standard_name'],[{'source_id':table_sources['channels'],'locator':'source_label, channel, standard_name'}],scope,
            'harmonised','HARP channel_layout',code=code_layout,
            parameters={'operation':'channel naming','numeric_samples_changed':False})
        calibrated=[c for c in group if c.get('scale') is not None and c.get('offset') is not None]
        # Stored native waveform itself is unchanged; only the physical decoding
        # metadata has been standardised. This is not a litre calibration claim.
        scopes=[scope] if len(calibrated)==len(group) else [{'run_id':c['run_id'],'channel':c['channel']} for c in calibrated]
        for cal_scope in scopes:
            if not calibrated: continue
            derive('channels',['scale','offset'],[{'source_id':table_sources['channels'],'locator':'scale, offset, unit'}],cal_scope,
                'harmonised','HARP physical_values',parameters={'operation':'decode stored native samples when scale and offset are documented','formula':'physical = digital * scale + offset','does_not_establish':'physiological tidal volume calibration'})
    # Explicit original annotation / distributed derivative / HARP alignment
    # declarations for actual-adapter source components.
    for rid,trace in traces.items():
        if rid not in source_by_run: continue
        if trace.get('clock'):
            t=trace['clock']; derive('channels',['waveform'],inputs_for(rid,t['member_roles']),
                {'run_id':rid,'channel':'time_s'},'derived','HARP',parameters={'operation':t['description']})
        if trace.get('events'):
            t=trace['events']; inps=inputs_for(rid,t['member_roles'])
            # native event_details has run_id; shared events scope is the actual
            # run acquisition identifier, not a fictitious run_id column.
            observation=observations.get(rid)
            if observation:
                scope={'observation_unit_id':observation}
                if t['origin']=='source_derived' and inps:
                    source_assert('events','onset',inps[0]['source_id'],scope,'source_derived',t['description'])
                derive('events',['onset','duration'],inps,scope,'harmonised' if t['origin']=='source_derived' else 'derived','HARP',parameters={'operation':t['description']})
        if trace.get('alignment'):
            t=trace['alignment']; inps=inputs_for(rid,t['member_roles'])
            for channel in ('pupil_size','blinks','artifacts_manual'):
                if channel in trace.get('channels',{}):
                    derive('channels',['start_s'],inps,{'run_id':rid,'channel':channel},'derived','HARP pupil heat-marker alignment',parameters={'operation':t['description'],**t.get('parameters',{})})
        if trace.get('trials'):
            t=trace['trials']; inps=inputs_for(rid,t['member_roles'])
            if inps:
                for field,native in [('trial_number','trial_id'),('trial_type','trial_type'),('onset_s','onset'),('duration_s','duration')]:
                    source_assert('trials',field,inps[0]['source_id'],{'run_id':rid},'source_reported',f'BIDS events.tsv column {native}; source scan clock independently verified')
                derive('trials',['trial_number','onset_s','duration_s'],inps,{'run_id':rid},'harmonised','HARP',parameters={'operation':t['description']})
                extras=source/'supplementary/spinal_heat/trials_extra.parquet'
                if extras.is_file():
                    fields=pq.read_schema(extras).names
                    for field,native in [('temperature_c','temperature'),('reliability_run','reliabilityrun'),('patch','patch'),('echo_time_ms','TE'),('scr_event_native_onset','onset_scr'),('run_intensity_rating','rating')]:
                        if field in fields:
                            source_assert('trials_extra_spinal_heat',field,inps[0]['source_id'],{'run_id':rid},'source_reported',f'BIDS events.tsv source field {native}; archive retains the source value')
    # Previously corrected values, supported by permanent source audits and
    # verified against the actual current archived field. No new correction is
    # applied in this build. Original values in evidence remain separately
    # traceable for the exact affected field/record.
    from harp_adapters.resources import resource_path
    errata_path=resource_path('sources/errata/issues.yaml')
    if errata_path.is_file():
        from hard_data.sources import file_sha256
        errata=register_source('curated_evidence','sources/errata/issues.yaml',access='private',sha=file_sha256(errata_path))
        correction_code=register_source('code','https://github.com/shanelindsay/harp/commit/f5f2609',rev='f5f2609',access='private')
        for c in native_channels:
            rid=c['run_id']
            if run_by_id[rid]['dataset']!='ds005418' or c['channel']!='rawflow' or c.get('unit')!='L/min': continue
            key={'run_id':rid,'channel':'rawflow'}
            declare_source_field(builder,entity_table='channels',field_name='unit',source_id=errata,key=key,
                where='HARP-E0002: original distributed flow unit m³/s; label corrected to L/min; independent volumetric calibration remains unverified',
                origin='correction_evidence',original_value='m³/s',basis='inferred')
            declare_derivation(builder,activity_type='corrected',entity_table='channels',fields=['unit'],key=key,
                inputs=[{'source_id':errata,'locator':'HARP-E0002, source flow unit and correction decision'},
                        {'source_id':table_sources['channels'],'locator':'rawflow unit in corrected frozen archive'}],
                software='HARP',code_source_id=correction_code,parameters={'operation':'metadata unit label correction only','numeric_samples_changed':False,'calibration':'not independently established'})
        if 'events' in src_files and any(r['dataset']=='ds000030' for r in run_by_id.values()):
            con=duckdb.connect()
            try:
                affected=con.execute("""SELECT e.run_id,e.event_number,e.onset_s,r.start_s,
                                try_cast(json_extract_string(e.details,'$.upstream_onset_s') AS DOUBLE)
                         FROM read_parquet(?) e JOIN read_parquet(?) r USING(run_id)
                         WHERE r.dataset='ds000030' AND r.condition='bht' AND e.details IS NOT NULL""",
                            [str(src_files['events']),str(src_files['runs'])]).fetchall()
            finally: con.close()
            for rid,ordinal,onset,start,original in affected:
                if original is None or onset is None or start is None or abs(onset-start-original)>=0.0001: continue
                eid=stable_id('event',observations[rid],ordinal,separator='-');key={'event_id':eid}
                declare_source_field(builder,entity_table='events',field_name='onset',source_id=errata,key=key,
                    where='HARP-E0001; source recording-clock onset preserved in corresponding event_details.details.upstream_onset_s',
                    origin='correction_evidence',original_value=original,basis='stated')
                declare_derivation(builder,activity_type='corrected',entity_table='events',fields=['onset'],key=key,
                    inputs=[{'source_id':errata,'locator':'HARP-E0001, source scan clock validation'},
                            {'source_id':table_sources['events'],'locator':'details.upstream_onset_s'},
                            {'source_id':table_sources['runs'],'locator':'start_s (original physiology StartTime)'}],
                    software='HARP',code_source_id=correction_code,
                    parameters={'operation':'recording-start to scan-start cue correction','formula':'corrected onset = source onset + StartTime','original_locator':'event_details.details.upstream_onset_s'})

    # All associated source files/recordings become derivation inputs, but field
    # declarations are once per actual software/version scope instead of per row.
    con=duckdb.connect()
    try:
        for table,software_col,version_col in [('breaths','extractor','extractor_version'),('resp_events','detector','detector_version'),('sensor_events','detector','detector_version')]:
            if table not in src_files: continue
            fields=pq.read_schema(src_files[table]).names
            if not {software_col,version_col,'run_id'}<=set(fields): continue
            groups=defaultdict(set)
            for rid,software,version in con.execute(f'SELECT DISTINCT run_id,{software_col},{version_col} FROM read_parquet(?)',[str(src_files[table])]).fetchall():
                groups[software,version].add(rid)
            fields=[f for f in fields if f not in ('run_id','breath_number','event_number','source_channel','source_clock_id','time_reference_id',software_col,version_col)]
            for (software,version),rids in groups.items():
                inps=[item for rid in sorted(rids) for item in detector_inputs(rid)]
                code=register_source('software','https://github.com/brain-body-cognition/phrenic',rev=version,access='public') if software and 'phrenic' in software.lower() else None
                derive(table,fields,inps,{software_col:software,version_col:version},'derived',software,version,
                    {'operation':'respiratory cycle or sensor event extraction; original recorded detector identity, no rerun during archive migration'},code)
        if 'sensor_qc' in src_files:
            physical=pq.read_schema(src_files['sensor_qc']).names
            fields=[f for f in physical if f not in ('run_id','source_channel','source_quality','hardware_passband','polarity_evidence')]
            for field in ('source_quality','hardware_passband','polarity_evidence'):
                if field in physical: source_assert('sensor_qc',field,table_sources['sensor_qc'],{},'source_unspecified','HARP native quality/source evidence; not all cohorts have verified source-level provenance')
            rids=[r[0] for r in con.execute('SELECT DISTINCT run_id FROM read_parquet(?)',[str(src_files['sensor_qc'])]).fetchall()]
            derive('sensor_qc',fields,[item for rid in rids for item in detector_inputs(rid)],{},'derived','HARP signal quality and detector QC',parameters={'operation':'native signal quality and detector summaries; details and exact extractor preserved in native metadata'})
    finally: con.close()
