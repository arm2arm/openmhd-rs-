"""Run one arm of the split projection comparison with its pinned opening catalogue."""

import argparse
from collections import Counter
import gzip
import json
import os
from pathlib import Path
import subprocess

from evolution_inputs import ROUNDED_CHART, sha
from review_boost import checkpoint_workflow_id
from review_initial import require
from review_split_boost_step import COMPACT
from split_projection import CATALOG, MODES, WAVES

OPTIONS = {**MODES, "compact": COMPACT}
ROOT = Path(__file__).resolve().parents[3]
OPENING = ROOT / "tests/reference/m2c_oblique_wave/b01-cleaning-w36-20261214/catalog.txt.gz"


def run(driver, source, workflow, output, arm, wave, boost):
    driver = driver.resolve(strict=True)
    workflow = checkpoint_workflow_id(workflow)
    catalog = gzip.decompress(OPENING.read_bytes())
    require(sha(catalog) == CATALOG, "registered W1 catalogue")
    args = [OPTIONS[arm], wave, "catalog.txt", "4", "128", "8", str(boost)]
    case = dict(args=args, n=8, mesh="regular", motion="deforming", cap_count=128, event_level=8, threads=4,
                wave=wave, boost=boost, source=source, binary=sha(driver.read_bytes()),
                catalog_sha256=CATALOG, periodic_chart=ROUNDED_CHART)
    folder = output / f"{arm}-{wave}-{boost}"
    folder.mkdir(parents=True)
    (folder / "catalog.txt").write_bytes(catalog)
    env = dict(os.environ, RAYON_NUM_THREADS="4", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1")
    with (folder / "stdout.raw").open("xb") as out, (folder / "stderr").open("xb") as err:
        subprocess.run([driver, *args], cwd=folder, env=env, stdout=out, stderr=err, timeout=1100, check=True)
    raw = (folder / "stdout.raw").read_bytes()
    counts = Counter(line.partition(b" ")[0].decode("ascii") for line in raw.splitlines())
    require(counts["CELL"] == 1024 and counts["EVENT_STEP"] == 1 and not (folder / "stderr").read_bytes(),
            "one clean native step")
    native = dict(case=case, workflow=workflow, returncode=0, timed_out=False, stdout_sha256=sha(raw),
                  native_stdout_bytes=len(raw), counts=counts)
    (folder / "native.json").write_text(json.dumps(native, sort_keys=True, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("source", help="full git revision used to build the driver")
    parser.add_argument("workflow", help="slurm/<job id> or REANA workflow UUID")
    parser.add_argument("output", type=Path)
    parser.add_argument("arm", choices=OPTIONS)
    parser.add_argument("wave", choices=WAVES)
    parser.add_argument("boost", type=int, choices=range(3))
    args = parser.parse_args()
    run(**vars(args))


if __name__ == "__main__":
    main()
