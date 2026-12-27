"""Replay the eight archived face-work histories, one adjacent pair of frames at a time."""
from hashlib import sha256
import json
import math
from pathlib import Path
import sys


OLD = Path(__file__).resolve().parents[1]
RESULTS = "ed3711ab10315ec2692dca762df081d56e8ef5465b284f66c67d2371e14da288"
MANIFEST = "60fd488c373be380c2e25a93243ba9135863649a0af130d11d070e61a95d2735"
NAMES = tuple(sorted(f"face-{seed}-{spin}-{side}" for seed in ("guide", "zero")
                     for spin in ("plus", "minus") for side in (8, 16)))
if (OLD/"isolated.py").is_file():
    sys.path.insert(0, str(OLD))


def require(ok, label):
    if not ok:
        raise ValueError(label)


def pinned(path, digest):
    raw = path.read_bytes()
    require(sha256(raw).hexdigest() == digest, f"changed isolated archive {path.name}")
    return json.loads(raw)


def receipt(key):
    """Bind the physical case, solver binary and original reduction to both pinned records."""
    import pairs

    meta = pinned(OLD/"rows"/"provenance.json", MANIFEST)
    report = pinned(OLD/"results.json", RESULTS)
    binary = meta["binaries"]["gas-blob"]
    require(report["passed"] is True and report["revision"] == meta["revision"]
            and report["binary"] == binary, "isolated release")
    scripts = [OLD/"isolated.py", OLD.parent/"field"/"field.py"]
    scripts.extend(OLD.parent/name for name in ("check_surface.py", "spin.py", "spin_grid.py"))
    inputs = dict(solver=binary, **{path.name: sha256(path.read_bytes()).hexdigest() for path in scripts})
    job = meta["runs"][key]
    args = pairs.inventory()[key]
    row = pairs.packet(job, (OLD/"rows"/(key+".txt")).read_bytes(), inputs, args)
    case = pairs.case(row, *args)
    prior = report["cases"][key]
    require(all(case[k] == prior[k] for k in ("faces", "work", "stdout", "thermal", "initial", "hydro")),
            key+" original digests or thermal history")
    require(len(row["thermal"]["step_changes"]) == row["steps"], key+" entropy inventory")
    return args, row, job["name"]


def read(directory: Path, key: str, evaluate) -> dict:
    """Read directory/key and call evaluate(before, after, prev, work, faces, grid) once per step."""
    require(key in NAMES, "unregistered isolated face case")
    import isolated as iso

    args, original, workflow = receipt(key)
    rule, seed, spin, n = args
    grid = iso.experiment(*args)
    folder = directory/key
    stdout = sha256((folder/"solver.txt").read_bytes()).hexdigest()
    require(stdout == original["stdout_sha256"], key+" native solver log")
    thermal = original["thermal"]
    steps = []
    with (folder/"record.faces").open("rb") as a, (folder/"work.txt").open("rb") as b:
        left, right = iso.Native(a), iso.Native(b)
        before, initial = iso.field.opening(left, spin+"-gravity", grid, seed == "guide")
        require(initial["initial_hydro_sha256"] == original["initial_hydro_sha256"]
                and iso.spin_grid.fluid_digest((c.q, c.b) for c in before) == original["initial_sha256"],
                key+" initial fluid")
        iso.work_header(right, rule, seed, spin, grid)
        prev = iso.work_frame(right, 0, grid)
        for j in range(1, grid.steps+1):
            iso.numbers(left, ["STEP", str(j)], 0)
            faces = {}
            for face in grid.faces:
                values = iso.numbers(left, ["F", *map(str, face)], 16)
                faces[face[:2]] = iso.surface.transfer(values, grid.dt)
            require(len(faces) == 3*n**3, key+" face inventory")
            after = iso.surface.frame(left, j, "gravity", grid=grid)
            work = iso.work_frame(right, j, grid)
            row = evaluate(before, after, prev, work, faces, grid)
            require(abs(row["entropy_change"]-thermal["step_changes"][j-1]) <= 1e-10,
                    f"{key} entropy change at step {j}")
            steps.append(row)
            before, prev = after, work
        for stream in (left, right):
            iso.numbers(stream, ["END", str(grid.steps)], 0)
            require(not stream.read(1), key+" data after END")
        faces_hash, work_hash = left.digest.hexdigest(), right.digest.hexdigest()
        require(faces_hash == original["sha256"] and work_hash == original["work_sha256"],
                key+" native face or work checksum")
    for metric, prior in (("thermal_kick", "thermal_kick"), ("entropy_kick", "entropy_kick"),
                          ("entropy_change", "change")):
        require(abs(math.fsum(row[metric] for row in steps)-thermal[prior]) <= 1e-10,
                key+" summed "+metric)
    return dict(steps=steps, sha256=faces_hash, work_sha256=work_hash, stdout_sha256=stdout,
                workflow=workflow, original=thermal)
