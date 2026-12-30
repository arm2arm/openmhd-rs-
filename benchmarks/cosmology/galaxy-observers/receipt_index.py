"""Audit existing branch REANA records and enumerate their replay inputs."""
import hashlib
import json
from pathlib import Path
import subprocess

HERE = Path(__file__).resolve().parent
COSMO = HERE.parent
C1 = COSMO / "nonlinear-clock/softening/histories/overlap"
FOLDERS = [C1, C1/"cohorts", COSMO/"parent-halo", HERE, HERE/"native"]
ROOT = COSMO.parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def source(name, group):
    if name == "solver" or name.endswith(".bin"):
        # The packet-specific replay checks these hashes.
        return None
    folders = FOLDERS[2:] if group.startswith("dense") else FOLDERS[:4] + [COSMO/"nonlinear-clock"]
    files = [d/name for d in folders if (d/name).is_file()]
    if len(files) != 1:
        raise ValueError(f"{group} has ambiguous source {name}")
    path, = files
    revision = None
    if group in ("obsbuild01", "obstests01") and path.parent == HERE:
        revision = "dafcb31e9"
    if group in ("densepre01", "densecases01") and path.parent == HERE/"native":
        revision = "e6356ba28"
    if revision:
        return subprocess.check_output(["git", "show", f"{revision}:{path.relative_to(ROOT)}"], cwd=ROOT)
    return path.read_bytes()


def inventory():
    names = set()
    for folder in FOLDERS:
        for record in sorted((folder/"controls").rglob("*.json")):
            group = record.stem
            prefix = "c1a30-" + group + "-"
            for row in json.loads(record.read_bytes()):
                workflow = row["name"]
                if workflow in names or not workflow.startswith(prefix) or not workflow.endswith(".1"):
                    raise ValueError(workflow)
                names.add(workflow)
                key = workflow[len(prefix):-2].replace("-", "_")
                log = (record.parent / (key+".txt")).read_bytes()
                if sha(log) != row["output_sha256"] or row["cpu"] != 1 or row["threads"] != 1:
                    raise ValueError("progress or resources " + workflow)
                for name, digest in row["inputs"].items():
                    data = source(name, group)
                    if data is not None and sha(data) != digest:
                        raise ValueError(f"{workflow} source {name}")
                kind = "preflight"
                if row["args"][-1] == "-v":
                    kind = "method"
                    if ("test_" + key not in log.decode() or b"Ran 1 test" not in log
                            or not log.strip().endswith(b"OK")):
                        raise ValueError(workflow)
                elif "snapshots_sha256" in row:
                    kind = "dense"
                elif group == "square01":
                    kind = "FoF"
                if group in ("obsbuild01", "obstests01"):
                    kind = "superseded-" + kind
                yield workflow, kind, row["memory"], row["output_sha256"], str(record.relative_to(COSMO))


if __name__ == "__main__":
    print("workflow\trole\tmemory\tprogress_sha256\trecord_from_benchmarks_cosmology")
    for item in inventory():
        print(*item, sep="\t")
