#!/usr/bin/env python3
"""Print source coverage, typed BMI counts and extracted-breath summaries."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Run from any directory: the HARP reader lives in the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harp import Archive, cite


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
            SELECT d.dataset, d.version, count(r.run_id) AS runs,
                   count(DISTINCT r.participant_id) AS linked_people,
                   round(sum(r.duration_s) / 3600, 2) AS recorded_hours
            FROM datasets d
            LEFT JOIN runs r USING (dataset)
            GROUP BY d.dataset, d.version
            ORDER BY d.dataset
            """
        ).df()
        print("Dataset coverage")
        print(coverage.to_string(index=False))

        bmi = archive.db.execute(
            """
            SELECT dataset, count(*) AS participant_rows,
                   count(bmi) AS typed_bmi_n,
                   round(avg(bmi), 1) AS mean_bmi_kg_m2
            FROM participants
            GROUP BY dataset
            ORDER BY dataset
            """
        ).df()
        print("\nTyped BMI coverage")
        print(bmi.to_string(index=False))

        breaths = archive.db.execute(
            """
            SELECT r.dataset, b.measurement, count(*) AS eligible_breaths,
                   round(avg(b.inst_rate_bpm), 1) AS mean_rate_bpm,
                   round(median(b.inst_rate_bpm), 1) AS median_rate_bpm,
                   round(avg(b.vt_l), 3) AS mean_tidal_volume_l
            FROM breaths b
            JOIN runs r USING (run_id)
            WHERE b.source_quality_eligible
            GROUP BY r.dataset, b.measurement
            ORDER BY r.dataset, b.measurement
            """
        ).df()
        print("\nBreath summaries")
        print(breaths.to_string(index=False))

        dataset_ids = coverage["dataset"].tolist()
        print("\nSource citation locators")
        for dataset, locator in cite(archive.db, *dataset_ids).items():
            print(f"{dataset}: {locator}")
    finally:
        archive.close()


if __name__ == "__main__":
    main()
