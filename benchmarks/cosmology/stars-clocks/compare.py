"""Compare one- and three-process G3 replays, including rejected trials."""

import json
import math
from pathlib import Path


def require(good, message):
    if not good:
        raise ValueError(message)


def read(n, mode):
    path = Path(f"{mode}{n}.txt")
    lines = path.read_text().splitlines()
    require(lines[-1] == f"verified {mode} {n}", f"{path} missing rank completions")
    rows = [json.loads(s[4:]) for s in lines if s.startswith("BOX ")]
    require([r["step"] for r in rows] == [0, 1, 2, 3], str(path))
    previous = 0
    for i, row in enumerate(rows):
        require(row["a"] == 0.01 + i * 1e-5, "unexpected epoch")
        require(max(row["mass_error"], row["momentum_error"]) < 1e-11, "conservation")
        if i:
            require(row["stars"] > previous and row["sfr"] > 0, "missing births")
            previous = row["stars"]
            bins, kicks = row["bins"], row["kicks"]
            if mode == "coarse":
                require(bins == [4096] and kicks == [0], "unexpected short correction")
            if mode in ("active", "retry"):
                require(sum(bins) == 4096 and sum(n > 0 for n in bins) >= 2, "mixed bins")
                require(sum(kicks[1:]) > 0 and len(bins) == len(kicks), "missing short kicks")
    return rows


def main():
    runs = {(n, mode): read(n, mode) for n in (1, 3) for mode in ("shared", "coarse", "active")}
    require(runs[3, "active"] == read(3, "retry"), "retry changed outcome")
    for n in (1, 3):
        for shared, coarse in zip(runs[n, "shared"], runs[n, "coarse"]):
            fields = shared.keys() - {"bins", "kicks"}
            require(all(shared[f] == coarse[f] for f in fields), "bin-zero mismatch")
        require(runs[n, "active"][-1]["hash"][1] != runs[n, "shared"][-1]["hash"][1],
                "unchanged dark state")
    worst = 0.0
    for mode in ("shared", "coarse", "active"):
        for serial, mpi in zip(runs[1, mode], runs[3, mode]):
            for f in ("a", "stars", "hash", "bins", "kicks"):
                require(serial[f] == mpi[f], f"{mode}, step {mpi['step']}, field {f}")
            for f in ("expected", "drawn", "sfr"):
                a, b = serial[f], mpi[f]
                require(math.isclose(a, b, rel_tol=1e-11), f"{mode}, source transfer {f}")
                if a:
                    worst = max(worst, abs(a - b) / max(abs(a), abs(b)))
    print(json.dumps({
        "same_coarse": True, "same_ranks": True, "same_retry": True,
        "max_relative_transfer_difference": worst,
        "max_mass_error": max(r["mass_error"] for rows in runs.values() for r in rows),
        "max_momentum_error": max(r["momentum_error"] for rows in runs.values() for r in rows),
        "adaptive_three_ranks": runs[3, "active"],
    }, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
