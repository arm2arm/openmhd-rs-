"""Verify the frozen Rust test receipts without executing simulations."""

from collections import Counter
import hashlib
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
ROOT = PROJECT / "crates/galaxy-sim"
REGRESSIONS = ("holes", "stars", "blocks", "collective")
PLAN = {
    "37b9d58e": REGRESSIONS,
    "73420a70": ("source_restart",),
    "0ce561da": ("pages",),
    "4ae487bf": (*REGRESSIONS, "source_restart", "motion"),
}


def require(ok, label):
    if not ok:
        raise ValueError(label)


def verify():
    receipts = json.loads((HERE / "receipts.json").read_bytes())
    totals = Counter()
    seen = set()
    for commit, targets in PLAN.items():
        for target in targets:
            prefix = ""
            if target == "pages":
                module = "cosmic/stars/checkpoint/divided/pages"
                prefix = module.replace("/", "::") + "::tests::"
                file = ROOT / "src" / (module + ".rs")
            else:
                file = ROOT / "tests" / f"cosmic_{target}.rs"
            tests = re.findall(r"#\[test\]\s*fn (\w+)\(", file.read_text())
            require(tests, target + " empty")
            binaries = set()
            for index, name in enumerate(tests):
                tag = "s30ck" + commit + target.replace("_", "") + f"-c{index}"
                entry = receipts[tag]
                require(entry["source"].startswith(commit), tag + " revision")
                require(entry["name"] == "om26-" + tag + ".1", tag + " workflow")
                require((entry["threads"], entry["cpu"], entry["memory"]) == (1, 1, "3Gi"),
                        tag + " resources")
                full = prefix + name
                require(entry["args"] == ["timeout", "420", "./solver", "--exact", full, "--nocapture"],
                        tag + " command")
                progress = entry["progress"]
                require("test " + full + " ... " in progress and
                        "test result: ok. 1 passed; 0 failed" in progress, tag + " failed")
                output = hashlib.sha256(progress.encode()).hexdigest()
                binary = entry["inputs"]["solver"]
                lines = entry["receipt"].splitlines()
                require(output == entry["output_sha256"] and binary + "  solver" in lines and
                        lines[-2:] == ["status 0", output + "  progress"], tag + " hashes")
                binaries.add(binary)
                seen.add(tag)
                totals[commit] += 1
            require(len(binaries) == 1, target + " changed binary")
    require(seen == set(receipts), "unexpected workflows")
    require(list(totals.values()) == [21, 4, 2, 26], "wrong case counts")
    print("Verified", len(seen), "independent Rust cases", dict(totals))


if __name__ == "__main__":
    verify()
