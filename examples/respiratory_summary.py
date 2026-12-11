#!/usr/bin/env python3
"""Print source coverage, typed BMI counts and extracted-breath summaries."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Run from any directory: the HARP reader lives in the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harp import Archive
from hard_data import cite


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--edition", default="data/harp")
    parser.add_argument("--remote", action="store_true")
    parser.add_argument("--repo-id", default="brain-body-cognition/harp-public")
    parser.add_argument("--revision", default="v0.5.0")
    args = parser.parse_args()

    archive = (
        Archive.connect_remote(args.repo_id, revision=args.revision)
        if args.remote
        else Archive(args.edition)
    )
    try:
        coverage = archive.db.execute(
            """
            SELECT d.dataset_id, v.version, count(r.run_id) AS runs,
                   count(DISTINCT o.participant_id) AS linked_people,
                   round(sum(r.duration_s) / 3600, 2) AS recorded_hours
            FROM datasets d
            JOIN dataset_versions v USING (dataset_id)
            LEFT JOIN runs r USING (dataset_id, dataset_version_id)
            LEFT JOIN observation_units o USING (observation_unit_id)
            GROUP BY d.dataset_id, v.version
            ORDER BY d.dataset_id
            """
        ).df()
        print("Dataset coverage")
        print(coverage.to_string(index=False))

        bmi = archive.db.execute(
            """
            SELECT r.dataset_id, count(*) AS participant_records,
                   count(try_cast(json_extract_string(k.attrs_json, '$.bmi') AS DOUBLE)) AS typed_bmi_n,
                   round(avg(try_cast(json_extract_string(k.attrs_json, '$.bmi') AS DOUBLE)), 1) AS mean_bmi_kg_m2
            FROM participant_records r JOIN participant_record_keys k USING (participant_record_id)
            GROUP BY r.dataset_id
            ORDER BY r.dataset_id
            """
        ).df()
        print("\nTyped BMI coverage")
        print(bmi.to_string(index=False))

        breaths = archive.db.execute(
            """
            SELECT r.dataset_id, b.source_sensor, count(*) AS eligible_breaths,
                   round(avg(b.inst_rate_bpm), 1) AS mean_rate_bpm,
                   round(median(b.inst_rate_bpm), 1) AS median_rate_bpm,
                   round(avg(b.vt_l), 3) AS mean_tidal_volume_l
            FROM breaths b
            JOIN runs r USING (run_id)
            WHERE b.qc_pass
            GROUP BY r.dataset_id, b.source_sensor
            ORDER BY r.dataset_id, b.source_sensor
            """
        ).df()
        print("\nBreath summaries")
        print(breaths.to_string(index=False))

        dataset_ids = coverage["dataset_id"].tolist()
        print("\nSource citation locators")
        for dataset, locator in cite(archive.db, *dataset_ids, format="url").items():
            print(f"{dataset}: {locator}")
    finally:
        archive.close()


if __name__ == "__main__":
    main()
