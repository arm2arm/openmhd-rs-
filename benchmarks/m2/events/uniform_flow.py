"""Prepare the registered uniform C01 material on an S20 path and audit the original native output."""
import argparse
import copy
import gzip
import hashlib
import io
import json
import math
import struct
import tarfile
from pathlib import Path

from review_coupled_branch import inspect as coupled_branch
from review_event_initial import inspect as check_initial
from review_event_initial import number, require


VELOCITY = (0.3, -0.2, 0.4)
FIELD = (0.2, 0.1, -0.3)
GAMMA = 5.0 / 3.0
ARG_FIELDS = "gamma p rho0 rho_x rho_y rho_z potential_amplitude vx vy vz bx by bz".split()
DRIFT_LIMIT = 1e-10


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encoded(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def file_record(data):
    return {"bytes": len(data), "sha256": sha(data)}


def uniform_material():
    values = [GAMMA, 1., 1., 0., 0., 0., 0., *VELOCITY, *FIELD]
    return {k: struct.pack(">d", v).hex() for k, v in zip(ARG_FIELDS + ["phi"], values + [0.])}


def native_arguments(literal):
    def xyz(words):
        require(len(words) == 3, "three Cartesian coordinates")
        return [repr(number(w)) for w in words]

    require(literal["field_parameters"] == uniform_material(), "registered uniform C01 fields")
    require(literal["periodic"] is True and literal["trajectory"] == "linear-unwrapped"
            and list(map(number, literal["anchor"])) == [0.] * 3
            and list(map(number, literal["width"])) == [1.] * 3
            and number(literal["t0"]) == 0. and number(literal["dt"]) == 0.1, "registered periodic macrostep")
    sites = literal["sites"]
    require(len(sites) == len({g["id"] for g in sites}) == 69, "69 distinct real owners")
    lines = [" ".join(["domain", "periodic", *xyz(literal["anchor"]), *xyz(literal["width"])])]
    for g in sites:
        require(g["winding"] == [0, 0, 0], "initial wrapped generator")
        lines.append(" ".join(["cell", g["id"], *xyz(g["position"]), "0", "0", "0", *xyz(g["velocity"]), "0"]))
    return [literal["field_parameters"][k] for k in ARG_FIELDS] + [literal["dt"], "\n".join(lines) + "\n"]


def select(reference, case):
    index_bytes = (reference / "index.json").read_bytes()
    index = json.loads(index_bytes)
    original = index["cases"][case]
    archive = (reference / "evidence.tar.gz").read_bytes()
    require(original["case"]["periodic"] is True and sha(archive) == index["archive_sha256"], "original periodic path archive")
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r:gz") as tar:
        source = tar.extractfile(case + "/literal.json").read()
        terminal = json.load(tar.extractfile(case + "/terminal.json"))
        result = json.load(tar.extractfile(case + "/result.json"))
    workflow = original["workflow"]
    require(result == workflow and terminal["status"] == "finished" and terminal["version"] == 1
            and terminal["id"] == workflow["uuid"] and terminal["workflow"] == workflow["workflow"]
            and workflow["outputs"]["literal.json"] == file_record(source), "original measured path")
    literal = json.loads(source)
    require(all(literal[k] == original["case"][k] for k in ("periodic", "permutation", "epsilon_exponent", "centre_shift_1024")),
            "shift, width and permutation of selected path")
    literal["field_parameters"] = uniform_material()
    return dict(schema="m2c-uniform-topology-input-v1", case=case, geometry_workflow=workflow["uuid"],
                original_literal=sha(source), registry=sha(index_bytes), archive=sha(archive),
                literal=literal, arguments=native_arguments(literal))


class UniformHistory:
    def __init__(self, ids):
        self.ids = set(ids)
        self.bscale = math.sqrt(math.fsum(b*b for b in FIELD))
        energy = 1. / (GAMMA - 1.) + 0.5 * math.fsum(v*v for v in (*VELOCITY, *FIELD))
        self.expected = (1., *VELOCITY, energy)
        self.speed = math.sqrt(2. * energy)
        self.scales = (1., self.speed, self.speed, self.speed, energy)
        self.stages = {}
        self.last = 0
        self.intervals = 0

    def stage(self, name, tick, records):
        previous = self.stages.get(name, {"visits": 0, "owners_checked": 0, "maxima": {}, "gas_budget": [0.] * 5})
        stage = copy.deepcopy(previous)
        totals = [[] for _ in range(5)]
        seen = set()
        for owner, volume, q, b, target, a, phi in records:
            require(len(q) == 5 and len(b) == len(a) == 3 and (target is None or len(target) == 3), "C01 components")
            require(all(math.isfinite(v) for v in (volume, *q, *b, *a, phi, *(target or ()))), "finite C01 state")
            require(owner in self.ids and owner not in seen and volume > 0 and q[0] > 0, "positive unique C01 cell")
            seen.add(owner)
            rho = q[0] / volume
            vel = tuple(p / q[0] for p in q[1:4])
            pressure = (GAMMA - 1.) * (q[4] / volume - 0.5 * (rho * math.fsum(x*x for x in vel) + math.fsum(x*x for x in b)))
            require(math.isfinite(pressure) and pressure > 0, "positive recovered C01 pressure")
            stage["min_density"] = min(stage.get("min_density", rho), rho)
            stage["min_pressure"] = min(stage.get("min_pressure", pressure), pressure)
            errors = {"density": abs(rho - 1.), "pressure": abs(pressure - 1.),
                      "velocity": max(abs(x-y) for x,y in zip(vel,VELOCITY)) / self.speed,
                      "field": max(abs(x-y) for x,y in zip(b,FIELD)) / self.bscale,
                      "potential": max(map(abs,a)) / self.bscale,
                      "phi": abs(phi) / (self.speed * self.bscale)}
            if target is not None:
                errors["induction_target"] = max(abs(x-y) for x,y in zip(target,FIELD)) / self.bscale
            for key, error in errors.items():
                require(math.isfinite(error), "finite C01 " + key)
                old = stage["maxima"].get(key)
                if old is None or error > old["scaled"]:
                    stage["maxima"][key] = {"scaled": error, "owner": owner, "tick": tick}
            for values, component in zip(totals,q):
                values.append(component)
        require(seen == self.ids and seen, "complete C01 owner set")
        for i,(total,initial,scale) in enumerate(zip(totals,self.expected,self.scales)):
            stage["gas_budget"][i] = max(stage["gas_budget"][i], abs(math.fsum(total)-initial) / scale)
        stage["visits"] += 1
        stage["owners_checked"] += len(seen)
        return stage

    def observe(self, tick, cells):
        require(tick > self.last, "increasing accepted ticks")
        stages = {
            name: self.stage(name, tick, ((key, c["v"], *c["states"][i], c["targets"][i], *c["potential"][i])
                                         for key,c in cells.items()))
            for i,name in enumerate(("predictor","corrector"))
        }
        self.stages.update(stages)
        self.last = tick
        self.intervals += 1

    def passed(self):
        return bool(self.stages) and all(
            max(s["gas_budget"]) <= DRIFT_LIMIT and all(r["scaled"] <= DRIFT_LIMIT for r in s["maxima"].values())
            for s in self.stages.values()
        )


def initial_cells(raw):
    lines = raw.decode("ascii").splitlines()
    for line in lines[2:-1]:
        row = line.split()
        x = list(map(number,row[2:]))
        yield row[1], x[9], x[10:15], x[19:22], None, x[15:18], x[18]


def review(selection, folder, level=None, initial=None):
    def body(n):
        return (folder / n).read_bytes()
    def load(n):
        return json.loads(body(n))

    result_bytes, case_bytes = body("native-result.json"), body("native-case.json")
    result, case = json.loads(result_bytes), json.loads(case_bytes)
    acquired, service, terminal = map(load, ("native-acquisition.json", "native-service.json", "native-terminal.json"))
    inputs = body("native-inputs.json")
    uid = service["uuid"]
    require(terminal["id"] == uid == acquired["uuid"] == json.loads(inputs)["uuid"] and terminal["status"] == "finished"
            and type(terminal["version"]) is int and terminal["version"] == 1
            and terminal["name"] == acquired["workflow"] and terminal["workflow"] == service["workflow"] == terminal["name"] + ".1"
            and service["inputs"] == sha(inputs) and json.loads(inputs)["files"]["case.json"] == file_record(case_bytes)
            and acquired["case"] == sha(case_bytes) and service["outputs"]["result.json"] == file_record(result_bytes)
            and acquired["result"] == sha(result_bytes),
            "original finished native workflow, input and output")
    prefix = [] if level is None else ["--branch", str(level), "full", "contact-refined"]
    require(case == result["case"] and case["program"] == "m2c-event-initial" and case["args"] == prefix + selection["arguments"]
            and case["build"] == acquired["parent"] and result["returncode"] == 0 and result["timed_out"] is False
            and acquired["complete"] is True, "actual uniform native invocation")
    path = folder / "native.gz"
    compressed_hash = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            compressed_hash.update(chunk)
    require(compressed_hash.hexdigest() == acquired["compressed_sha256"], "compressed native data")
    digest = hashlib.sha256()
    size = 0
    with gzip.open(path,"rb") as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b""):
            digest.update(chunk)
            size += len(chunk)
    raw_hash = digest.hexdigest()
    require(raw_hash == result["stdout_sha256"] == acquired["raw_sha256"] and size == result["native_stdout_bytes"], "native output stream")
    literal = selection["literal"]
    history = UniformHistory(s["id"] for s in literal["sites"])
    selected = sha(encoded(selection))
    with gzip.open(path,"rb") as stream:
        if level is None:
            raw = b"".join(stream.readline() for _ in range(len(history.ids)+3))
            require(not stream.read(1) and initial is None, "initialization only")
            branch = check_initial(literal,raw)
            history.stages["initial"] = history.stage("initial",0,initial_cells(raw))
        else:
            require(initial is not None and initial["schema"] == "m2c-uniform-topology-output-v1"
                    and initial["mode"] == "initial" and initial["passed"] is True and initial["selection"] == selected
                    and initial["native"] != uid and initial["source"] == case["source"]
                    and initial["build"] == case["build"] and initial["binary"] == case["binary"],
                    "independently measured matching initialization")
            pins = dict(original_initial_stdout=initial["raw"],level=level,witness=True,clock_mode="contact-refined",steps="full")
            branch = coupled_branch(stream,literal,pins,observe_cells=history.observe)
            require(branch["whole_branch"] and history.intervals == branch["intervals"] and history.last == branch["ticks"]
                    and branch["positive_stage_incidents"] >= 2 and branch["witness_incidents"] == 2, "full sampled topology change")
    return dict(schema="m2c-uniform-topology-output-v1", mode="initial" if level is None else "full",
                selection=selected, source=case["source"], binary=case["binary"], build=case["build"], native=uid,
                raw=raw_hash, initial_native=initial["native"] if initial is not None else None,
                passed=history.passed(), limit=DRIFT_LIMIT, stages=history.stages, branch=branch)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode",required=True)
    for name in ("prepare", "initial", "full"):
        c = commands.add_parser(name)
        c.add_argument("reference",type=Path,help="published m2_transient_face reference directory")
        c.add_argument("case")
        if name != "prepare":
            c.add_argument("native_folder",type=Path)
        if name == "full":
            c.add_argument("level",type=int,choices=(8,9,10))
            c.add_argument("initial_report",type=Path)
        c.add_argument("output",type=Path)
    args = parser.parse_args()
    selection = select(args.reference,args.case)
    out = selection
    if args.mode != "prepare":
        initial = json.loads(args.initial_report.read_bytes()) if args.mode == "full" else None
        out = review(selection,args.native_folder,getattr(args,"level",None),initial)
    with args.output.open("x") as f:
        f.write(encoded(out).decode())
    return 0 if out.get("passed",True) else 1


if __name__ == "__main__":
    raise SystemExit(main())
