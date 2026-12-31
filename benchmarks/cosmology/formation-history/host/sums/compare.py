"""Audit new source sums against the earlier 8→16 and direct 16-rank C3 histories."""
import argparse
import json
from pathlib import Path
import re
import sys
import zipfile

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent))
from measure import (CASES, clocks, continuity, cosmic_profile, digest, field, inspect, read,
                     require, restart_payload, table)
from run import command
from verify import E, HERE, MPI, SCRIPTS, receipt, sha, verify

NAMES = {"transfer", "prefix", "adaptive", "resume"}
SMALL = BASE.parents[2]/"source-restart/budgets/evidence/receipts.json"


def authenticate(records):
    parent = read(E/"parent.json")
    small = read(SMALL)
    solver = small["direct3"]["inputs"]["solver"]
    require(all(row["inputs"]["mpi.tar"] == MPI and row["inputs"]["solver"] == solver
                for row in small.values()), "small MPI reference")
    require(records.keys() == NAMES, "coverage")
    for key, job in records.items():
        rank = CASES[key][0]
        inputs = {"solver": solver, "mpi.tar": MPI, "run.py": sha(HERE/"run.py"),
                  "parent.py": sha(HERE/"parent.py"), "parent.json": sha(E/"parent.json"),
                  "parent.bin": parent["parent"], "cosmic_groups.py": sha(SCRIPTS/"cosmic_groups.py")}
        if key == "resume":
            prior = records["prefix"]["progress"]
            inputs["previous.zip"], = re.findall(r"^OUTPUT state.zip (\w+) \d+$", prior, re.M)
            require("RESUME "+field(prior, "FILES")["restart.bin"] in job["progress"], "prefix")
        text = receipt(job, "6ac404a03", key, inputs,
                       ["timeout", "2700", "python3", "-B", "run.py", key], rank, "24Gi")
        profile = cosmic_profile.read(text)
        require(field(text, "COMMAND") == command(key, parent["anchor"]) and
                profile["ranks"] == rank and profile["threads"] == [1]*rank and
                profile["balance"] == "CountedSinglePass" and text.endswith("verified "+key+"\n"),
                "driver recipe "+key)
    return parent


def differences(left, right):
    delta = {}
    for a, b in zip(table(left), table(right), strict=True):
        require(a.keys() == b.keys() and a["step"] == b["step"], "aligned steps")
        delta[a["step"]] = {k: [a[k], b[k]] for k in a if a[k] != b[k]}
    return delta


def compare(records, data):
    old = verify(E)
    incoming = data["cases"]
    tables = data["tables"]
    require(incoming.keys() == tables.keys() == NAMES, "saved cases")
    changed = {}
    for key, run in incoming.items():
        text = records[key]["progress"]
        files = field(text, "FILES")
        require(run["snapshot"] == files["a-"+CASES[key][2]+".bin"] and
                run["source_steps"] == clocks(text) and
                tables[key].keys() == {name for name in files if name.endswith((".tsv", ".txt"))}
                and all(digest(v.encode("ascii")) == files[k] for k, v in tables[key].items()),
                "snapshot, clocks and tables")
        previous = old["cases"][key]
        require(tables[key].keys() == old["tables"][key].keys(), "complete table inventory")
        if key == "transfer":
            require(field(text, "TRANSFER") == previous["transfer"] and
                    run["snapshot"] == previous["snapshot"], "parent identity")
            continue
        changed[key] = dict(
            matched_catalogue=run["catalogue_sha256"] == digest(catalogue(previous)),
            matched_clocks=run["source_steps"] == previous["source_steps"],
            other_physical_tables_equal=all(v == old["tables"][key].get(k)
                for k, v in tables[key].items() if k not in ("sources.tsv", "history.tsv")),
            source_deltas=differences(old["tables"][key]["sources.tsv"], tables[key]["sources.tsv"]))
        if key in ("adaptive", "resume"):
            changed[key]["same_native_rows"] = (
                run["rows"] == old["restart_payload"]["native_rows"][key])
    return dict(restart=continuity(incoming, tables), versus_earlier=changed)


def catalogue(row):
    return json.dumps([row[k] for k in ("groups", "dark_members", "gas", "normalized_momentum")],
                      sort_keys=True, allow_nan=False).encode()


def reduce(folder, records, parent):
    results = {}
    histories = {}
    for key, record in records.items():
        path = folder/key/"state.zip"
        row, histories[key] = inspect(key, record, path, parent)
        with zipfile.ZipFile(path) as z:
            payload = z.read("a-0.5.bin" if key == "transfer" else "restart.bin")
        report = {k: row[k] for k in ("state", "snapshot", "source_steps", "retained", "retention",
                  "normalized_momentum", "driver_s", "host", "baryon_error", "passed") if k in row}
        report["rows"] = restart_payload(payload)
        report["catalogue_sha256"] = digest(catalogue(row))
        if "rates" in row:
            report["ledger_error"] = row["rates"]["max_relative_baryon_error"]
        results[key] = report
    return dict(cases=results, tables=histories)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path, nargs="?", help="CASE/state.zip tree for the new build")
    args = cli.parse_args()
    jobs = read(BASE/"runs.json")
    initial = authenticate(jobs)
    if args.folder is not None:
        data = reduce(args.folder, jobs, initial)
        data["comparison"] = compare(jobs, data)
        print(json.dumps(data, sort_keys=True, indent=2, allow_nan=False))
    else:
        data = read(BASE/"results.json")
        require(compare(jobs, data) == data["comparison"], "saved comparison")
        require(data["comparison"]["restart"]["passed"], "strict restart")
        for key in NAMES - {"transfer"}:
            run = data["cases"][key]
            require(run["passed"] and run["retention"] >= .9 and
                    max(run["ledger_error"], run["baryon_error"]) < 1.e-9, "halo and mass limits")
        print(data["comparison"]["restart"]["checks"])
