"""Compare two release builds with a signed B01 window and its predictor stream."""
import argparse
import gzip
import json
from pathlib import Path
import tempfile

from replay import replay, require, sha

DEFAULT = Path("tests/reference/m2c_oblique_wave")
WINDOW = 44
SIZE = 82500


def compare_window(base, candidate, catalog, wave, boost, output, root=DEFAULT):
    label = f"{wave}-{boost}"
    scalar = root/"b01-cleaning-w44-20261215"/str(WINDOW)
    origins = root/"b01-origins-w44-20261215"
    cases = scalar/"cases.json"
    case = json.loads(cases.read_bytes())[label]
    require(case["window"] == WINDOW and sha(catalog.read_bytes()) == case["catalog"], "reference inputs")
    histories = gzip.decompress((origins/(label+".bin.gz")).read_bytes())
    require(len(histories) == SIZE*5, "incomplete checkpoint chain")
    opening, terminal = histories[-2*SIZE:-SIZE], histories[-SIZE:]
    require(sha(opening) == case["parent"] and sha(terminal) == case["checkpoint"], "reference states")
    reference = json.loads(gzip.decompress((scalar/(label+"-svd.json.gz")).read_bytes()))["record"]
    require(reference["name"] == label and reference["matched"] is True
            and reference["hashes"]["comparison_native"] == case["native"]
            and reference["hashes"]["comparison_checkpoint"] == case["checkpoint"], "reference replay")
    order = [("base", base), ("candidate", candidate)]
    if boost == 2:
        order.reverse()
    trials = []
    result = dict(label=label, window=WINDOW, reference=case, predictors=reference["hashes"]["predictors"],
                  trials=trials, passed=False)
    with output.open("x") as record:
        try:
            for name, driver in order:
                with tempfile.TemporaryDirectory() as work:
                    parent = Path(work)
                    (parent/"catalog.txt").write_bytes(catalog.read_bytes())
                    (parent/"parent.bin").write_bytes(opening)
                    folder = parent/"replay"
                    replay(driver, cases, label, parent, folder)
                    report = json.loads((folder/"receipt.json").read_bytes())
                    trials.append(dict(build=name, seconds=report["seconds"], hashes=report["hashes"]))
                    require(report["matched"] and report["hashes"]["predictors"] == result["predictors"],
                            "different accepted or predictor stream")
                    require(report["hashes"]["binary"] == sha(driver.read_bytes()), "different solver")
                    endpoint = (folder/"checkpoint.bin").read_bytes()
                    require(endpoint[:64] == terminal[:64] and endpoint[96:104] == terminal[96:104]
                            and endpoint[136:-32] == terminal[136:-32], "different checkpoint state")
            elapsed = {row["build"]: row["seconds"] for row in trials}
            result.update(passed=True, ratio=elapsed["candidate"]/elapsed["base"])
        finally:
            json.dump(result, record, sort_keys=True, indent=2, allow_nan=False)
            record.write("\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("base", type=Path)
    cli.add_argument("candidate", type=Path)
    cli.add_argument("catalog", type=Path)
    cli.add_argument("wave", choices=["standing", "travelling"])
    cli.add_argument("boost", choices=[0, 2], type=int)
    cli.add_argument("output", type=Path)
    cli.add_argument("--root", type=Path, default=DEFAULT)
    compare_window(**vars(cli.parse_args()))
