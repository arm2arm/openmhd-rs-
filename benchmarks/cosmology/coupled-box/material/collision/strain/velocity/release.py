"""Check the 18 controls and the build, then replay the six collisions."""
import gzip
from hashlib import sha256
import json

from velocity import HERE, STOPPED, load, original, require, review, stop

BUILD = ("binaries", "build_job", "codegen_units", "lto", "profile", "revision", "rustc", "source_tgz_sha256")
EARLIER = HERE.parent/"rows"/(STOPPED+".txt.gz")


def controls(folder):
    meta = load(folder/"provenance.json")
    kinds = [key.split("-")[0] for key in meta["runs"]]
    require({k: kinds.count(k) for k in kinds} == {"old": 1, "reader": 4, "rust": 13}, "control inventory")
    require({p.name.split(".")[0] for p in folder.glob("*.txt*")} == meta["runs"].keys(), "control files")
    for key, job in meta["runs"].items():
        old = key.startswith("old-")
        data = (folder/(key+(".txt.gz" if old else ".txt"))).read_bytes()
        raw = gzip.decompress(data) if old else data
        require(sha256(data).hexdigest() == job["archived_sha256"]
                and sha256(raw).hexdigest() == job["output_sha256"]
                and job["cpu"] == job["threads"] == 1 and job["return_code"] == int(old), key+" receipt")
        if key.startswith("reader-"):
            for name, digest in job["inputs"].items():
                found = next(d/name for d in (HERE, HERE.parent, HERE.parent.parent) if (d/name).exists())
                require(sha256(found.read_bytes()).hexdigest() == digest, name+" source")
            require(b"Ran 1 test in " in raw and raw.rstrip().endswith(b"\nOK"), key)
        else:
            binary = meta["binaries"]["sheet-force" if old else "sheet-force-tests"]
            require(job["inputs"] == {"solver": binary}, key+" binary")
        if key.startswith("rust-"):
            require(b"test result: ok. 1 passed; 0 failed; 0 ignored;" in raw, key)
        if old:
            text = raw.decode("ascii")
            before = gzip.decompress(EARLIER.read_bytes()).decode("ascii")
            require(text.split("Error:")[0] == before.split("Error:")[0], "changed old mode")
            stopped = stop(text)
    require(stopped["step"] == 1258, "other step")
    return meta, stopped


def release():
    meta, stopped = controls(HERE/"controls")
    rows = load(HERE/"rows"/"provenance.json")
    require(all(meta[k] == rows[k] for k in BUILD), "different builds")
    return dict(review(HERE/"rows"), old_mode_stop=stopped)


if __name__ == "__main__":
    print(json.dumps(release(), indent=1, sort_keys=True, allow_nan=False))
