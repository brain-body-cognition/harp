"""Portable adapters that harmonise directly obtained cohorts into the HARP schema.

Each adapter takes `(source_dir, stage_dir, workers=1)`, reads the cohort's
original files from `source_dir` and writes one staged record directory per
recording into `stage_dir`. `complete_harp.py` merges staged records into an
expanded archive. Write records with `harp_adapters.wave.save_record`.
"""

from harp_adapters.registry import COHORTS, Cohort, load_adapter

__all__ = ["COHORTS", "Cohort", "load_adapter"]
