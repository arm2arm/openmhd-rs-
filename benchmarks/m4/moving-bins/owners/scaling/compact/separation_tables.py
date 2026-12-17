"""Cross-check each timed trajectory against its own build and reconstruct the table."""
from statistics import median
import math
from close_archive import rows
from compare_checkpoints import histories, require
from plane_rows import without_timing

LABEL = "trial-n8-r4-t2"


def reading(record, reference):
    require(record["case"] == reference["case"], "wrong timing build")
    require(record["checkpoint"] == reference["checkpoint"], "changed checkpoint")
    wall = record["seconds"]
    require(0 < wall < math.inf, "timing duration")
    proof = []
    for rank, old in zip(record["ranks"], reference["ranks"], strict=True):
        require(rank["trace"] == old["trace"], "changed tick")
        windows = rows(rank, "diagnostics", "WINDOW")
        require([int(w[2]) for w in windows] == list(range(1, 17)), "timing clock")
        phase = [float(w[-1]) for w in windows]
        require(all(0 <= t < math.inf for t in phase) and 0 < sum(phase) <= wall, "proof duration")
        proof.append(sum(phase))
    histories(without_timing(reference), without_timing(record))
    return max(proof), wall


def measurements(pairs, control, filtered, runner, pair_driver):
    require(len(pairs) == 6 and len({p["workflow"] for p in pairs}) == 6, "timing workflows")
    series = []
    for i, p in enumerate(pairs):
        spec = p["spec"]
        order = ["reference", "filtered"]
        if i % 2:
            order.reverse()
        require(spec["trial"] == i and spec["order"] == order, "run order")
        require(spec["runner"] == runner and spec["pair"] == pair_driver, "timing runner")
        require(set(p["results"]) == set(spec["cases"]) == set(order), "pair members")
        row = []
        for tag, base in (("reference", control), ("filtered", filtered)):
            require(spec["cases"][tag] == base[LABEL]["case"], "timing spec")
            row.extend(reading(p["results"][tag], base[LABEL]))
        series.append(row)
    return series


def table(series):
    yield "| Pair | First | Proof reference | Wall reference | Proof filtered | Wall filtered |"
    yield "| --- | --- | ---: | ---: | ---: | ---: |"
    for i, sample in enumerate(series):
        first = "filtered" if i % 2 else "reference"
        yield f"| {i+1} | {first} | " + " | ".join(f"{t:.3f}" for t in sample) + " |"
    yield "| Median | both | " + " | ".join(f"{median(col):.3f}" for col in zip(*series)) + " |"


if __name__ == "__main__":
    from test_close_separation import Separation

    Separation.setUpClass()
    print(*table(Separation.timings()), sep="\n")
