"""Replay the source and radiation reductions and check particle schedules against source histories."""
import io
import json
from pathlib import Path
import re
import sys
import tarfile

import compare
import radiation
import resolution
from radiation import emit, require, sha


ROOT = Path(__file__).resolve().parent
CLOCK = re.compile(
    r"^particle-blocks step=(\d+) a=(\S+) dark=(\[.*?\]) stars=(\[.*?\]) "
    r"hole=(None|Some\(\d+\)) kicks=(\[.*?\]) drifts=(\d+)$", re.M)
EVOLVED = ("zero", "direct", "gridfine")
NAMES = (*EVOLVED, *("low-"+name for name in (*EVOLVED, "prefix", "resume")),
         *("eight-"+name for name in EVOLVED))


def checked(name, digest):
    raw = (ROOT/name).read_bytes()
    require(sha(raw) == digest, name)
    return json.loads(raw)


def reductions():
    receipt = json.loads((ROOT/"receipts.json").read_bytes())
    controls = checked("controls.json", receipt["control_receipts"])
    tests = controls["checks"] + controls["thermal"]
    require(len(controls["checks"]) == 47 and len(controls["thermal"]) == 11 and
            len({t["name"] for t in tests}) == len(tests), "test inventory")
    for test in tests:
        log = test["transcript"]
        require(test["workflow"]["status"] == "finished" and sha(log.encode()) == test["log"]
                and "test "+test["name"]+" ... " in log and "1 passed; 0 failed" in log,
                test["name"])
    jobs = receipt["reductions"]
    artifacts = (("records.tar.xz", "comparison.json"), ("radiation.tar.xz", "radiation.json"),
                 ("resolution.tar.xz", "resolution.json"),
                 ("eight/resolution.tar.xz", "eight/resolution.json"))
    for job, pair in zip(jobs, artifacts, strict=True):
        require(job["workflow"]["status"] == "finished" and set(job["outputs"]) == set(pair),
                "reduction workflow")
        for name, digest in job["outputs"].items():
            require(sha((ROOT/name).read_bytes()) == digest, name)
    dense = checked("cases.json", receipt["cases"])
    staged = json.loads((ROOT/"staging.json").read_bytes())
    require(staged["workflow"]["status"] == "finished" and
            staged["plans"] == {k: v["plan"] for k, v in dense["cases"].items()} and
            staged["drivers"] == {f: sha((ROOT/f).read_bytes()) for f in ("stage.py", "execute.py")},
            "reconstructed dense plans")
    low = checked("radiation-cases.json", receipt["radiation_cases"])
    high = checked("resolution-cases.json", receipt["resolution_cases"])
    eight = checked("eight/resolution-cases.json", receipt["eight_cases"])
    first = compare.replay(dense, ROOT/"records.tar.xz")
    second = radiation.replay(low, ROOT/"radiation.tar.xz")
    third = resolution.replay(high, ROOT/"resolution.tar.xz", json.loads(second))
    fourth = resolution.replay(eight, ROOT/"eight/resolution.tar.xz", json.loads(second), 8)
    for raw, (_, name) in zip((compare.emit(first), second, third, fourth), artifacts, strict=True):
        require(raw == (ROOT/name).read_bytes(), "changed "+name)
        report = json.loads(raw)
        require(report["revision"] == dense["revision"] and report["binary"] == dense["binary"],
                "common executable")
    for build in controls["builds"]:
        require(build["source"] == dense["revision"] and build["workflow"]["status"] == "finished"
                and all(c["status"] == c["warnings"] == 0 for c in build["commands"]), "build")
    require(first["summary"]["exact"] == len(first["pairs"]) == 11 and
            len(first["guards"]) == 5, "small MPI controls")
    return dense["revision"]


