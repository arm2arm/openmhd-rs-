"""Verify archived inputs, outputs and numerical replay. Never submits work."""

import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from sampling import require

HERE = Path(__file__).resolve().parent
GAS = HERE.parent / "gas-box"


def sha(data):
    return hashlib.sha256(data).hexdigest()


def verify():
    sources = {p.name: p for p in [*HERE.glob("*.py"), *(HERE / "input").glob("*.gz"),
                                    *(GAS / "rows").glob("box*")]}
    jobs = set()
    for folder in ("controls", "checks", "outputs"):
        root = HERE / folder
        meta = json.loads((root / "provenance.json").read_bytes())
        for label, item in meta["runs"].items():
            require(item["return_code"] == 0 and item["threads"] == item["cpu"] == 1 and
                    item["memory"] == "1Gi" and item["name"] not in jobs, label)
            jobs.add(item["name"])
            for name, value in item["inputs"].items():
                require(sha(sources[name].read_bytes()) == value, name)
            raw = (root / (label + ".txt")).read_bytes()
            require(sha(raw) == item["archived_sha256"] and
                    sha(raw + b"\n"*item["trailing_lfs_removed"]) == item["output_sha256"], label)
            if folder == "outputs":
                with tempfile.TemporaryDirectory() as work:
                    for name in item["inputs"]:
                        (Path(work) / name).write_bytes(sources[name].read_bytes())
                    replay = subprocess.check_output([sys.executable, "-B", "report.py", label], cwd=work)
                require(raw == replay, "report "+label)
            elif not label.startswith("compile"):
                require(b"Ran 1 test" in raw and raw.strip().endswith(b"OK"), label)
    require(len(jobs) == 18, "job count")
    for code in ("ours", "arepo"):
        data = json.loads(gzip.decompress(sources[code+".json.gz"].read_bytes()))
        require(data["judge"] == sha((GAS / "judge.py").read_bytes()) and
                data["reader"] == sha((GAS / "arepo/compare.py").read_bytes()), "reader")
        require(data["threshold_source"] == sha((HERE.parent / "source-transfer/rows/early1.txt")
                                                .read_bytes()), "threshold")
        for row in (data["snapshots"][0], data["snapshots"][-1]):
            side = str(row["side"])
            archive = (GAS / "arepo/rows" / ("arepo-"+side+".json")).read_bytes()
            require(sha(archive) == data["pins"][side]["published"], "endpoint")
            counts = sorted((h["n"] for h in row["hosts"]), reverse=True)
            original = json.loads(archive)[code]
            require(counts[:10] == original["largest"] and
                    sum(n >= 100 for n in counts) == original["halos"], "FoF counts")
    print("Verified 18 receipts, four archive replays and four endpoint catalogues.")


if __name__ == "__main__":
    verify()
