"""Verify a semantic correction against its original frozen breath table.

Inputs may be original staging data roots or HaRD edition roots. This verifies
stored historical observations, not original-source detector replay.
"""
from pathlib import Path
import argparse
import json
import duckdb
import pyarrow.parquet as pq

PHYSICAL = {
    "vt_l": "integrated_signal_proxy",
    "q_peak_in": "peak_signal_proxy_in",
    "q_peak_ex": "peak_signal_proxy_ex",
}

def table(root, name):
    root = Path(root)
    for sub in ("native", "parquet"):
        p = root / sub / (name + ".parquet")
        if p.is_file():
            return p
    raise FileNotFoundError(f"{root}: {name}")

def verify(before, after):
    old, new = table(before, "breaths"), table(after, "breaths")
    channels = table(after, "channels")
    old_schema, new_schema = pq.read_schema(old), pq.read_schema(new)
    untouched = [f.name for f in old_schema if f.name not in PHYSICAL]
    for name in untouched:
        if name not in new_schema.names or old_schema.field(name).type != new_schema.field(name).type:
            raise ValueError(f"Unexpected field/type change: {name}")
    if "volumetric_flow_calibrated" not in pq.read_schema(channels).names:
        # Historical correction v1 did not persist eligibility explicitly.
        # Its three vetted physical cohorts were the only positive rules.
        raise ValueError("Explicit per-channel calibration eligibility is required")
    con = duckdb.connect()
    try:
        for name, path in (("old_b", old), ("new_b", new), ("channels", channels)):
            con.read_parquet(str(path)).create_view(name)
        counts = {}
        for name in ("old_b", "new_b"):
            n, unique = con.execute(f"SELECT count(*),count(distinct (run_id,breath_number)) FROM {name}").fetchone()
            if n != unique:
                raise ValueError(f"Duplicate breath keys in {name}")
            counts[name] = n
        if counts["old_b"] != counts["new_b"]:
            raise ValueError("Breath population changed")
        joined = con.execute("SELECT count(*) FROM old_b a JOIN new_b b USING(run_id,breath_number)").fetchone()[0]
        if joined != counts["old_b"]:
            raise ValueError("Breath keys changed")
        expr = " OR ".join(f'a."{name}" IS DISTINCT FROM b."{name}"' for name in untouched)
        wrong = con.execute(f"SELECT count(*) FROM old_b a JOIN new_b b USING(run_id,breath_number) WHERE {expr}").fetchone()[0]
        if wrong:
            raise ValueError(f"{wrong} rows differ in uncorrected fields")
        nchan, uch = con.execute("SELECT count(*),count(distinct (run_id,channel)) FROM channels").fetchone()
        if nchan != uch:
            raise ValueError("Duplicate channel keys")
        report = {"breaths": joined, "unchanged_fields": len(untouched), "mappings": {}}
        eligible = "(coalesce(c.volumetric_flow_calibrated,FALSE) AND a.source_sensor='airflow') IS TRUE"
        for physical, proxy in PHYSICAL.items():
            old_field = f'a."{physical}"'
            new_field = f'b."{physical}"'
            proxy_field = f'b."{proxy}"'
            diff = f"{new_field} IS DISTINCT FROM CASE WHEN {eligible} THEN {old_field} END OR {proxy_field} IS DISTINCT FROM CASE WHEN NOT ({eligible}) THEN {old_field} END"
            mismatches = con.execute(f"""SELECT count(*) FROM old_b a JOIN new_b b USING(run_id,breath_number)
                LEFT JOIN channels c ON c.run_id=a.run_id AND c.channel=a.source_channel WHERE {diff}""").fetchone()[0]
            if mismatches:
                raise ValueError(f"{physical}: {mismatches} incorrect physical/proxy mappings")
            retained, moved = con.execute(f'SELECT count("{physical}"),count("{proxy}") FROM new_b').fetchone()
            report["mappings"][physical] = {"retained_physical": retained, "moved_to_proxy": moved}
        return report
    finally:
        con.close()

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before", required=True)
    parser.add_argument("--after", required=True)
    args = parser.parse_args()
    print(json.dumps(verify(args.before, args.after), indent=2))
