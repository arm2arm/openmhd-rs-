"""Audit REANA receipts, saved projections, host associations, ledgers and restarts."""
from io import StringIO
from math import fsum
from pathlib import Path
import re
import sys

from measure import (CASES, HERE, clocks, continuity, cosmic_profile, digest, epochs,
                     field, rates, read, require, steps, table)
from parent import COUNT, DIGEST, WIDTH
from run import command

sys.path.insert(0, str(HERE/"dense"))
from select_host import parent_name, ranking
from interrupted import summaries

ROOT = HERE.parents[3]
SCRIPTS = ROOT/"scripts"
E = HERE/"evidence"
D = HERE/"dense/evidence"
OLD_READER = "05cde7b2c2fb8a115c3b793c8724f22da7eaa490fb872b86e4b28fdef9e21a41"
OLD_DRIVER = "ca7c276c3c4a030ba90e17eef0a18987f8e28680b4e7b4cf90d625ff7fda45ed"
MPI = "8a311d773305e02e310380531e8c11b4a420df5952b31dca7cfad22ee4933095"


def sha(path):
    return digest(path.read_bytes())


def receipt(job, rev, key, inputs, args, cpu, memory, output=None):
    if output is None:
        output = job["progress"]
    proof = job["receipt"].splitlines()
    h = digest(output.encode())
    workflow = "om26-c3h30"+rev[:8]+key.replace("_", "-")+"-test.1"
    require(job["source"].startswith(rev) and job["name"] == workflow and
            job["cpu"] == cpu and job["threads"] == 1 and job["memory"] == memory and
            job["args"] == args and job["inputs"] == inputs, "recipe "+key)
    require(job["output_sha256"] == h and proof[-2:] == ["status 0", h+"  progress"] and
            all(v+"  "+k in proof for k, v in inputs.items()), "receipt "+key)
    return output


def preflight():
    parent = read(E/"parent.json")
    meta = read(E/"parent-receipt.json")
    receipt(meta, "217f81c98", "host", {"parent.bin": DIGEST, "cosmic_groups.py": OLD_READER,
            "parent.py": sha(HERE/"parent.py")}, ["python3", "-B", "parent.py", "parent.bin"],
            1, "6Gi", (E/"parent.json").read_text())
    require(parent["parent"] == DIGEST and parent["anchor"] in parent["dark_members"] and
            parent["host"]["count"]["dark"] == len(parent["dark_members"]) ==
            parent["groups"]["largest_dark_group"] and parent["host"]["count"]["gas"] >= 41,
            "redshift-one host")
    controls = read(E/"controls.json")
    ts = SCRIPTS/"test_cosmic_groups.py"
    source = ROOT/"crates/galaxy-sim/tests/cosmic_parent.rs"
    names = re.findall(r"def (test_\w+)\(", ts.read_text()) + re.findall(
        r"#\[test\]\s*fn (\w+)\(", source.read_text())
    require(len(names) == 13 and controls["runs"].keys() == set(names) and
            controls["revision"].startswith("c4b5dc17b"), "control coverage")
    for key in names:
        if key.startswith("test_"):
            inputs = {f.name: sha(f) for f in (ts, SCRIPTS/"cosmic_groups.py")}
            args = ["python3", "-B", ts.name, "Groups."+key, "-v"]
            result = "Ran 1 test"
        else:
            inputs = {"solver": controls["units"]}
            args = ["./solver", "--exact", key, "--nocapture"]
            result = "1 passed; 0 failed"
        out = receipt(controls["runs"][key], controls["revision"], key, inputs, args, 1, "2Gi")
        require(result in out and key in out, "test "+key)
    inventory = read(HERE/"dense/inventory.json")
    choices = []
    for z in (5, 4, 3):
        file = D/f"z{z}.json"
        name = parent_name(z)
        files = [HERE/"parent.py", SCRIPTS/"cosmic_groups.py",
                 HERE/"dense/select_host.py", HERE/"dense/inventory.json"]
        inputs = {f.name: sha(f) for f in files}
        inputs[name] = inventory[name]["sha256"]
        receipt(read(D/f"z{z}-receipt.json"), "ed2fafed2", "dense"+str(z), inputs,
                ["python3", "-B", "select_host.py", str(z)], 1, "6Gi", file.read_text())
        data = read(file)
        require(data["parent"] == inputs[name] and data["a"] == 1/(1+z)
                and len(data["dense"]) == inventory[name]["above"], name)
        for group in data["candidates"]:
            dense = [r for r in data["dense"] if r["lead"] == group["leader_dark_row"]]
            require(group["count"]["dark"] >= 64 and group["count"]["gas"] >= 41 and dense and
                    group["dense_mass"] == fsum(r["mass"] for r in dense), "selection")
            choices.append(group)
    winner = read(D/"z4.json")
    require(winner["host"] == min(choices, key=ranking) and
            winner["anchor"] in winner["dark_members"], "redshift-four host")
    return controls


