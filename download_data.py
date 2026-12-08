#!/usr/bin/env python3
"""Download, verify or stream a pinned HARP public edition."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tempfile
from importlib import resources as _resources
from pathlib import Path, PurePosixPath

import duckdb
from huggingface_hub import HfApi, get_token, hf_hub_download, snapshot_download

from catalogue import OPTIONAL_TABLES, connect_remote

ROOT = Path(__file__).resolve().parent
DEFAULT_CONFIG = ROOT / "devops" / "data-distributions.json"
DEFAULT_OUT = Path("data/harp")
PARQUET_TABLES = (
    "datasets",
    "participants",
    "sessions",
    "runs",
    "channels",
    "sensor_qc",
    "events",
    "breaths",
    "trials",
    "_harp_release",
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _manifest_entries(manifest: dict) -> dict[str, str]:
    files = manifest.get("sha256") or manifest.get("files")
    if not isinstance(files, dict):
        raise ValueError("manifest.json has no sha256 file map")
    entries = {}
    for name, metadata in files.items():
        entries[name] = metadata["sha256"] if isinstance(metadata, dict) else metadata
    return entries


def verify_manifest(
    edition_dir: Path, manifest: dict, names: set[str] | None = None
) -> int:
    entries = _manifest_entries(manifest)
    checked = 0
    errors = []
    for rel, expected in entries.items():
        if names is not None and rel not in names:
            continue
        path = edition_dir / rel
        if not path.is_file():
            errors.append(f"missing: {rel}")
        elif sha256_file(path) != expected:
            errors.append(f"SHA-256 mismatch: {rel}")
        checked += 1
    if names is not None:
        missing_manifest = names - entries.keys()
        errors.extend(f"not in manifest: {rel}" for rel in sorted(missing_manifest))
    if errors:
        raise RuntimeError("Manifest verification failed:\n" + "\n".join(errors[:30]))
    return checked


def resolve_revision(repo_id: str, revision: str, token: str | None) -> str:
    info = HfApi(token=token).dataset_info(repo_id, revision=revision)
    if not info.sha:
        raise RuntimeError(f"Could not resolve {repo_id}@{revision} to a commit")
    return info.sha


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
    elif repo_id == configured_repo:
        revision = distribution["revision"]
    else:
        revision = distribution.get("version", "main")
    return repo_id, revision


def _safe_relative(name: str) -> str:
    path = PurePosixPath(name)
    if path.is_absolute() or ".." in path.parts:
        raise ValueError(f"Unsafe archive path: {name}")
    return path.as_posix()


def fetch_manifest(repo_id: str, revision: str, token: str | None, directory: Path):
    manifest_path = Path(
        hf_hub_download(
            repo_id,
            "data/manifest.json",
            repo_type="dataset",
            revision=revision,
            token=token,
            local_dir=str(directory),
        )
    )
    return json.loads(manifest_path.read_text())


def _selected_dataset_paths(
    repo_id: str,
    revision: str,
    token: str | None,
    manifest: dict,
    dataset_names: list[str],
    staging: Path,
) -> set[str]:
    """Select shared tables and only the requested datasets' waveforms/supplements."""
    entries = _manifest_entries(manifest)
    required = {
        "manifest.json",
        "resp_archive.duckdb",
        "supplementary/files.csv",
    }
    required.update(f"parquet/{table}.parquet" for table in PARQUET_TABLES)
    required.update(
        f"parquet/{table}.parquet"
        for table in OPTIONAL_TABLES
        if f"parquet/{table}.parquet" in entries
    )
    required.update(
        name for name in entries if name.startswith(("notices/", "metadata/"))
    )

    requested = set(dataset_names)
    table_paths = {f"data/{name}" for name in required if name != "manifest.json"}
    table_paths.add("data/manifest.json")
    snapshot_download(
        repo_id=repo_id,
        repo_type="dataset",
        revision=revision,
        token=token,
        local_dir=str(staging),
        allow_patterns=sorted(table_paths),
        max_workers=8,
    )

    parquet_root = staging / "data" / "parquet"
    dataset_rows = duckdb.execute(
        "SELECT dataset FROM read_parquet(?) ORDER BY dataset",
        [str(parquet_root / "datasets.parquet")],
    ).fetchall()
    known = {row[0] for row in dataset_rows}
    unknown = requested - known
    if unknown:
        raise ValueError(f"Unknown dataset name(s): {', '.join(sorted(unknown))}")

    referenced = duckdb.execute(
        "SELECT DISTINCT c.waveform "
        "FROM read_parquet(?) c JOIN read_parquet(?) r USING (run_id) "
        "WHERE r.dataset IN (SELECT unnest(?))",
        [
            str(parquet_root / "channels.parquet"),
            str(parquet_root / "runs.parquet"),
            sorted(requested),
        ],
    ).fetchall()
    for (rel,) in referenced:
        if rel:
            rel = _safe_relative(rel)
            if rel not in entries or not rel.startswith("waveforms/"):
                raise RuntimeError(f"Waveform path is absent from manifest: {rel}")
            required.add(rel)

    for rel in entries:
        if rel.startswith("supplementary/"):
            parts = PurePosixPath(rel).parts
            folder = parts[1] if len(parts) > 1 else ""
            if any(folder == ds or folder.startswith(ds + "_") for ds in requested):
                required.add(rel)

    # Shared tables and metadata have already been staged; fetch only waveforms
    # and selected supplementary files in a second request.
    selected_extra = required - {
        "manifest.json",
        "resp_archive.duckdb",
        "supplementary/files.csv",
        *(f"parquet/{table}.parquet" for table in PARQUET_TABLES),
        *(f"parquet/{table}.parquet" for table in OPTIONAL_TABLES),
    }
    selected_extra = {
        name
        for name in selected_extra
        if not name.startswith(("notices/", "metadata/"))
    }
    extra_paths = {f"data/{rel}" for rel in selected_extra}
    if extra_paths:
        snapshot_download(
            repo_id=repo_id,
            repo_type="dataset",
            revision=revision,
            token=token,
            local_dir=str(staging),
            allow_patterns=sorted(extra_paths),
            max_workers=8,
        )
    return required


