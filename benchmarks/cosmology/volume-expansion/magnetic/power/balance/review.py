"""Verify input and output digests and repeat the archived balance arithmetic."""

from hashlib import sha256
import json
from math import fsum
from pathlib import Path

from balance import reduce_case, require
from power import history, parse
from verify import IMAGE, replay, source, verified_file


HERE = Path(__file__).resolve().parent
PARENT = HERE.parent
RUST = "98340d096b818d2c06995f91af3d33407fcf3a83"
PYTHON = "5d64ac4f1627732107b4cae0a9bedcef5b522a34"
SRC = "8f7f801e3c0036d6e06f4d0e1eebf9da8c66452c7b7061fd8c871a690f3cde6d"
RELEASE = "aad06cb4ffd2a972cc38ed1594e176d31f8a9f5cda934240024d694af417a388"
TESTS = "561a2751d9791e75d7da37bda01e2683af30fba358560dd840978eb2342bfdfb"
SCRIPTS = [HERE/"balance.py", HERE/"layers.py", PARENT/"power.py",
           PARENT/"short/probe.py", PARENT/"short/slab.py", PARENT/"long/planar.py",
           PARENT/"long/centroids.py", PARENT/"long/long_work.py"]
CASES = {f"guide-{n}-{t}" for n in (3,6) for t in (2,4)} | {"zero-3-4"}


def verify(folder, names, count):
    root = HERE/folder
    meta = json.loads((root/"provenance.json").read_bytes())
    rust = folder in ("tests","rows","unlogged")
    records = meta["runs"]
    require(meta["revision"] == (RUST if rust else PYTHON) and len(records) == count, folder)
    if folder in ("rows","analysis","unlogged"):
        require(records.keys() == CASES, "five comparisons")
    outputs = {}
    for key,r in records.items():
        name = r["name"]
        require(name not in names and r["image_sha256"] == IMAGE, name)
        names.add(name)
        require(r["cpu"] == r["threads"] == 1 and r["memory"] == ("2Gi" if rust else "1Gi"),
                name)
        raw = verified_file(root,key,r)
        args = r["args"]
        if rust:
            binary = "volume-expansion" + ("-tests" if folder == "tests" else "")
            expected = TESTS if folder == "tests" else RELEASE
            require(meta["source_tgz_sha256"] == SRC and meta["binaries"][binary] == expected and
                    r["inputs"] == {"solver":meta["binaries"][binary]}, name)
            if folder == "tests":
                require(args[1].split("::")[-1] == key and "--exact" in args
                        and b"1 passed; 0 failed; 0 ignored;" in raw, name)
            else:
                command = "power" if folder == "unlogged" else "balance"
                require(args == ["timeout","900","./solver",command,"tree",*key.split("-")],
                        name)
                outputs[key] = raw.decode()
        else:
            files = {f.name:f.read_bytes() for f in SCRIPTS}
            if folder == "controls":
                files["test_balance.py"] = (HERE/"test_balance.py").read_bytes()
                require(args == ["python3","-B","test_balance.py","Balance.test_"+key,"-v"]
                        and b"Ran 1 test" in raw and raw.rstrip().endswith(b"OK"), name)
            else:
                files["trace.txt"] = source(HERE/"rows",key)
                files["original.txt"] = source(HERE/"unlogged",key)
                require(args == ["timeout","300","python3","-B","balance.py",*key.split("-")],
                        name)
                outputs[key] = json.loads(raw)
            require({k:sha256(v).hexdigest() for k,v in files.items()} == r["inputs"], name)
    return outputs


def physical_lines(text):
    return [x for x in text.splitlines(keepends=True)
            if x.split()[0] in ("CASE","PART","STATE","STEP","CELL")]


def ids(text):
    values = {k:x for k,x in parse(text) if k in ("RESTART","END")}
    checkpoints = {"final":values["END"]["final"]}
    if "RESTART" in values:
        require(values["RESTART"]["final"] == checkpoints["final"], "resume identity")
        checkpoints["middle"] = values["RESTART"]["middle"]
    return checkpoints


def compare_modes(histories, unlogged):
    results = {}
    for tag,raw in histories.items():
        old = source(PARENT/"rows","tree-"+tag).decode()
        lines = physical_lines(old)
        require(physical_lines(raw) == lines == physical_lines(unlogged[tag]), "physical records")
        require(ids(raw) == ids(unlogged[tag]), "same-build checkpoint IDs")
        results[tag] = dict(original=ids(old), logged=ids(raw), unlogged=ids(unlogged[tag]),
                            physical_rows=len(lines), cross_build=ids(old)==ids(raw))
    return results


def failed_comparisons(names, pairs):
    meta = json.loads((HERE/"attempt.json").read_bytes())
    require(meta["revision"] == PYTHON and meta["runs"].keys() == CASES, "old checks")
    for tag,r in meta["runs"].items():
        require(r["name"] not in names and r["return_code"] == 1, tag)
        names.add(r["name"])
        require(r["image_sha256"] == IMAGE and r["memory"] == "1Gi" and
                r["cpu"] == r["threads"] == 1, tag)
        require(r["reason"] == "ValueError: archived physical rows"
                and not pairs[tag]["cross_build"], tag)
        require(r["args"] == ["timeout","300","python3","-B","balance.py",*tag.split("-")],
                tag)
        inputs = {f.name:f.read_bytes() for f in SCRIPTS}
        inputs["trace.txt"] = source(HERE/"rows",tag)
        inputs["original.txt"] = source(PARENT/"rows","tree-"+tag)
        require({k:sha256(v).hexdigest() for k,v in inputs.items()} == r["inputs"], tag)


def review():
    names = set()
    verify("tests",names,20)
    verify("controls",names,6)
    histories = verify("rows",names,5)
    unlogged = verify("unlogged",names,5)
    pairs = compare_modes(histories,unlogged)
    failed_comparisons(names,pairs)
    summaries = verify("analysis",names,5)
    table = {}
    for tag,raw in histories.items():
        seed,n,count = tag.split("-")
        original = unlogged[tag]
        result = summaries[tag]
        replay(result, reduce_case(raw,original,seed,int(n),int(count)))
        native,_ = history(original,"tree",seed,int(n),int(count))
        intervals = result["intervals"]
        totals = result["total"]
        peak = {k:max(abs(x[k]) for x in intervals)
                for k in ("geometry_error","charge","long_calls","short_nodes","spread")}
        for k in ("volume_minus_face","refinement"):
            peak[k] = max(abs(c[k]) for x in intervals for c in x["components"].values())
        peak["full_residual"] = max(abs(x["residual"]["full"]) for x in intervals)
        table[tag] = dict(totals, pair=pairs[tag], interval_maxima=peak,
                          native={k:native[k] for k in ("peaks","gcl","incidence","source")},
                          faces=sum(line.startswith("FACE ") for line in raw.splitlines()),
                          transport=fsum(x["transported"] for x in intervals),
                          improved_steps={k:sum(i[k] for i in intervals)
                                          for k in ("mass_improves","width_improves")},
                          reconstruction_ok=result["reconstruction_ok"],
                          peak_native_error=result["peak_native_error"],
                          passing_steps={k:sum(i["passes"][k] for i in intervals)
                                         for k in totals["passes"]},
                          resource=next(x for label,x in parse(raw) if label=="END"))
    return table


if __name__ == "__main__":
    print(json.dumps(review(), sort_keys=True, indent=2, allow_nan=False))
