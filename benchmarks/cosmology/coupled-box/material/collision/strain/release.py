"""Verify the frozen prerequisites before replaying the six strain collisions."""

from hashlib import sha256
import json

import strain_collision as experiment
from strain_collision import HERE, load, original, require


CONTROL = {
    "balance": (6, "71805ec4afb10d87003b7745394f237a9058b4a0a9e3d6014e0b2e0c3438150d"),
    "front": (6, "b0b2746de8c115cd363edcec7935c00faf3cebda15dbbc9a080e8a072deddeac"),
    "collision": (5, "6ac32f0b70a5babc0b6064c40aa355af2940a50938df3a0b37bdc9f85cdf46e5"),
    "strain": (6, "798820c5912bebf42745f0ebb6347ad37e0acb9e77c381076308b0f0a87fa362"),
    "rust": (35, "fa881efd56cc8fd7d3e0351923bcfe3b0365d5b09d7f5739e2ddb5f876f3a1a7"),
}
READER = "be302b8fad6279fd764dbd616a62e84040b1cd45"
PROTOCOL = "33c9ceaf743bdcc5f1ea44a676a8ebc5ffe57b598fcd60eace9c850e09eea8f5"


def prerequisites():
    require(sha256((HERE/"PROTOCOL.md").read_bytes()).hexdigest() == PROTOCOL, "protocol")
    rust = None
    for name, (count, pin) in CONTROL.items():
        folder = HERE/(name+"-controls")
        meta = load(folder/"provenance.json", pin)
        source = experiment.SOURCE if name == "rust" else READER
        require(len(meta["runs"]) == count and meta["revision"] == source, name+" controls")
        for key, job in meta["runs"].items():
            data = (folder/(key+".txt")).read_bytes()
            raw = data+b"\n"*job["trailing_lfs_removed"]
            require(job["return_code"] == 0 and job["threads"] == job["cpu"] == 1
                    and sha256(data).hexdigest() == job["archived_sha256"]
                    and sha256(raw).hexdigest() == job["output_sha256"], key+" receipt")
            if name == "rust":
                rust = meta
                require(job["inputs"] == {"solver": meta["binaries"]["sheet-force-tests"]}
                        and job["memory"] == "2Gi" and b"running 1 test\n" in raw
                        and b"test result: ok. 1 passed; 0 failed; 0 ignored;" in raw,
                        key+" Rust method")
            else:
                for file, digest in job["inputs"].items():
                    base = HERE if file.endswith("strain_collision.py") else HERE.parent
                    require(sha256((base/file).read_bytes()).hexdigest() == digest, file+" source")
                require(job["memory"] == "1Gi" and b"Ran 1 test in " in raw
                        and raw.rstrip().endswith(b"\nOK"), key+" Python method")
    baseline = load(HERE.parent/"results.json", experiment.RESULTS)
    require(baseline["passed"] and original.review(HERE.parent/"rows") == baseline,
            "changed original balance, shock or refinement result")
    return rust


def release():
    rust = prerequisites()
    rows = HERE/"rows"
    meta = load(rows/"provenance.json")
    require(all(meta[k] == rust[k] for k in ("revision", "source_tgz_sha256", "build_job",
                                              "profile", "lto", "codegen_units", "rustc")),
            "different test and trajectory builds")
    return experiment.review(rows)


if __name__ == "__main__":
    print(json.dumps(release(), sort_keys=True, indent=2, allow_nan=False))
