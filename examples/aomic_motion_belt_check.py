#!/usr/bin/env python3
"""Show an AOMIC-PIOP1 respiratory belt beside its volume-grid motion traces."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

# Run from any directory: the HARP reader lives in the repository root.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from harp import Archive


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
        row = archive.db.execute(
            """
            SELECT c.run_id
            FROM channels c
            JOIN runs r USING (run_id)
            WHERE r.dataset_id = 'ds002785'
              AND c.standard_name IN (
                  'respiratory', 'framewise_displacement', 'trans_z'
              )
            GROUP BY c.run_id
            HAVING max(CASE WHEN c.standard_name = 'respiratory'
                            THEN c.fs_hz END) = 496.0
               AND max(CASE WHEN c.standard_name = 'framewise_displacement'
                            THEN c.fs_hz END) IS NOT NULL
               AND max(CASE WHEN c.standard_name = 'trans_z'
                            THEN c.fs_hz END)
                   = max(CASE WHEN c.standard_name = 'framewise_displacement'
                              THEN c.fs_hz END)
            ORDER BY c.run_id
            LIMIT 1
            """
        ).fetchone()
        if row is None:
            raise RuntimeError("No run has both the 496 Hz belt and paired motion")

        run_id = row[0]
        belt = archive.read_waveform(run_id, "respiratory")
        displacement = archive.read_waveform(run_id, "framewise_displacement")
        translation = archive.read_waveform(run_id, "trans_z")

        clock_ids = {
            belt.attrs.get("time_reference_id"),
            displacement.attrs.get("time_reference_id"),
            translation.attrs.get("time_reference_id"),
        }
        if len(clock_ids) != 1:
            raise RuntimeError("The belt and motion traces use different time references")
        if not np.array_equal(
            displacement["time"].to_numpy(), translation["time"].to_numpy()
        ):
            raise RuntimeError("The paired motion traces use different volume grids")

        print(
            "Respiratory belt",
            f"{belt.attrs['fs_hz']:g} Hz, {belt.attrs['unit']},",
            f"{len(belt):,} samples",
        )
        print(
            "Framewise displacement",
            f"{displacement.attrs['fs_hz']:g} Hz, {displacement.attrs['unit']},",
            f"{len(displacement):,} volumes",
        )
        print(
            "Superior-inferior translation",
            f"{translation.attrs['fs_hz']:g} Hz, {translation.attrs['unit']},",
            f"{len(translation):,} volumes",
        )
        print("All three channels use the run's shared time reference")
        print("First five respiratory samples")
        print(belt.head().to_string(index=False))

        paired_motion = displacement[["time", "values"]].rename(
            columns={"values": "framewise_displacement_mm"}
        )
        paired_motion["trans_z_mm"] = translation["values"].to_numpy()
        print("First five MRI volume samples")
        print(paired_motion.head().to_string(index=False))
    finally:
        archive.close()


if __name__ == "__main__":
    main()
