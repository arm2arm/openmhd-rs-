"""Replay only the sealed REANA unit observations for the wall pressure slice."""
from hashlib import sha256
from pathlib import Path
import json
import re


def digest(s):
    return sha256(s.encode()).hexdigest()


def require(condition, label):
    if not condition:
        raise ValueError(label)


def replay(filename, pin, count):
    directory = Path(__file__).resolve().parent
    data = (directory / filename).read_text()
    require(digest(data) == pin, "different archive")
    record = json.loads(data)
    prefix = "om-wall-unit-" + record["source"][:7] + "-"
    jobs = record["jobs"]
    pilot = jobs[prefix + "preflight.1"]
    tests = sorted(re.findall(r"^(\w+): test$", pilot["output"], re.M))
    require(len(tests) == count and len(jobs) == count + 1, "incomplete test inventory")
    observations = []
    for name, row in jobs.items():
        raw = row["receipt"].splitlines()
        for key, value in (("wall", record["binary"]), ("execute.sh", digest(row["script"])),
                           ("progress", digest(row["output"]))):
            require(value + "  " + key in raw, name)
        require(raw[-1] == "complete" and "2147483648" in raw, name)
        if row is pilot:
            require("./wall --list " in row["script"], name)
            continue
        test = re.search(r"^test (\w+) \.\.\. ok$", row["output"], re.M)
        require(test and "1 passed; 0 failed" in row["output"], name)
        require("./wall --exact " + test[1] + " --nocapture" in row["script"], name)
        observations.append(test[1])
    require(sorted(observations) == tests, "case mismatch")
    print(f"| `{record['source'][:8]}` | {len(tests)} | {len(observations)} |")


if __name__ == "__main__":
    replay("unit.json", "0bb9c87f8dd1016c7fe4cfd53e3eb7f1abb11b2013a859616a7a77757c04848e", 13)
    replay("unit-corrected.json", "ce1daf935b3423b5fa5572aa6d3d2ac11b813e946e551c067a2ad92b2d90ed05", 18)
