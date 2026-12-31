"""Audit REANA cases and replay their reduced physical records without MPI."""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tarfile


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(raw):
    return sha256(raw).hexdigest()


def emit(data):
    return (json.dumps(data, sort_keys=True, indent=2, allow_nan=False)+"\n").encode()


def configurations():
    for name in ("live", "shared", "dark", "hydro", "zero"):
        mode = {"shared": 0, "dark": 1}.get(name, 2)
        seed = {"hydro": None, "zero": 0.}.get(name, 1.e-12)
        for n in ((1, 2, 3) if name == "live" else (1, 3)):
            yield f"{name}-{n}", (n, "direct", seed, mode, 0)
    yield "resume-1-1", (1, "restart", 1.e-12, 2, 1)
    yield "resume-2-3", (3, "restart", 1.e-12, 2, 2)
    yield "resume-zero", (3, "restart", 0., 2, 2)
    for reason in ("seed", "clock", "history", "omit", "damage"):
        yield "reject-"+reason, (3, reason, 1.e-12, 2, 2)


def compare(x, y, hydro=False):
    a, b = x["hashes"], y["hashes"]
    keys = {"gas", "dark", "stars", "credits"}
    if not hydro and "field" in a:
        keys.update(("field", "comoving"))
    changed = [key for key in sorted(keys) if a[key] != b[key]]
    for key in ("births_sha256", "clock", "winds", "holes", "magnetic"):
        if hydro and key == "magnetic":
            continue
        if x.get(key) != y.get(key):
            changed.append(key)
    differences = {}
    for previous, current in zip(x["sources"], y["sources"], strict=True):
        require(previous.keys() == current.keys(), "source columns")
        for key, v in previous.items():
            w = current[key]
            if v != w:
                delta = abs(v-w)/max(abs(v), abs(w))
                differences[key] = max(differences.get(key, 0.), delta)
    box = set()
    for previous, current in zip(x["history"], y["history"], strict=True):
        if hydro:
            previous, current = previous[:12], current[:12]
        for j, (v, w) in enumerate(zip(previous, current, strict=True)):
            if v != w:
                box.add(j)
    return dict(changed=changed, source_differences=differences,
                max_relative_source=max(differences.values(), default=0.),
                box_differences=sorted(box), exact=not (changed or differences or box))


