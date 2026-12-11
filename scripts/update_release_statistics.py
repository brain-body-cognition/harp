"""Refresh HARP's release statistics from a verified local HaRD archive."""
from pathlib import Path
import argparse
import re
import hard_data

BEGIN = "<!-- harp-release-statistics:start -->"
END = "<!-- harp-release-statistics:end -->"


def statistics(archive):
    with hard_data.connect(archive) as con:
        datasets, recordings, hours = con.execute(
            "SELECT count(DISTINCT dataset_id), count(*), sum(duration_s)/3600 FROM runs"
        ).fetchone()
        breaths = con.execute("SELECT count(*) FROM breaths").fetchone()[0]
    return (f"**{datasets:,} datasets · over {recordings // 1000 * 1000:,} recordings · "
            f"{round(hours, -2):,.0f} hours of physiology · {breaths/1e6:.1f} million detected breath cycles.**")


def update(archive, readme):
    text = readme.read_text(encoding="utf-8")
    section = f"{BEGIN}\n{statistics(archive)}\n{END}"
    pattern = re.escape(BEGIN) + r"[\s\S]*?" + re.escape(END)
    if len(re.findall(pattern, text)) != 1:
        raise ValueError("README must contain one release statistics section")
    readme.write_text(re.sub(pattern, lambda _: section, text), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("--readme", type=Path, default=Path("README.md"))
    args = p.parse_args()
    update(args.archive, args.readme)
