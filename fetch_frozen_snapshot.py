"""Fetch the pinned redistributable HARP snapshot as native compiler input.

Downloads relation files only and, optionally, selected waveform members.
The published release is immutable; each LFS SHA-256 is checked.
"""
import argparse
import concurrent.futures
import hashlib
import json
from pathlib import Path, PurePosixPath
from urllib.parse import quote
from urllib.request import urlopen

REPO = "brain-body-cognition/harp-public"
REVISION = "429b8a9e9efe82d9507fc63c77bbe6494e0cf6a4"

def fetch(out, waveforms=()):
    out=Path(out)
    if out.exists() and any(out.iterdir()):
        raise FileExistsError(out)
    out.mkdir(parents=True,exist_ok=True)
    def listing(folder):
        url=f"https://huggingface.co/api/datasets/{REPO}/tree/{REVISION}/{quote(folder,safe='/')}?expand=false"
        with urlopen(url,timeout=120) as response: return json.load(response)
    entries=listing("data/parquet")
    # The frozen public manifest covers every distributed waveform and notice,
    # even when we download only selected native waveforms.
    entries.extend(x for x in listing("data") if x.get("path")=="data/manifest.json")
    entries.extend(x for x in listing("data/notices") if x.get("type")=="file")
    if not any(x.get("path")=="data/manifest.json" for x in entries):
        raise FileNotFoundError("Pinned source manifest missing")
    if not any(x.get("path")=="data/notices/bidmc.txt" for x in entries):
        raise FileNotFoundError("Pinned BIDMC modified-data notice missing")
    for name in waveforms:
        p=PurePosixPath(name)
        if p.is_absolute() or ".." in p.parts or p.parts[0] != "waveforms":
            raise ValueError(f"Invalid waveform member: {name}")
        rel="data/"+name
        entries.append(next(x for x in listing(str(PurePosixPath(rel).parent)) if x["path"]==rel))
    def get(entry):
        path=out/entry["path"];path.parent.mkdir(parents=True,exist_ok=True)
        with urlopen(f"https://huggingface.co/datasets/{REPO}/resolve/{REVISION}/{quote(entry['path'],safe='/')}",timeout=180) as response,path.open("xb") as handle:
            digest=hashlib.sha256()
            while chunk:=response.read(1<<20):
                digest.update(chunk);handle.write(chunk)
        if entry.get("lfs"):
            valid = digest.hexdigest() == entry["lfs"]["oid"]
        else:
            raw = path.read_bytes()
            valid = hashlib.sha1(f"blob {len(raw)}\0".encode()+raw).hexdigest() == entry["oid"]
        if not valid or path.stat().st_size!=entry["size"]:
            raise RuntimeError(f"Source bytes differ: {entry['path']}")
        print(f"Verified {entry['path']}",flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(get,entries))
    (out/"data/manifest.json").rename(out/"data/frozen-manifest.json")
    (out/"snapshot.json").write_text(json.dumps({"revision":REVISION,"files":entries},indent=2)+"\n")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out",type=Path,required=True)
    parser.add_argument("--waveform",action="append",default=[])
    args=parser.parse_args();fetch(args.out,args.waveform)
