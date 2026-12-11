"""Physical eligibility of respiratory measurements, independent of detector QC.

A waveform may track breathing well without measuring volume. Source-declared
units alone are insufficient when the source documents a surrogate sensor.
"""
from __future__ import annotations

import math

# The source protocols, not plausible values or detector labels, establish
# these classifications. Preserve the deposited numerical signal unchanged.
SOURCE_RULES = {
    ("apnea_ecg", "resp n"): ("thermistor", "Oronasal airflow measured by thermistors (PhysioNet Apnea-ECG)"),
    ("challenge", "airflow"): ("airflow_proxy", "PhysioNet Challenge 2018 reports airflow in microvolts; volumetric calibration not established"),
    ("psg_ipa", "resp nasal"): ("nasal_pressure", "PSG-IPA source describes nasal pressure"),
    ("ucddb", "flow"): ("thermistor", "UCDDB source describes oronasal thermistor, despite deposited L/min unit"),
    ("capslpdb", "flusso"): ("nasal_pressure", "EDF transducer Pressione (pressure)"),
    ("capslpdb", "flow"): ("nasal_pressure", "EDF nasal cannula transducer; volumetric calibration not established"),
    ("ds005418", "rawflow"): ("airflow_proxy", "HARP-E0002: corrected source unit label, independently unverified calibration"),
    ("perl2019", "nasal_airflow"): ("airflow_proxy", "Deposited nasal airflow in source units; absolute volume calibration not established"),
}
SOURCE_EVIDENCE = {
    "apnea_ecg": "https://physionet.org/content/apnea-ecg/1.0.0/",
    "challenge": "https://moody-challenge.physionet.org/2018/data/",
    "psg_ipa": "https://physionet.org/content/psg-ipa/1.0.0/",
    "ucddb": "https://physionet.org/content/ucddb/1.0.0/",
    "capslpdb": "https://physionet.org/content/capslpdb/1.0.0/",
    "ds005418": "https://openneuro.org/datasets/ds005418",
    "perl2019": "https://doi.org/10.1038/s41562-019-0556-z",
}
VOLUMETRIC_SOURCES = {
    "cpap": "https://doi.org/10.13026/25q9-y416",
    "peep": "https://doi.org/10.13026/d767-e709",
    "canterbury": "https://doi.org/10.13026/xczc-3662",
}
VOLUMETRIC_COHORTS = set(VOLUMETRIC_SOURCES)
FLOW_FACTORS = {"l/s": 1.0, "ml/s": 0.001, "l/min": 1 / 60.0}


def _text(value):
    return "" if value is None or isinstance(value, float) and math.isnan(value) else str(value).strip()


def source_sensor(dataset, channel, metadata):
    """Return documented detector-compatible physical category, or None."""
    rule = SOURCE_RULES.get((_text(dataset), _text(channel).lower()))
    if rule:
        return rule[0]
    transducer = _text(metadata.get("transducer")).lower()
    if any(x in transducer for x in ("thermistor", "thermocouple")):
        return "thermistor"
    if any(x in transducer for x in ("nasal pressure", "cannula.nasal", "pressione")):
        return "nasal_pressure"
    return None


def volumetric_factor(dataset, channel, metadata):
    """Factor to L/s, only when source calibration and flow units are documented."""
    if source_sensor(dataset, channel, metadata):
        return None
    factor = FLOW_FACTORS.get(_text(metadata.get("unit")).lower())
    if factor is None:
        return None
    if dataset in VOLUMETRIC_COHORTS and channel == "flow_l_s":
        return factor
    # New adapters must opt in with source-specific evidence; a heading alone
    # or scale/offset used for ADC decoding is not calibration evidence.
    if metadata.get("volumetric_flow_calibrated") is True and _text(metadata.get("calibration_evidence")):
        return factor
    return None


def dataset_from_run(run_id):
    name = _text(run_id)
    for ds in sorted({k[0] for k in SOURCE_RULES} | VOLUMETRIC_COHORTS, key=len, reverse=True):
        if name.startswith(ds + "_"):
            return ds
    return None


def channel_metadata(dataset, channel, metadata):
    out = dict(metadata)
    rule = SOURCE_RULES.get((_text(dataset), _text(channel).lower()))
    if rule:
        kind, evidence = rule
        out.update(standard_name=kind, measurement=evidence, calibration_evidence=evidence,
                   calibration_source=SOURCE_EVIDENCE[dataset])
        # Retain the original source unit assertion but make the physical
        # meaning explicit for unsupported volumetric labels.
        if _text(out.get("unit")).lower() in FLOW_FACTORS:
            out["upstream_declared_unit"] = _text(out.get("upstream_declared_unit")) or out["unit"]
            out["source_unit"] = out["unit"]
            out["unit"] = "source units"
    elif volumetric_factor(dataset, channel, out) is not None:
        out.update(standard_name="airflow", measurement="calibrated volumetric flow",
                   calibration_evidence="Source protocol and processed Flow [L/s] establish volumetric flow"
                   if dataset in VOLUMETRIC_COHORTS else out["calibration_evidence"])
        if dataset in VOLUMETRIC_SOURCES:
            out["calibration_source"] = VOLUMETRIC_SOURCES[dataset]
    out["volumetric_flow_calibrated"] = volumetric_factor(dataset, channel, out) is not None
    return out


PROXY_COLUMNS = {"vt_l": "integrated_signal_proxy", "q_peak_in": "peak_signal_proxy_in", "q_peak_ex": "peak_signal_proxy_ex"}


def enforce_volume_eligibility(breaths, *, calibrated_channels):
    """Null unsupported litres without changing timing or native depth proxies."""
    if "vt_l" in breaths:
        allowed = breaths["source_channel"].isin(calibrated_channels)
        if "source_sensor" in breaths:
            allowed &= breaths["source_sensor"].eq("airflow")
        for physical, proxy in PROXY_COLUMNS.items():
            if physical in breaths:
                # Existing detector-scale integration/peaks remain available
                # as sensor-specific proxies, never as absolute volume or flow.
                moved = breaths[physical].where(~allowed)
                if proxy in breaths:
                    moved = moved.combine_first(breaths[proxy]).where(~allowed)
                breaths[proxy] = moved
                breaths.loc[~allowed, physical] = float("nan")
    return breaths