def _copy_selected(staging: Path, out_dir: Path, names: set[str]) -> None:
    for rel in sorted(names):
        source = staging / "data" / rel
        destination = out_dir / rel
        if not source.is_file():
            raise FileNotFoundError(f"Expected downloaded file {source}")
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)


def _stream_sql(repo_id: str, revision: str, token: str | None, sql: str) -> None:
    connection = connect_remote(repo_id, revision, token=token)
    try:
        result = connection.execute(sql).df()
        print(result.to_string(index=False))
    finally:
        connection.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--revision", help="Tag, branch or commit; defaults to the config pin")
    parser.add_argument("--repo-id", help="Hugging Face dataset repository")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--dataset", action="append", default=[], help="Download one dataset (repeatable)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--db-only", action="store_true", help="Write a tiny streaming DuckDB catalogue")
    modes.add_argument("--sql", help="Run SQL over the pinned remote edition")
    args = parser.parse_args()

    repo_id, requested_revision = load_distribution(
        args.config, args.repo_id, args.revision
    )
    token = os.environ.get("HF_TOKEN") or get_token()
    revision = resolve_revision(repo_id, requested_revision, token)

    if args.sql:
        _stream_sql(repo_id, revision, token, args.sql)
        return

    out_dir = args.out.expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    if args.db_only:
        database = out_dir / "harp_remote.duckdb"
        connection = connect_remote(
            repo_id, revision, token=token, database=database
        )
        connection.close()
        print(f"Streaming catalogue: {database} ({repo_id}@{revision})")
        return

    with tempfile.TemporaryDirectory(prefix="harp-download-", dir=out_dir.parent) as tmp:
        staging = Path(tmp)
        manifest = fetch_manifest(repo_id, revision, token, staging)
        entries = _manifest_entries(manifest)
        if args.dataset:
            selected = _selected_dataset_paths(
                repo_id,
                revision,
                token,
                manifest,
                args.dataset,
                staging,
            )
            _copy_selected(staging, out_dir, selected)
            checked = verify_manifest(out_dir, manifest, selected - {"manifest.json"})
            print(
                f"Downloaded selected datasets {', '.join(args.dataset)} from "
                f"{repo_id}@{revision}; verified {checked} files in {out_dir}"
            )
        else:
            snapshot_download(
                repo_id=repo_id,
                repo_type="dataset",
                revision=revision,
                token=token,
                local_dir=str(staging),
                allow_patterns=["data/**"],
                max_workers=8,
            )
            names = set(entries) | {"manifest.json"}
            _copy_selected(staging, out_dir, names)
            checked = verify_manifest(out_dir, manifest)
            print(
                f"Downloaded full {repo_id}@{revision}; verified {checked} files in {out_dir}"
            )


if __name__ == "__main__":
    main()
