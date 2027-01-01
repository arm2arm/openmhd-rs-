"""Replay the source compatibility check from complete REANA receipts."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
COUNTS = dict(tests=8, carbon=17, uv=5, cooling=6, blocks=6, magnetic=5,
              divided=8, system=3, faces=3)
GROUPS = ("seed", "zero")
GUARDS = ("damage", "different", "duplicate", "input", "legacy", "mesh",
          "source", "stale", "strong")


def need(ok, what):
    if not ok:
        raise ValueError(what)


def digest(raw):
    return sha256(raw).hexdigest()


def encode(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()


def read_archive(path):
    files = {}
    with tarfile.open(path, "r:xz") as bundle:
        for entry in bundle:
            need(entry.isfile() and entry.name not in files and entry.size <= 1_000_000,
                 "unexpected member")
            files[entry.name] = bundle.extractfile(entry).read()
    return files


def verify(files):
    consumed = set()

    def get(name, expected=None):
        data = files[name]
        if expected is not None:
            need(digest(data) == expected, "digest "+name)
        consumed.add(name)
        return data

    def load(name, expected=None):
        return json.loads(get(name, expected))

    manifest = load("manifest.json")
    source = manifest["source"]
    runs = manifest["jobs"]
    need(len(runs) == 84 and len({(v["name"], v["run_number"]) for v in runs.values()}) == len(runs)
         and all(v["status"] == "finished" for v in runs.values()), "workflow identities")
    builds = {}
    for kind in ("root", "mpi"):
        build = load(kind+".json", manifest["builds"][kind])
        need(build["revision"] == source and build["status"] == "finished"
             and build["mpi"] == (kind == "mpi"), kind+" revision")
        names = {cmd["name"] for cmd in build["commands"]}
        stages = {"fmt", "clippy", "workspace", "solver"}
        stages |= ({"linked", "cosmic-box-mpi", "cosmic-carbon-mpi", "link-cosmic-box-mpi",
                    "link-cosmic-carbon-mpi"} if kind == "mpi" else {"compile"})
        need(names == stages and all(c["status"] == c["warnings"] == 0
                                     for c in build["commands"]), kind+" build")
        need(build["test_programs"] > 0 and build["format_diff"] == digest(b""), kind+" format")
        builds[kind] = build

    def result(key, build, label):
        receipt = load(key+".json", manifest["cases"][key])
        plan = receipt["plan"]
        need(receipt["passed"] and receipt["plan_sha256"] == digest(encode(plan)), key+" plan")
        need(plan["binary"] == build[label] and plan["source"] == source and
             plan["build"] == build["plan"] and plan["case"] == key, key+" source")
        need(runs[key]["name"] == "om26-m561-"+receipt["plan_sha256"][:10]+"-"+key,
             key+" receipt")
        return receipt, get(key+".log", receipt["log"]).decode()

    root = builds["root"]
    methods = root["methods"]
    need({k:len(v) for k,v in methods.items()} == COUNTS, "test groups")
    names = set()
    for group, tests in methods.items():
        for i, method in enumerate(tests):
            key = group+"-"+str(i)
            record, log = result(key, root, group)
            names.add(key)
            need(record["plan"]["method"] == method and record["returncode"] == 0 and
                 "running 1 test" in log and "test "+method+" ... " in log and
                 "1 passed; 0 failed" in log, key+" test")
    need(len(names) == 61, "test coverage")
    galaxy = load("cases.json", manifest["reductions"]["cases.json"])
    reference = load("earlier.json", manifest["earlier"])
    comparison = load("comparison.json", manifest["reductions"]["comparison.json"])
    profiles = load("profiles.json", manifest["reductions"]["profiles.json"])
    need(galaxy["revision"] == profiles["source"] == comparison["source"] == source,
         "MPI revision")
    need(galaxy["binary"] == comparison["binary"] == builds["mpi"]["solver"]["raw"],
         "MPI executable")
    need(comparison["manifest"] == digest(files["cases.json"])
         and profiles["comparison"] == digest(files["comparison.json"]), "MPI receipts")

    accepted = {g+"-"+s for g in GROUPS for s in ("reference", "1", "2", "3")}
    accepted.update(("from-2-to-3", "from-3-to-2"))
    guards = {"invalid-"+s for s in GUARDS}
    mpi = accepted | guards
    need(set(galaxy["cases"]) == set(reference["cases"]) == mpi and
         names | mpi == set(manifest["cases"]), "all case names")
    need(set(runs) == names | mpi | {"root", "mpi", "mpi-compare", "audit"}, "run coverage")
    need(set(comparison["guards"]) == set(GUARDS) and comparison["passed"], "guard inventory")
    comparable = accepted - {"seed-reference", "zero-reference"}
    need(set(comparison["comparisons"]) == comparable, "MPI comparisons")
    physical = {}
    for key in sorted(mpi):
        record, log = result(key, builds["mpi"], "solver")
        case = galaxy["cases"][key]
        need(case["result"] == digest(files[key+".json"]) and case["workflow"] == runs[key],
             key+" comparison receipt")
        if key in guards:
            action = key.removeprefix("invalid-")
            need(record["rejected"] == action and all("REJECT "+str(rank)+" "+action in log.splitlines()
                 for rank in range(3)), key+" collective rejection")
            continue
        if key in comparable:
            pair = comparison["comparisons"][key]
            need(pair["bits"] and pair["maximum"] == 0 and pair["passed"], key+" parity")
            if key.startswith("from-"):
                need(pair["continuation_bits"] and pair["continuation_error"] == 0,
                     key+" restart")
        old = load("earlier-"+key+".json", reference["cases"][key]["result"])
        need(old["physical"] == record["physical"] and old["rows"] == record["rows"],
             key+" earlier build")
        physical[key] = record["physical"]
        states = profiles["states"][key]
        need([s["step"] for s in states] == [1,2] and all(s["independent_error"] <= 1e-11
             and min(s["min_volume"],s["min_mass"],s["min_internal"]) > 0 for s in states),
             key+" independent accounting")
    need(set(files) == consumed, "unexpected file")
    return dict(integration=manifest["integration"], source=source, source_trees=manifest["trees"],
                programs={k:b["test_programs"] for k,b in builds.items()},
                build_receipts=manifest["builds"], tests=COUNTS, rust_passed=len(names),
                mpi_comparisons=len(comparable), rejections=len(guards), identical_physical=physical,
                comparison=manifest["reductions"], workflows=runs)


if __name__ == "__main__":
    path = HERE/"checks.tar.xz"
    raw = encode(verify(read_archive(path)))
    report = HERE/"summary.json"
    if sys.argv[1:] == ["--record"]:
        report.write_bytes(raw)
    need(report.read_bytes() == raw, "summary changed")
    print("VERIFIED", digest(raw), digest(path.read_bytes()))
