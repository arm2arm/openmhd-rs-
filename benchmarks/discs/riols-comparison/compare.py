"""Recompute the dimensionless Riols comparison from the fixed disc archives."""

import csv
import gzip
import hashlib
import io
import json
import math
from pathlib import Path


HERE = Path(__file__).resolve().parent
GAMMA = 5 / 3

# Riols, Latter & Paardekooper (2017), Table 1, horizontal width 20 H0.
# Name, beta, averaging duration in 1/Omega, Q, Hxy, Gxy, alpha.
TABLE_1 = (
    ("PL20-64", 20, 500, 1.14, 0.00198, 0.00751, 0.0176),
    ("PL20-128", 20, 3000, 1.24, 0.00411, 0.00915, 0.02005),
    ("PL20-512", 20, 200, 1.26, 0.00594, 0.00963, 0.0226),
    ("PL20-512-β10", 10, 200, 1.27, 0.0091, 0.0157, 0.039),
)
GAS = {"a": ("a-long", 10, 5, 200), "b": ("b", 10, 8, 100), "c": ("c-long", 20, 5, 300)}
DUST = (("e", 100), ("f", 100), ("d", 100), ("g", 100), ("d", 50), ("w", 50))


def archive():
    """Verify every file before parsing its tab-separated rows."""
    tables = {}
    for line in (HERE / "inputs.sha256").read_text().splitlines():
        digest, name = line.split()
        raw = (HERE.parent / name).read_bytes()
        if name in tables or hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f"duplicate or changed input: {name}")
        if name.endswith(".gz"):
            raw = gzip.decompress(raw)
        tables[name] = list(csv.DictReader(io.StringIO(raw.decode("ascii")), delimiter="\t"))
    return tables


def history(table, end):
    """Keep the last of consecutive restart copies. Only wall time may differ."""
    rows = []
    for record in table:
        row = {k: float(v) for k, v in record.items() if k != "seconds"}
        if not all(map(math.isfinite, row.values())) or min(row["mass"], row["pressure"]) <= 0:
            raise ValueError("invalid physical record")
        if rows and row["time"] == rows[-1]["time"]:
            if rows.pop() != row:
                raise ValueError(f"conflicting restart at {row['time']}")
        if row["time"] != len(rows) / 10:
            raise ValueError(f"unexpected time {row['time']}, expected {len(rows) / 10}")
        rows.append(row)
    if len(rows) != end * 10 + 1:
        raise ValueError(f"expected records through {end}")
    return rows


def gas_means(rows):
    """Mean of each instantaneous ratio and the ratio of the time integrals."""
    def mean(value):
        # The history has uniform spacing, including both window endpoints.
        return math.fsum((value(a) + value(b)) / 2 for a, b in zip(rows, rows[1:])) / (len(rows) - 1)

    def stress(row):
        return row["reynolds"] + row["gravity"]

    conversion = 2 / (3 * GAMMA)
    transport = mean(stress)
    balance = transport / mean(lambda r: r["pressure"])
    return dict(mean_Q=mean(lambda r: math.sqrt(GAMMA) * r["sound"] / r["mass"]),
                mean_alpha_2017=conversion * mean(lambda r: stress(r) / r["pressure"]),
                alpha_2017_from_means=conversion * balance, stress_over_pressure=balance,
                gravity_share=mean(lambda r: r["gravity"]) / transport)


def dust_model(st):
    """Riols et al. (2020) Eq. 24 with the paper's beta=20 parameters."""
    if not 0.0016 <= st <= 0.16:
        return None
    return 1 / math.sqrt(1 + st * 1.3 * (2.77 + 1) * 0.44**2 / 0.013)


def reduce_gas(tables):
    out = []
    for run, (file, beta, cells, end) in GAS.items():
        rows = history(tables[f"gravitoturbulence/rows/{file}.tsv.gz"], end)
        windows = [(50, 100)] + ([(100, end)] if end > 100 else [])
        for start, stop in windows:
            out.append(dict(run=run.upper(), window=[start, stop], beta=beta, cells_per_H0=cells,
                            **gas_means(rows[10 * start:10 * stop + 1])))
    return out


def reduce_dust(tables):
    layers = tables["dust-layers/layers.tsv"]
    profiles = {(r["run"], int(r["start"])): r for r in layers}
    if len(layers) != len(DUST) or profiles.keys() != set(DUST):
        raise ValueError("missing, duplicate or unexpected layer window")
    histories = {name: history(tables[f"dust-layers/rows/{name}.tsv.gz"], 100 if name == "w" else 200)
                 for name in "efdgw"}
    out = []
    for run, start in DUST:
        profile = profiles[run, start]
        stop = int(profile["end"])
        if stop != 2 * start or int(profile["pictures"]) != (stop - start) // 2 + 1:
            raise ValueError(f"{run}: inconsistent snapshot window")
        st = float(profile["stopping"])
        dust = float(profile["dust_height"])
        rows = histories[run][start * 10:stop * 10 + 1]
        out.append(dict(run=run.upper(), window=[start, stop], beta=10, width_H0=40 if run == "w" else 20,
                        initial_St=float(profile["stokes"]), estimated_St=st,
                        gas_rms_H0=float(profile["gas_height"]), dust_rms_H0=dust,
                        rms_ratio=float(profile["ratio"]), dust_height_in_cells=dust / float(profile["cell"]),
                        peak_dust_to_gas=max(r["dustiest"] for r in rows), model_2020_beta20=dust_model(st)))
    return out


def comparison():
    tables = archive()
    published = [dict(run=name, beta=beta, duration=duration, mean_Q=q, reynolds=r, gravity=g,
                      gravity_share=g / (r + g), mean_alpha_2017=alpha)
                 for name, beta, duration, q, r, g, alpha in TABLE_1]
    return dict(time_unit="1/Omega", riols_2017_table_1=published,
                gas=reduce_gas(tables), dust=reduce_dust(tables))


if __name__ == "__main__":
    print(json.dumps(comparison(), ensure_ascii=False, indent=2, allow_nan=False))
