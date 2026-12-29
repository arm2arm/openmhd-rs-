"""Audit the saved short-stage decisions and identify complete clock squares."""
import json
import sys

import short
import history as h
import decision
import response

require = h.require
HERE = h.HERE
TESTS = ["inventory", "vectors", "periodic", "membership", "power", "haloes", "missing"]
# Derived from the two SHA-256 authenticated endpoint catalogues using
# reference.rms(reference.vectors(state, "v")). These are normalization
# data in km/s. The native reduction always measures them from the files.
REFERENCE_RMS = {"eps005-s123": 525.4400300811283, "eps020-s123": 525.2929011242336}


def controls():
    folder = HERE/"response-controls"
    logs = json.loads((folder/"provenance.json").read_bytes())["runs"]
    sources = [HERE/"response.py", HERE/"test_response.py",
               HERE.parents[1]/"adaptive_comparison.py", HERE.parents[2]/"matched_box_metrics.py"]
    short.reference.controls(folder, logs, TESTS, "test_response.py", "Response", sources)


def verify():
    references = short.prerequisites()
    controls()
    early = short.inventory("early", h.CASES)
    late = short.inventory("late", h.CASES)
    report = json.loads((HERE/"short.json").read_bytes())
    require(report["manifests"] == {s: short.digest(HERE/s/"provenance.json")
                                    for s in ("controls", "early", "late")}
            and report["initial"] == h.LATE and report["binary"] == h.base.SOLVER
            and report["protocol"] == short.old.PROTOCOL and report["shared"] == short.SHARED
            and report["limits"] == decision.LIMITS, "changed sources or limits")
    require(report["early"] == {k: r["clock"] for k, r in early.items()}
            and report["momentum"] == {s: {k: r["momentum_error"] for k, r in rows.items()}
                                      for s, rows in (("early", early), ("late", late))}
            and report["endpoints"] == {k: r["files"]["particles-0001.csv"]
                                        for k, r in {**references, **late}.items()}, "short-stage inputs")
    for key in h.CASES:
        row = report["late"][key]
        clock = late[key]["clock"]
        require([row[k] for k in ("softening", "cap", "eta")] == list(h.CASES[key])
                and row["highest_bin"] == clock["highest_bin"]
                and row["pair_kicks"] == clock["total_pair_kicks"]
                and row["steps"] == clock["steps"] and row["mixed"] == clock["mixed_steps"]
                and row["relative_velocity_rms"] == row["velocity_rms"]/REFERENCE_RMS[row["reference"]]
                and row["position_rms_over_softening"] == row["position_rms"]/row["softening"],
                "late clock or softening "+key)
        for stage in (early, late):
            drift = stage[key]["momentum_error"]
            require(len(drift) == 2 and drift[0] == 0 and 0 <= drift[1] < 1e-10, "momentum "+key)
        for band, count in zip(row["bands"], response.adaptive.MODES):
            c, r = band["candidate_power"], band["reference_power"]
            measured = response.compare_power_statistics(count, c, r, band["cross_power"],
                                                          response.POISSON, response.POWER, response.LIMITS)
            require(band["signed"] == c/r-1 and all(band[k] == v for k, v in measured.items())
                    and band["passed"] is measured["passed"] and band["resolved"] is measured["resolved"],
                    "changed power band "+key)
    checks, release = decision.release(early, report["late"])
    require(checks == report["checks"] and release == report["released"], "wrong short verdict")
    return release


def admitted():
    release = verify()
    return tuple(tag for tag in h.EPS if release[tag])


def launch():
    tags = admitted()
    require(tags, "no released softening")
    jobs = json.loads((HERE/"launch.json").read_bytes())
    expected = {key for key in h.CASES if key.split("-")[0] in tags}
    require(jobs["admitted"] == list(tags) and set(jobs["runs"]) == expected
            and jobs["short_sha256"] == short.digest(HERE/"short.json")
            and jobs["response_controls_sha256"] == short.digest(HERE/"response-controls"/"provenance.json")
            and jobs["revision"] == short.reference.REVISION, "wrong release")
    previous = {s: json.loads((HERE/s/"provenance.json").read_bytes())["runs"]
                for s in ("early", "late")}
    for key, job in jobs["runs"].items():
        require(job["name"] == "om26-sah27f-"+key+".1"
                and all(job[s] == previous[s][key]["name"]
                        and job["image_sha256"] == previous[s][key]["image_sha256"] for s in previous)
                and job["inputs"] == {"solver": h.base.SOLVER, "initial.csv": h.base.SOURCE,
                                      **{p.name: short.digest(p) for p in short.SCRIPTS}}
                and job["args"] == ["python3", "-B", "history.py", "full", key]
                and job["threads"] == job["cpu"] == 8 and job["memory"] == "20Gi",
                "wrong full case "+key)
    return tags, jobs["runs"]


if __name__ == "__main__":
    try:
        if sys.argv[1:] == ["--launch"]:
            tags, runs = launch()
            print(json.dumps(dict(admitted=tags, workflows=sorted(r["name"] for r in runs.values()))))
        elif not sys.argv[1:]:
            print(json.dumps(verify(), sort_keys=True))
        else:
            sys.exit("usage: release.py [--launch]")
    except (OSError, ValueError, KeyError, TypeError, IndexError, ArithmeticError) as exc:
        sys.exit(f"invalid short evidence: {exc}")