def schedule(name, record, progress):
    require(sha(progress) == record["progress"], name+" raw progress")
    text = progress.decode()
    v = record["volume"]
    history = v["history"]
    start = v["steps"]-v["adaptive_updates"]
    require(len(history) == v["steps"] and (start > 0) == (name == "low-resume"), name+" interval")
    rows = []
    for i, captured in enumerate(CLOCK.findall(text), start):
        step, a, dm, live, hole, kicks, drifts = captured
        dark, stars, pairs = map(json.loads, (dm, live, kicks))
        level = None if hole == "None" else int(hole[5:-1])
        require(int(step) == history[i]["step"] == i+1 and float(a) == history[i]["a"],
                name+" endpoint")
        require(0 < len(dark) == len(stars) == len(pairs) <= 9 and
                all(type(x) is int and x >= 0 for x in dark+stars+pairs) and
                int(drifts) == 1 << (len(dark)-1), name+" dyadic levels")
        require(sum(dark) == v["dark_particles"] and sum(stars) == (history[i-1]["stars"] if i else 0),
                name+" opening particle inventory")
        require((level is None) == (float(a) <= .202) and
                (level is None or level < len(dark)), name+" opening sink")
        rows.append(dict(step=i+1, a=float(a), dark=dark, stars=stars, hole=level, kicks=pairs,
                         drifts=int(drifts)))
    require(len(rows) == v["adaptive_updates"] > 0, name+" steps")
    segments = record.get("segments", [])
    parts = []
    pos = 0
    if segments:
        # The direct continuation was already active when the grid launcher lost
        # its buffered output. Keep its exact driver at revision 5899a56f5.
        timed_driver = "4b8a1cad2c728daef80a8d2136ba78edb0d0ba2f4aa25c0692109abb42d4e9db"
        current = sha((ROOT/"continue_box.py").read_bytes())
        allowed = {current} if any("replay" in s for s in segments) else {current, timed_driver}
        require(record["continuation"] in allowed, name+" continuation driver")
    for entry in segments:
        end = pos+entry["bytes"]
        raw = progress[pos:end]
        require(entry["digest"] == sha(raw) and progress[:end].count(b"particle-blocks step=")
                == entry["steps"] and history[entry["steps"]-1]["a"] == entry["a"]
                and raw.count(b"STOPPED" if "replay" not in entry else b"COMPLETE") == v["ranks"],
                name+" timed prefix")
        if "replay" in entry:
            require(entry["replay"]["checkpoint"] == entry["checkpoint"]
                    and entry["reason"] == "launcher timeout before progress write"
                    and "prefix-check" in entry["replay"]["args"], name+" diagnostic replay")
        parts.append(profile(name, v, raw.decode()))
        pos = end
    require(progress[pos:].count(b"COMPLETE") == v["ranks"], name+" completion")
    parts.append(profile(name, v, progress[pos:].decode()))
    return dict(progress=sha(progress), rows=rows, ranks=v["ranks"], max_drifts=max(r["drifts"] for r in rows),
                profiles=parts, timed_prefixes=segments, endpoint_density_kg_m3=v["density_kg_m3"],
                endpoint_specific_thermal_j_kg=v["specific_thermal_j_kg"],
                eligible_cells=v["dense_cells"], stellar_mass_msun=v["stellar"]*1.e10/.678,
                gas_metals_msun=v["gas_metals"]*1.e10/.678,
                max_dark_off_outer=max(sum(r["dark"][1:]) for r in rows),
                sink_bins=sorted({r["hole"] for r in rows if r["hole"] is not None}))


def profile(name, v, text):
    ranks = set(range(v["ranks"]))
    teams = re.findall(r"^MPI_TEAM (\d+) (\d+)$", text, re.M)
    require(sorted((int(r), int(n)) for r, n in teams) == [(r, 1) for r in sorted(ranks)], name+" teams")
    rss = {int(r): int(n) for r, n in re.findall(r"^MPI_PEAK (\d+) (\d+)$", text, re.M)}
    layouts = {}
    for fields in re.findall(r"^MPI_FIELD (\d+ \d+ \d+ \d+ \d+)$", text, re.M):
        rank, total, own, gas, outer = map(int, fields.split())
        require(total == v["gas_cells"] and 0 < own <= gas <= total and own <= outer <= total,
                name+" field layout")
        peak = layouts.setdefault(rank, [0, 0, 0])
        layouts[rank] = [max(new, old) for new, old in zip((own, gas, outer), peak, strict=True)]
    require(rss.keys() == layouts.keys() == ranks, name+" ranks")
    phases = {}
    for key in ("all", "field fits", "field forces", "magnetic field", "particle blocks"):
        matches = re.findall(r"^MPI_PHASE (\d+) ((?:\d+ ){7})"+key+r"$", text, re.M)
        values = {int(r): list(map(int, row.split())) for r, row in matches}
        require(len(matches) == len(ranks) and values.keys() == ranks, name+" "+key)
        phases[key] = dict(max_elapsed_ns=max(p[1] for p in values.values()),
                           max_peer_ns=max(p[3] for p in values.values()),
                           sent_bytes=8*sum(p[4] for p in values.values()),
                           received_bytes=8*sum(p[5] for p in values.values()),
                           reduction_input_bytes=8*sum(p[6] for p in values.values()))
    return dict(phases=phases, peak_rss_bytes=[rss[r] for r in sorted(ranks)],
                peak_owned_gas_outer=[layouts[r] for r in sorted(ranks)])


