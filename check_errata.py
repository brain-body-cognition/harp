"""Validate HARP's scientific errata and render the researcher report."""

import argparse
from contextlib import nullcontext
from datetime import date
import json
from pathlib import Path
import re

from jsonschema import Draft202012Validator
import yaml

from harp import Archive

ROOT = Path(__file__).resolve().parent
REGISTER = ROOT / "sources/errata"
REPO = "brain-body-cognition/harp-public"
REVISION = "v0.5.0"


def load_register():
    schema = json.loads((REGISTER / "schema.json").read_text())
    document = yaml.safe_load((REGISTER / "issues.yaml").read_text())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(document)
    return document


def unique(items, description):
    if len(set(items)) != len(items):
        raise ValueError(f"Repeated {description}")


def local_file(name):
    path = (ROOT / name).resolve()
    if Path(name).is_absolute() or not path.is_relative_to(ROOT) or not path.is_file():
        raise ValueError(f"Missing or invalid register path {name}")
    return path


def validate(document, db=None):
    issues = document["issues"]
    releases = document["known_releases"]
    unique(releases, "release")
    unique([issue["id"] for issue in issues], "issue ID")
    passed = skipped = 0
    for issue in issues:
        key = issue["id"]
        resolution = issue["resolution"]
        corrected = resolution["corrected_in_release"]
        affected = resolution["affected_releases"]
        unique(affected, f"affected release in {key}")
        if set(affected) - set(releases) or corrected and corrected not in releases:
            raise ValueError(f"{key} names an unknown release")
        if (resolution["release"] == "corrected") != bool(corrected) or corrected in affected:
            raise ValueError(f"{key} has inconsistent release states")
        history = [date.fromisoformat(entry["date"]) for entry in issue["history"]]
        if history != sorted(history) or history[-1] > date.fromisoformat(issue["reviewed"]):
            raise ValueError(f"{key} has inconsistent dates")
        for group in ("code", "tests", "reports", "data"):
            for path in issue["links"].get(group, []):
                local_file(path)
        for evidence in issue["evidence"]:
            if "path" in evidence:
                local_file(evidence["path"])
        unique([check["id"] for check in issue["checks"]], f"check ID in {key}")
        for check in issue["checks"]:
            label = f"{key}/{check['id']}"
            if check["kind"] == "file_contains":
                if not re.search(check["pattern"], local_file(check["path"]).read_text(), re.MULTILINE):
                    raise ValueError(f"{label} source pattern missing")
            elif db is None:
                skipped += 1
                continue
            else:
                rows = [list(row) for row in db.execute(check["sql"]).fetchall()]
                if rows != check["expected"]:
                    raise ValueError(f"{label} expected {check['expected']}, got {rows}")
            passed += 1
    return passed, skipped


def render(document):
    lines = [
        "# HARP errata", "",
        "Each entry documents a dataset-specific correction, source quirk or coverage limit "
        "that affects how recordings should be selected or interpreted. Record IDs stay permanent across releases.", "",
        "Automated checks run against [public v0.5.0]"
        "(https://huggingface.co/datasets/brain-body-cognition/harp-public/tree/v0.5.0). "
        "The machine-readable [register](../sources/errata/issues.yaml) holds the SQL queries, expected outputs, "
        "source checks and review history.", "",
    ]
    for issue in document["issues"]:
        lines.extend([f"## {issue['id']} · {issue['title']}", "",
                      ", ".join(f"`{item}`" for item in issue["datasets"]) + " · " + (issue["affected_scope"]["records"] or issue["affected_scope"]["description"]), "",
                      issue["observation"] + " " + issue["impact"], ""])
        for value in issue["values"]:
            before = value["original"]
            after = value["corrected"]
            change = f"{before} → {after}" if before and after else after or before
            lines.append(f"- {value['label']} ({change})")
        if issue["values"]:
            lines.append("")
        lines.extend([issue["decision"] + " " + issue["correction"], ""])
        resolution = issue["resolution"]
        if resolution["release"] in ("corrected", "not_applicable"):
            lines.extend([resolution["release_boundary"], ""])
        if issue["next_action"]:
            lines.extend([issue["next_action"], ""])
    return "\n".join(lines).rstrip() + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--offline", action="store_true", help="Skip remote SQL checks")
    parser.add_argument("--render", type=Path, metavar="PATH", help="Write the Markdown report")
    args = parser.parse_args()
    document = load_register()
    connection = nullcontext() if args.offline else Archive.connect_remote(REPO, revision=REVISION)
    with connection as archive:
        passed, skipped = validate(document, archive.db if archive else None)
        if archive:
            print(f"Verified {REPO}@{REVISION} ({archive.revision})")
    if args.render:
        args.render.write_text(render(document))
    print(f"{len(document['issues'])} records validated, {passed} checks passed, {skipped} skipped")


if __name__ == "__main__":
    main()
