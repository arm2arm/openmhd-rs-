"""Replay the three REANA phases using this measurement's workflow record."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
import uuid

import audit
import replay  # parent benchmark's Linux build and REANA launcher

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--binaries", type=Path, help="directory with the original Linux binaries")
    parser.add_argument("--prepare-only", action="store_true", help="write specifications without submitting")
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    record = replay.RECORD = json.loads((HERE/"provenance.json").read_text())
    binaries = args.binaries or replay.build(root)
    image = re.search("IMAGE = '([^']+)'", (replay.REPO/"scripts/reana_cases.py").read_text())[1]
    prefix = root/record["revision"][:8]
    campaign = "disk-"+uuid.uuid4().hex[:12]
    for phase in ("test", "short", "full"):
        exe = "isolated-disk-tests" if phase == "test" else "isolated-disk"
        binary = (binaries/exe).read_bytes()
        jobs = record["workflows"][phase]
        with ThreadPoolExecutor(len(jobs)) as pool:
            tasks = []
            for key, job in jobs.items():
                assert image.endswith("@sha256:"+job["image_sha256"])
                if args.binaries and replay.sha(binary) != job["inputs"]["solver"]:
                    sys.exit("The supplied binary differs from the original build")
                # The keys are test names, or method/case pairs.
                method, _, subcase = key.partition("/")
                group = phase + (method if subcase else "")
                folder = Path(str(prefix)+group)/(subcase or method)
                label = key.replace("/", "-").replace("_", "-")
                name = f"{campaign}-{phase}-{label}"
                tasks.append(pool.submit(replay.launch, folder, name, job, binary, image,
                                         args.prepare_only))
            for task in tasks:
                task.result()
        if phase != "test" and not args.prepare_only:
            audit.run(prefix, phase, root/phase)


if __name__ == "__main__":
    main()
