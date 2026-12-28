#!/usr/bin/env python3
"""Verify the frozen torque controls and both comparison releases from their reduced rows."""
from collections import Counter
from hashlib import sha256
import json

import compare
from compare import HERE, require

CONTROLS = {
    "controls": ("f6c5aa4088877ec03ffefc2a8b1ed69ca4122007ecbbb9fe9ef8bfc11b3f6019", {"tq27p": 11}),
    "comparison-controls": ("c804868717094d23666ff14337ff39870e2adc25a674defd397a8120b1ba3aa6", {"tq27q": 6}),
    "strict-controls": ("3e1cbfe355a9346f090638032920710a893e00d3fdccfa489e578ef961e398af", {"tq27v": 12}),
    "strict-comparison-controls": ("c4d7290c1dd7f8ff911aa85e1d1cd97af1e720aace7d5c689314831e95324b80", {"tq27w": 6}),
    "rust-controls": ("08f78243a1360643812529d2f9c87fb1d3fc9fe4416f3f991df3fa1457cc240f",
                      {"tq27t": 18, "tq28t": 2, "tq27c": 6, "tq27m": 6}),
}
RELEASES = {
    32: "7b17c46b06b13618f5e204f42df69c4e665adb264256fa89669790cca101c008",
    64: "9b5e5ce5a00bd315b492e31cac78520848a2a1cd78f0608e9f977c8c023fddf0",
}


def control_packet(folder, digest, groups, scripts=None):
    raw = (folder/"provenance.json").read_bytes()
    require(sha256(raw).hexdigest() == digest, f"changed manifest in {folder}")
    meta = json.loads(raw)
    require(Counter(job["group"] for job in meta["runs"].values()) == groups, "control inventory")
    for key, job in meta["runs"].items():
        data = (folder/(key+".txt")).read_bytes()
        args = job["args"]
        require(job["return_code"] == 0 and job["cpu"] == job["threads"] == 1
                and job["resources"][:2] == ["x86_64", "1"]
                and sha256(data).hexdigest() == job["archived_sha256"]
                and sha256(data+b"\n"*job["trailing_lfs_removed"]).hexdigest() == job["output_sha256"],
                "control receipt "+key)
        if args[0] == "./solver":
            require(job["memory"] == "2Gi" and job["inputs"]["solver"] in meta["binaries"].values()
                    and args[1].split("::")[-1] == key and "--exact" in args
                    and f"test {args[1]} ... ok".encode() in data
                    and b"test result: ok. 1 passed; 0 failed; 0 ignored;" in data, "Rust "+key)
        else:
            require(job["memory"] == "1Gi" and args[:2] == ["python3", "-B"]
                    and args[3].endswith(".test_"+key) and args[3].encode() in data
                    and b"Ran 1 test" in data and data.strip().endswith(b"OK"), "reader "+key)
            if scripts is not None:
                require(all(scripts[k] == h for k, h in job["inputs"].items()), "reader source "+key)
    return meta


def review():
    base = HERE.parent.parent
    scripts = {f.name: sha256(f.read_bytes()).hexdigest()
               for folder in (base, base/"field", HERE.parent, HERE) for f in folder.glob("*.py")}
    for name, (digest, groups) in CONTROLS.items():
        # The earlier controls ran against superseded source. Only the strict
        # reader jobs must bind to the current native reader.
        meta = control_packet(HERE/name, digest, groups, scripts if name.startswith("strict") else None)
        if name == "rust-controls":
            require(meta["revision"] == compare.SOURCE and
                    {key for key, job in meta["runs"].items() if job["group"] == "tq28t"} ==
                    {"initial_frame_records_every_cell_and_its_density", "torque_ledger_preserves_kinetic_step"},
                    "replacement controls")
    for last, digest in RELEASES.items():
        report = compare.review(HERE, last)
        require(report["passed"] and report["clocks"][str(last)]["manifest"] == digest
                and json.loads((HERE/f"through-{last}.json").read_bytes()) == report, "torque replay")
    return report


if __name__ == "__main__":
    review()
    print("Verified 67 controls, 24 original native hashes and 16 torque histories.")
