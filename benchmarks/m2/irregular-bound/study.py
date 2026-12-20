"""Evaluate the frozen conditional error floors or verify archived witnesses."""

import argparse
from contextlib import nullcontext
import json
from pathlib import Path

import numpy as np

from dual import Bound, relative_lower
from frozen import BACKGROUND, fixture


SETS = (("cell_ls", (0,)), ("face_mean", (1,)), ("joint", (0, 1)))


def rms(divergence, v):
    return np.sqrt(np.sum(v[:, None]*divergence[:, :2]**2, axis=0))


def main(args):
    source = np.load(args.verify, allow_pickle=False) if args.verify else nullcontext()
    with source as saved:
        return evaluate(args, saved)


def evaluate(args, saved):
    all_witnesses, levels = {}, {}
    for n in (8, 16):
        maps, v, target, field, cubic, analytic, provenance = fixture(
            args.program.resolve(strict=True), args.inputs, args.family, n)
        if n == 8:
            caps = {"original_cubic": rms(cubic["divergence"], v), "analytic": rms(analytic, v)}
        fluctuation = target["average"]
        scale = float(v @ np.linalg.norm(fluctuation, axis=1))
        eta = float(v @ target["uncertainty"] + 8*np.finfo(float).eps*max(1., abs(field).max()))
        actual = float(v @ np.linalg.norm(cubic["field"] - BACKGROUND - fluctuation, axis=1))
        level = dict(provenance, target_l1=scale, uncertainty_l1=eta,
                     actual_cubic_relative_l1=actual/scale, analytic_rms=rms(analytic, v).tolist(),
                     cubic_rms=rms(cubic["divergence"], v).tolist(), comparisons={})
        for source, thresholds in caps.items():
            if n == 8 and source == "analytic":
                continue
            comparison = dict(caps=thresholds.tolist())
            best = 0.
            for label, choice in SETS:
                problem = Bound([maps[i] for i in choice], v, field, thresholds[list(choice)])
                key = f"n{n}_{source}_{label}"
                if saved is not None:
                    witnesses = saved[key]
                else:
                    witnesses = np.stack(problem.witnesses())
                if witnesses.shape != (2, len(choice), n**3) or not np.isfinite(witnesses).all():
                    raise ValueError("invalid witness array")
                all_witnesses[key] = witnesses
                rows = {}
                for name, z in zip(("direct", "dual"), witnesses):
                    record = problem.certificate(z)
                    record["relative_lower"] = relative_lower(record["physical_l1_lower"], scale, eta)
                    rows[name] = record
                    best = max(best, record["relative_lower"])
                comparison[label] = rows
            comparison["both_required_relative_lower"] = best
            level["comparisons"][source] = comparison
        levels[str(n)] = level
    if saved is not None and set(saved.files) != set(all_witnesses):
        raise ValueError("witness inventory")
    if args.generate:
        with args.generate.open("xb") as out:
            np.savez_compressed(out, **all_witnesses)
    return dict(family=args.family, levels=levels, whole_cf_space=False)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path, help="compiled rows.rs")
    parser.add_argument("family", choices=("xy", "xyz"))
    parser.add_argument("--inputs", type=Path, help="saved native case directories")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--generate", type=Path, help="new .npz witness file")
    mode.add_argument("--verify", type=Path, help="read .npz witnesses and skip optimization")
    print(json.dumps(main(parser.parse_args()), indent=2, allow_nan=False))