def verify(folder):
    controls = preflight()
    early = folder == D
    if early:
        controls = retry_controls(controls)
    parent_file = folder/("z4.json" if early else "parent.json")
    parent = read(parent_file)
    runs, report = read(folder/"runs.json"), read(folder/"results.json")
    cases, tables = report["cases"], report["tables"]
    require(cases.keys() == runs.keys() == tables.keys() ==
            {k for k in CASES if k.startswith("z4") == early}, "case coverage")
    for key, job in runs.items():
        n, eta, end = CASES[key]
        a, seed, original = epochs(key)
        inputs = {"solver": controls["solver"], "mpi.tar": MPI,
                  "cosmic_groups.py": sha(SCRIPTS/"cosmic_groups.py"),
                  "parent.py": sha(HERE/"parent.py"), "parent.json": sha(parent_file),
                  "parent.bin": original, "run.py": sha(HERE/"run.py") if early else OLD_DRIVER}
        if key == "resume":
            previous, = re.findall(r"^OUTPUT state.zip (\w+) \d+$", runs["prefix"]["progress"], re.M)
            inputs["previous.zip"] = previous
            require("RESUME "+cases["prefix"]["snapshot"] in job["progress"], "restart input")
        prog = receipt(job, "1c318433a" if early else "6b9937889", key, inputs,
                       ["timeout", "2700", "python3", "-B", "run.py", key], n, "24Gi")
        profile = cosmic_profile.read(prog)
        require(field(prog, "COMMAND") == command(key, parent["anchor"]) and
                profile["ranks"] == n and profile["threads"] == [1]*n and
                profile["balance"] == "CountedSinglePass" and prog.rstrip().endswith("verified "+key),
                "MPI command")
        r, t = cases[key], tables[key]
        manifest = field(prog, "FILES")
        require(r["snapshot"] == manifest["a-"+end+".bin"] and
                set(t) == {s for s in manifest if s.endswith((".tsv", ".txt"))} and
                all(digest(v.encode()) == manifest[k] for k, v in t.items()), "file checksums")
        require(r["source_steps"] == clocks(prog) and r["domains"] == profile["domains"]
                and r["driver_s"] == profile["phases"]["all"]["max_ns"]/1.e9, "timing and clocks")
        require(r["host"] in r["groups"]["groups"] and
                len(set(r["dark_members"])) == r["host"]["count"]["dark"] and
                len(set(r["dark_members"]) & set(parent["dark_members"])) == r["retained"] and
                r["retention"] == r["retained"]/len(parent["dark_members"]), "dark membership")
        require(abs(r["gas"]["volume"]/WIDTH**3-1) < 1.e-9, "box volume")
        if key.endswith("transfer"):
            check = field(prog, "TRANSFER")
            require(r["transfer"] == check and check["max_volume_error"] <= 1.e-8 and
                    check["dark"] == check["gas"] == COUNT and r["groups"] == parent["groups"]
                    and r["snapshot"] == check["snapshot"], "initial comparison")
            if early:
                previous = read(D/"z4transfer.json")
                require(check == field(previous["progress"], "TRANSFER"), "same dense transfer")
            continue
        ledger = rates.measure(StringIO(t["sources.tsv"]), [StringIO(t[k]) for k in rates.birth_files(t)],
                               StringIO(t["holes.tsv"]), .678, WIDTH,
                               parent["groups"]["all_rows"]["mass"]["gas"])
        require(ledger == r["rates"] and ledger["history"][-1]["a"] == float(end), "rates")
        black = table(t["holes.tsv"])
        seeded, = [v for v in black if float(v["seeded_step"]) > 0]
        require(float(seeded["a"]) == seed and r["seed"] == [float(seeded[k]) for k in "xyz"]
                and r["wind"] == table(t["winds.tsv"])[-1], "seed and wind")
        dm = r["groups"]["all_rows"]["mass"]
        gas_error = abs(fsum(dm[k] for k in ("gas", "stars", "bh"))
                        /parent["groups"]["all_rows"]["mass"]["gas"]-1)
        require(r["baryon_error"] == gas_error and r["passed"] == (
            gas_error < 1.e-9 and ledger["max_relative_baryon_error"] < 1.e-9 and
            r["retention"] >= .9 and r["host"]["count"]["bh"] == 1), "physical verdict")
        count = r["state"]["steps"]-(cases["prefix"]["state"]["steps"] if key == "resume" else 0)
        require(len(r["source_steps"]) == (count if eta else 0) and
                max(steps(t)) == r["state"]["steps"], "epoch coverage")
        if early:
            previous = read(D/(key+"-rejected.json"))["tables"]
            require(all(t[k].startswith(v) for k, v in previous.items() if k != "history.tsv"),
                    "first six source rows")
            births = [row for name in rates.birth_files(t) for row in table(t[name])]
            star_groups = [g for g in r["groups"]["groups"] if g["count"]["stars"]]
            require(len(births) == len(star_groups) == 1 and int(births[0]["step"]) == 9
                    and int(births[0]["parent"], 16) == 23997 and float(births[0]["mass"]) == .1
                    and star_groups[0]["leader_dark_row"] == 23631 and
                    star_groups[0]["count"] == dict(stars=1, dark=81, gas=41, bh=0)
                    and r["host"]["count"] == dict(stars=0, dark=228, gas=132, bh=1)
                    and r["retained"] == 202, "distinct dense groups")
            require(not r["activated"] and r["accreted"] == 0 and int(r["wind"]["events"]) == 0
                    and r["gas"]["above_threshold"] == 14, "dense endpoint")
    if not early:
        require(report["restart"] == continuity(cases, tables), "restart comparison")
        payload = report["restart_payload"]
        require(payload["native_rows"]["adaptive"] == payload["native_rows"]["resume"]
                and set(payload["differing_header_offsets"]) == {"576", "616"},
                "physical rows and header")
        for x, y in zip(*(table(tables[k]["sources.tsv"]) for k in ("adaptive", "resume")), strict=True):
            change = {f: [x[f], y[f]] for f in x if x[f] != y[f]}
            require(change == payload["differing_source_fields"][x["step"]] and
                    set(change) == {"cooled", "scaled_thermal"}, "energy differences")
    return report


