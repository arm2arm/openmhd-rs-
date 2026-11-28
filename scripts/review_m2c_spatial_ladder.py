"""Compare three spatial resolutions and their paired, half-timestep solutions."""
import argparse
import gzip
import hashlib
import json
import math
import tarfile
import tempfile
from pathlib import Path


def need(ok, message):
    if not ok:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    with path.open("rb") as stream:
        h = hashlib.sha256()
        for block in iter(lambda: stream.read(1024*1024), b""):
            h.update(block)
        return h.hexdigest()


def final_cells(path):
    with gzip.open(path,"rb") as stream:
        for line in stream:
            if line.startswith(b"FINAL "):
                words = line.split()
                yield int(float(words[1])), [float(v) for v in words[2:6]], [float(v) for v in words[15:18]]


def measure(path):
    plan = read(path/"ladder.json")
    field = plan.get("field", "advection")
    need(field in ("advection", "stationary"), "registered physical field")
    need(set(plan["cases"])=={f"n{n}-s{s}" for n in (8,16,32) for s in (2*n,4*n)},
         "three registered resolutions and both step counts")
    seen = set()
    levels = []
    for n in (8,16,32):
        runs = []
        for steps in (2*n,4*n):
            key = f"n{n}-s{steps}"
            folder = path/key
            files = plan["cases"][key]
            for name in ("metrics.json","native.json","stdout.gz"):
                need(digest(folder/name)==files[name], key+" artifact "+name)
            m, native = read(folder/"metrics.json"), read(folder/"native.json")
            case = native["case"]
            need(case==m["input"]["case"] and case["source"]==plan["source"] and case["build"]==plan["build"]
                 and case["args"]==[field,"deforming",str(steps),"0",str(n),"2"]
                 and m["input"]["native_sha256"]==files["native.json"] and m["checks_pass"]
                 and native["returncode"]==0 and not native["timed_out"], "solved and verified "+key)
            uid = m["input"]["uuid"]
            need(uid not in seen, "duplicate original workflow")
            seen.add(uid)
            metrics=m["metrics"]
            runs.append(dict(steps=steps, uuid=uid, elapsed_seconds=native["seconds"], peak_rss_kib=native["peak_rss_kib"],
                             relative_l1=metrics["relative_l1"], relative_rms=metrics["analytic_agreement"]["final"]["relative_rms"],
                             alignment=metrics["analytic_agreement"]["final"]["alignment_cosine"]))
        from itertools import zip_longest
        pair=[final_cells(path/f"n{n}-s{s}"/"stdout.gz") for s in (2*n,4*n)]
        errors=[]; volumes=[]
        for i,(a,b) in enumerate(zip_longest(*pair)):
            need(a is not None and b is not None and a[0]==i==b[0], "paired persistent owner")
            va, vb = a[1], b[1]
            need(va[0]>0 and abs(va[0]/vb[0]-1)<=1e-12 and
                 all(abs(x-y)<=2e-13 for x,y in zip(va[1:],vb[1:])), "paired final chart and volume")
            errors.append(va[0]*sum((x-y)**2 for x,y in zip(a[2],b[2])))
            volumes.append(va[0])
        need(len(errors)==n**3 and abs(math.fsum(volumes)-1.)<=1e-12, "paired volume closure")
        levels.append(dict(planes=n, cells=n**3, runs=runs, timestep_field_rms=math.sqrt(math.fsum(errors))))
    def ladder(column):
        errors = [level["runs"][0]["relative_l1"][column] for level in levels]
        need(all(math.isfinite(x) and x>0 for x in errors), "spatial field errors")
        adjacent = [math.log2(a/b) for a,b in zip(errors,errors[1:])]
        # Three equally spaced log resolutions. Their least-squares log-log
        # slope is the mean of the two measured adjacent slopes.
        return dict(errors=errors, adjacent_orders=adjacent, order=math.fsum(adjacent)/2)
    initial, final = ladder("initial"), ladder("final")
    summary = dict(source=plan["source"], build=plan["build"], levels=levels, initial=initial, final=final,
                   final_field_spatial_gate_pass=final["order"]>=1.8 and final["errors"][-1]<=0.1)
    if "field" in plan:
        summary["field"] = field
    return summary


def measure_published(directory):
    """Reassemble the six original solver and reduction inputs from their released archives."""
    index = read(directory/"results.json")
    plan = read(directory/"ladder.json")
    provenance = read(directory/"reduction.json")
    need(index["scientific_source"] == plan["source"] == provenance["source"]
         and index["parent"]["id"] == plan["build"], "published source and parent")
    with tempfile.TemporaryDirectory() as temp:
        root = Path(temp)
        (root/"ladder.json").write_bytes((directory/"ladder.json").read_bytes())
        for n in (8, 16, 32):
            level = f"level-{n}"
            archive = directory/(level+".tar.gz")
            pin = index["packets"][level]
            need(archive.stat().st_size == pin["bytes"] and digest(archive) == pin["sha256"], level)
            with tarfile.open(archive, "r:gz") as reader:
                members = reader.getmembers()
                need(len(members) == len(set(reader.getnames())) == pin["files"] and
                     all(member.isfile() for member in members), level+" members")
                selection = json.load(reader.extractfile("selection.json"))
                need(not selection["errors"] and len(selection["results"]) == 2, level+" selections")
                for row in selection["results"]:
                    prefix = row["key"]+"/"
                    case = json.load(reader.extractfile(prefix+"case.json"))
                    tag = f"n{n}-s{int(case['args'][2])}"
                    need(case["args"][4] == str(n) and
                         provenance["solver_and_per_case_reduction"][tag] ==
                         {"solver": row["solver"], "review": row["review"]}, tag+" workflow identity")
                    for folder, role, remote_name, local_name in [
                        ("", "solver", "result.json", "native.json"),
                        ("review/", "review", "metrics.json", "metrics.json"),
                    ]:
                        service = json.load(reader.extractfile(prefix+folder+"service.json"))
                        terminal = json.load(reader.extractfile(prefix+folder+"terminal.json"))
                        need(service["uuid"] == terminal["id"] == row[role] and
                             terminal["status"] == "finished" and
                             service["outputs"][remote_name]["sha256"] == plan["cases"][tag][local_name],
                             tag+" "+role)
                    dest = root/tag
                    dest.mkdir()
                    for filename in ("native.json", "stdout.gz", "review/metrics.json"):
                        (dest/Path(filename).name).write_bytes(reader.extractfile(prefix+filename).read())
        return measure(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--published", action="store_true", help="read the published level archives")
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    result = measure_published(args.directory) if args.published else measure(args.directory)
    args.output.write_text(json.dumps(result,sort_keys=True,indent=2,allow_nan=False)+"\n")
