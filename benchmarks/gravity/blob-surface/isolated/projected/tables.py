#!/usr/bin/env python3
"""Regenerate the printed positive-spin tables from committed measurements, without native files."""
import argparse
from hashlib import sha256
import json

from report import HERE, RELEASES, require


def measured(folder, digest, key):
    raw = (folder/"provenance.json").read_bytes()
    require(sha256(raw).hexdigest() == digest, "changed release")
    job = json.loads(raw)["runs"][key]
    data = (folder/(key+".txt")).read_bytes()
    require(sha256(data).hexdigest() == job["archived_sha256"] and job["return_code"] == 0,
            "changed reduction "+key)
    row = json.loads(data)
    require(row["passed"] and not row["failed"], "failed case "+key)
    return row


def torque():
    from verify import RELEASES as original

    for n in (8, 16):
        for steps, manifest in original.items():
            folder = HERE.parent/"torque"/f"steps-{steps}"
            a, b = [measured(folder, manifest, f"{seed}-plus-{n}")["torque"] for seed in ("guide", "zero")]
            guide, zero = a["measured"]*100, b["measured"]*100
            polar = a["integrated"]["polar"]["tension"]/a["scale"]
            line = (f'| {n}³ | {steps} | {zero:+.5f}% | {guide:+.5f}% | {guide-zero:+.5f} '
                    f'| {a["terms"]["tension"]*100:+.5f} | {polar*100:+.5f} |')
            print(line.replace("-", "−"))


def cloud(table):
    from ladder import ACCEPTED

    for n in (8, 16, 32):
        folder, digest = (HERE/"fine", ACCEPTED) if n == 32 else (HERE/"steps-64", RELEASES[64][1])
        row = measured(folder, digest, f"guide-plus-{n}")
        metrics, thermal = row["core"], row["thermal"]
        if table == "cloud":
            changes = [100*(metrics[key]-1) for key in ("mass_ratio", "specific_angular_ratio", "magnetic_ratio")]
            mass, spin, field = changes
            print(f'| {n}³ | {row["density_ratio"][0]:.4f} | {max(row["density_ratio"]):.4f} | {mass:+.3f}% '
                  f'| {spin:+.3f}% | {field:+.3f}% | {metrics["polar_outward"]:.3g} '
                  f'| {100*row["impulse_distortion"]:.2f}% |')
        else:
            d = row["measured"]
            print(f'| {n}³ | {d["min_pressure"]:.5f} | {row["energy"]["max_abs_defect"]:.3e} '
                  f'| {thermal["min_step_change"]:+.3e} | {d["div_cell_ls_rms"]:.3e} '
                  f'| {d["div_face_mean_rms"]:.3e} | {d["div_face_limited_rms"]:.3e} |')


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("table", choices=("torque", "cloud", "budgets"))
    table = cli.parse_args().table
    if table == "torque":
        torque()
    else:
        cloud(table)