def retry_controls(original):
    """Keep the original failed histories distinct from replacement measurements."""
    parent = read(D/"z4.json")
    transfer = read(D/"z4transfer.json")
    inputs = {"solver": original["solver"], "mpi.tar": MPI,
              "run.py": sha(HERE/"run.py"), "parent.py": sha(HERE/"parent.py"),
              "parent.bin": parent["parent"], "parent.json": sha(D/"z4.json"),
              "cosmic_groups.py": sha(SCRIPTS/"cosmic_groups.py")}
    text = receipt(transfer, "6e4f9ac00", "z4transfer", inputs,
                   ["timeout", "2700", "python3", "-B", "run.py", "z4transfer"], 8, "24Gi")
    check = field(text, "TRANSFER")
    require(check["gas"] == check["dark"] == COUNT and check["max_volume_error"] == 0,
            "first dense transfer")
    diag = read(D/"diag-test.json")
    name = "rejected_owner_keeps_the_collective_source_step_atomic"
    out = receipt(diag, "ecbe85e05", name, diag["inputs"],
                  ["./solver", "--exact", name, "--nocapture"], 1, "2Gi")
    require("source in cell 63" in out and "1 passed; 0 failed" in out, "owner diagnostic")
    prev = {}
    for key in ("z4shared", "z4adaptive", "z4refined", "trace"):
        stopped = read(D/(key+"-rejected.json"))
        detail = key == "trace"
        case = "z4shared" if detail else key
        rev = "ecbe85e0" if detail else "6e4f9ac0"
        require(stopped["case"] == case and not stopped["complete"] and
                stopped["name"] == "om26-c3h30"+rev+key+"-test.1" and
                stopped["receipt"][-2] == "status 1", "failed case")
        if detail:
            inputs = dict(inputs, solver="4e276e9d4e8d2ab5a3e7711d1bfb5b11c56cb43ed1df35e5000edfcde03f8989")
        require(inputs == stopped["inputs"] and all(v+"  "+k in stopped["receipt"]
                for k, v in inputs.items()), "failed inputs")
        ledger = summaries(stopped["tables"], parent)
        require(ledger == stopped["summary"] and ledger["last_a"] == .202
                and ledger["last_step"] == 6 and stopped["rejection"], "partial history")
        prev[key] = stopped["tables"]
        if detail:
            require(any("source in cell 23983: metal fraction -" in v for v in stopped["rejection"])
                    and all(v == prev[case][k] for k, v in prev[key].items() if k != "history.tsv"),
                    "diagnostic replay")
    controls = read(D/"rcontrols.json")
    cpus = dict(metals=1, clouds=2, exhaust=1, atomic=2, direct=3, hole=3, threaded=4,
                bad=4, thermal=1, g3=1)
    require(controls["runs"].keys() == cpus.keys() and controls["revision"].startswith("1c318433a"),
            "retry coverage")
    tests = set()
    for key, job in controls["runs"].items():
        name = job["args"][2]
        result = receipt(job, controls["revision"], key, job["inputs"],
                         ["./solver", "--exact", name, "--nocapture"], cpus[key], "2Gi")
        require(name in result and "1 passed; 0 failed" in result, "retry "+key)
        tests.add(name)
    require(len(tests) == 10, "duplicate control")
    return controls


if __name__ == "__main__":
    for directory in (E, D):
        campaign = verify(directory)
        print(directory.parent.name, {k: v.get("passed", True) for k, v in campaign["cases"].items()})
        if "restart" in campaign:
            print("restart", campaign["restart"]["checks"])
