"""Internal adapter input receipts; compiled into shared HaRD provenance relations.

This is temporary stage metadata, not an alternative archive table format.
No original source asset is rewritten or transformed in place.
"""
from pathlib import Path
from hard_data.sources import file_sha256


def source_members(root, members):
    root=Path(root).resolve()
    entries=[]
    for role,path in members.items():
        path=Path(path).resolve()
        if not path.is_relative_to(root): raise ValueError(f"Source path outside acquisition root: {role}")
        if not path.is_file(): continue
        entries.append(dict(role=role,path=path.relative_to(root).as_posix(),sha256=file_sha256(path),size=path.stat().st_size))
    return entries
