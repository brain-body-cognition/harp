#!/usr/bin/env python3
"""Download, verify or stream a pinned HARP public edition."""
from __future__ import annotations
import argparse
import json
from importlib import resources as _resources
from pathlib import Path, PurePosixPath
from urllib.parse import quote
import hard_data

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "devops" / "data-distributions.json"
DEFAULT_OUT = Path("data/harp")

def load_distribution(config_path: Path, repo_override: str | None, revision_override: str | None):
    if config_path.is_file():
        config = json.loads(config_path.read_text(encoding="utf-8"))
    elif config_path == DEFAULT_CONFIG:
        config = json.loads(
            _resources.files("harp_adapters")
            .joinpath("data", "data-distributions.json")
            .read_text(encoding="utf-8")
        )
    else:
        raise FileNotFoundError(config_path)
    distribution = config["distributions"][config.get("default", "public")]
    configured_repo = distribution["repo_id"]
    repo_id = repo_override or configured_repo
    if revision_override:
        revision = revision_override
    else:
        revision = distribution.get("revision") if repo_id == configured_repo else None
    if not revision:
        raise ValueError("HARP requires an immutable data revision; supply an explicit --repo-id and --revision.")
    return repo_id, revision


def select_harp_assets(con, datasets, metadata):
    """Choose HARP's source notices and recorded waveforms; HaRD verifies transfer."""
    for path, digest in metadata.get("auxiliary_files", {}).items():
        yield {"path": path, "sha256": digest}
    hosted = metadata.get("waveform_files", {})
    referenced = metadata.get("waveform_members", hosted)
    if datasets is None:
        members = set(referenced) | set(hosted)
    else:
        members = {row[0] for row in con.execute(
            """SELECT DISTINCT c.waveform FROM channels c
               JOIN runs r USING(run_id)
               WHERE r.dataset_id IN (SELECT unnest(?))""", [list(datasets)]).fetchall() if row[0]}
    base = metadata.get("waveform_base")
    for path in sorted(members):
        if path in hosted:
            yield {"path": path, "sha256": hosted[path]}
        else:
            rel = PurePosixPath(path)
            if not base or not base.startswith("https://") or path not in referenced or rel.is_absolute() or ".." in rel.parts or not path.startswith("waveforms/"):
                raise ValueError(f"Missing immutable waveform receipt: {path}")
            yield {"path": path, "sha256": referenced[path],
                   "url": base.rstrip("/") + "/" + quote(path, safe="/")}

def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--revision", help="Tag, branch or commit; defaults to the config pin")
    parser.add_argument("--repo-id", help="Hugging Face dataset repository")
    parser.add_argument("--token", action="store_true", help="Use cached Hugging Face token")
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--dataset", action="append", default=[], help="Download one dataset (repeatable)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--db-only", action="store_true", help="Write a tiny streaming DuckDB catalogue")
    modes.add_argument("--sql", help="Run SQL over the pinned remote edition")
    args = parser.parse_args()

    repo_id, requested_revision = load_distribution(
        args.config, args.repo_id, args.revision
    )
    if args.sql:
        with hard_data.connect_remote(repo_id, requested_revision, root="data", token=args.token) as connection:
            print(connection.execute(args.sql).df().to_string(index=False))
        return
    out_dir = args.output.expanduser().resolve()
    if args.db_only:
        out_dir.mkdir(parents=True, exist_ok=True)
        database = out_dir / "harp_remote.duckdb"
        with hard_data.connect_remote(repo_id, requested_revision, root="data", token=args.token, database=database) as connection:
            revision = connection.execute("SELECT getvariable('hard_remote_revision')").fetchone()[0]
        print(f"Streaming catalogue: {database} ({repo_id}@{revision})")
        return
    result = hard_data.download_release(repo_id, requested_revision, out_dir,
        root="data", token=args.token, datasets=args.dataset or None, select_assets=select_harp_assets,
        expected_archive_name="harp", expected_distribution="public")
    print(f"Downloaded canonical {result.repo_id}@{result.revision}; verified {result.verified_files} files.")

if __name__ == "__main__":
    main()