def temperatures(records):
    evidence = json.loads((ROOT/"temperature/cases.json").read_bytes())
    require(set(evidence) == {prefix+name for prefix in ("low-", "", "eight-") for name in EVOLVED},
            "temperature controls")
    source = sha((ROOT/"temperature/diagnose.py").read_bytes())
    for name, entry in evidence.items():
        data = entry["measurement"]
        report = records[name]
        v = report["volume"]
        require(entry["workflow"]["status"] == "finished" and sha(emit(data)) == entry["output"]
                and data["source"] == source and data["receipt"] == sha(emit(report)), name+" binding")
        require(data["case"] == report["plan"]["case"] and data["solver"] == report["plan"]["binary"]["raw"]
                and data["ranks"] == v["ranks"] and data["checkpoint"] == v["checkpoint"]
                and data["cells"] == v["gas_cells"] and data["density_kg_m3"] == v["density_kg_m3"]
                and data["cloud_cells"] + data["cloud_free"]["cells"] == v["gas_cells"], name+" state")
    return {case: evidence[case]["measurement"]["temperature_digest"] ==
            evidence["eight-"+case]["measurement"]["temperature_digest"] for case in EVOLVED}


def layouts(cases, records):
    result = {}
    for case in EVOLVED:
        left, right = (records[key+case]["volume"] for key in ("eight-", ""))
        clocks_equal = cases["eight-"+case]["rows"] == cases[case]["rows"]
        changed = [key for key in ("rows", "history", "source_table_sha256", "magnetic", "sources",
                                   "baryon_error", "bh", "stars", "gas_metals", "thermal", "rates")
                   if left[key] != right[key]]
        if not clocks_equal:
            changed.append("clocks")
        result[case] = dict(changed=changed, exact=not changed,
                            changed_rows=sorted(k for k in left["rows"] if left["rows"][k] != right["rows"][k]),
                            thermal_difference=right["thermal"]-left["thermal"],
                            mass_difference=right["stellar"]-left["stellar"],
                            max_budget_error=max(v["rates"]["max_relative_baryon_error"] for v in (left, right)))
    return result


def clocks(revision, bundle):
    report, records = {}, {}
    with tarfile.open(bundle, "r:xz") as logs:
        members = logs.getmembers()
        require(len(members) == len(NAMES) and {m.name for m in members} == set(NAMES) and
                all(m.isfile() and m.size <= 2**22 for m in members), "progress files")
        for prefix, filename in (("low-", "radiation.tar.xz"), ("", "resolution.tar.xz"),
                                 ("eight-", "eight/resolution.tar.xz")):
            with tarfile.open(ROOT/filename, "r:xz") as archive:
                for case in (*EVOLVED, "prefix", "resume") if prefix == "low-" else EVOLVED:
                    name = prefix+case
                    record = json.loads(archive.extractfile(case+".json").read())
                    records[name] = record
                    report[name] = schedule(name, record, logs.extractfile(name).read())
    combined = report["low-prefix"]["rows"] + report["low-resume"]["rows"]
    return emit(dict(revision=revision, cases=report, eight_vs_sixteen=layouts(report, records),
                     temperatures_exact=temperatures(records),
                     restart_clocks_exact=combined == report["low-direct"]["rows"]))


def main():
    revision = reductions()
    bundle = ROOT/"progress.tar.xz"
    output = ROOT/"clocks.json"
    if sys.argv[1:] == ["--collect"]:
        with tarfile.open(bundle, "w:xz", preset=4) as archive:
            for name in sorted(NAMES):
                raw = (ROOT/"progress"/name).read_bytes()
                item = tarfile.TarInfo(name)
                item.size = len(raw)
                archive.addfile(item, io.BytesIO(raw))
        output.write_bytes(clocks(revision, bundle))
    else:
        require(len(sys.argv) == 1, "usage: verify.py [--collect]")
        proof = json.loads((ROOT/"verification.json").read_bytes())
        expected = {"verify.py", "compare.py", "resolution.py", "radiation.py", "receipts.json",
                    "clocks.json", "progress.tar.xz", "staging.json", "continue_box.py",
                    "temperature/cases.json", "temperature/diagnose.py"}
        require(set(proof["files"]) == expected and proof["workflow"]["status"] == "finished",
                "verification receipt")
        for name, digest in proof["files"].items():
            require(sha((ROOT/name).read_bytes()) == digest, name)
    require(clocks(revision, bundle) == output.read_bytes(), "schedule replay")
    print("BUNDLE", sha(bundle.read_bytes()))
    print("RESULT", sha(output.read_bytes()))


if __name__ == "__main__":
    main()