def reduce_cases(manifest, read):
    wanted = dict(configurations())
    require(wanted.keys() == manifest["cases"].keys(), "missing or extra case")
    states, guards, profiles = {}, {}, {}
    for name, cfg in wanted.items():
        evidence = manifest["cases"][name]
        job = evidence["workflow"]
        require(job["status"] == "finished", name+" status")
        raw = read(name+".json")
        require(digest(raw) == evidence["result"], name+" job result")
        record = json.loads(raw)
        plan = record["plan"]
        require(record["passed"] and digest(emit(plan)) == record["plan_sha256"] ==
                evidence["plan"] and plan["source"] == manifest["revision"] and
                plan["binary"]["raw"] == manifest["binary"] and plan["case"] == name,
                name+" input")
        require(tuple(plan[k] for k in ("ranks", "action", "seed", "mode", "first")) == cfg,
                name+" configuration")
        payload = read(name+".bin")
        require(digest(payload) == record["physical"], name+" physical record")
        state = json.loads(payload)
        n, action, seed, mode, first = cfg
        calls = record["calls"]
        expected = [first, n] if first else [n]
        require([int(c["command"][6]) for c in calls] == expected, name+" rank count")
        if action not in ("direct", "restart"):
            require(state["unchanged"] and state["rejected"] == action and
                    calls[-1]["exit"] != 0 and calls[0]["exit"] == 0, name+" refusal")
            guards[action] = calls[-1]["rejection"]
            continue
        require(all(c["exit"] == 0 and len(c["profiles"]) == ranks
                    for c, ranks in zip(calls, expected, strict=True)), name+" ranks")
        require(state["steps"] == 2 and state["stars"] > 0 and state["wind"][0] > 0 and
                state["holes"][-1]["heat"] > 0 and state["baryon_error"] <= 1.e-11 and
                state["metal_error"] <= 1.e-11, name+" physical controls")
        require(bool(state["clock"]) == (mode > 0), name+" clock")
        if seed is not None:
            require((state["field_energy"] > 0.) == (seed > 0.), name+" field")
        states[name] = state
        profiles[name] = [
            dict(rank=p["rank"], peak_bytes=p["peak_bytes"], layouts=p["layouts"],
                 phases={k: v for k, v in p["phases"].items()
                         if k in ("field fits", "field forces", "magnetic field",
                                  "orbit and gas", "source step", "all")})
            for p in calls[-1]["profiles"]]
    pairs = {}
    for prefix in ("live", "dark", "shared", "zero", "hydro"):
        for n in ((2, 3) if prefix == "live" else (3,)):
            pairs[f"{prefix}-1 vs {prefix}-{n}"] = compare(states[prefix+"-1"], states[f"{prefix}-{n}"])
    for direct, replay in (("live-1", "resume-1-1"), ("live-3", "resume-2-3"),
                           ("zero-3", "resume-zero")):
        pairs[direct+" vs "+replay] = compare(states[direct], states[replay])
    for n in (1, 3):
        pairs[f"hydro-{n} vs zero-{n}"] = compare(states[f"hydro-{n}"], states[f"zero-{n}"], True)
    main = states["live-1"]
    summary = {k: main[k] for k in ("clock", "steps", "stars", "wind", "hashes", "sfr_msun_yr",
                                   "field_energy", "peak_potential", "magnetic", "history", "holes")}
    summary["max_baryon_error"] = max(s["baryon_error"] for s in states.values())
    summary["max_metal_error"] = max(s["metal_error"] for s in states.values())
    summary["max_relative_source"] = max(p["max_relative_source"] for p in pairs.values())
    summary["exact"] = sum(p["exact"] for p in pairs.values())
    return dict(revision=manifest["revision"], binary=manifest["binary"], summary=summary,
                pairs=pairs, guards=guards, profiles=profiles)


def replay(manifest, bundle):
    expected = {name+suffix for name in manifest["cases"] for suffix in (".json", ".bin")}
    with tarfile.open(bundle, "r:xz") as archive:
        members = archive.getmembers()
        require(len(members) == len(expected) and {m.name for m in members} == expected
                and all(m.isfile() and m.size <= 2**20 for m in members), "archive entries")
        return reduce_cases(manifest, lambda name: archive.extractfile(name).read())


if __name__ == "__main__":
    if len(sys.argv) == 1:
        root = Path(__file__).resolve().parent
        receipt = json.loads((root/"receipts.json").read_bytes())
        raw = (root/"cases.json").read_bytes()
        require(receipt["cases"] == digest(raw), "case manifest")
        require(receipt["control_receipts"] == digest((root/"controls.json").read_bytes()), "tests")
        for name, sha in receipt["reductions"][0]["outputs"].items():
            require(digest((root/name).read_bytes()) == sha, name)
        report = emit(replay(json.loads(raw), root/"records.tar.xz"))
        require((root/"comparison.json").read_bytes() == report, "replay")
        print("Verified", digest(report))
    else:
        raw = Path("cases.json").read_bytes()
        require(digest(raw) == sys.argv[1] and digest(Path(__file__).read_bytes()) == sys.argv[2],
                "input identity")
        manifest = json.loads(raw)
        result = emit(reduce_cases(manifest, lambda n: Path(n).read_bytes()))
        bundle = Path("records.tar.xz")
        with tarfile.open(bundle, "w:xz", preset=4) as archive:
            for name in sorted(manifest["cases"]):
                for suffix in (".json", ".bin"):
                    buf = Path(name+suffix).read_bytes()
                    item = tarfile.TarInfo(name+suffix)
                    item.size = len(buf)
                    archive.addfile(item, io.BytesIO(buf))
        require(emit(replay(manifest, bundle)) == result, "archive replay")
        Path("comparison.json").write_bytes(result)
        print("BUNDLE", digest(bundle.read_bytes()))
        print("RESULT", digest(result))
