"""Stage one self-contained REANA workspace per case. No local builds or runs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil

HERE = Path(__file__).resolve().parent
PART = 2_500_000
METHODS = [
    "bounded_clock_visits_every_knot",
    "knots_midpoints_and_pre_history",
    "malformed_inputs_are_rejected",
    "onset_stops_particle_clock_before_heat",
    "thermal_response_and_serial_restart",
]
COUPLED = [
    "divided_restart_requires_all_readers",
    "failed_lookup_rolls_back_trial",
    "local_metal_fraction_drives_hot_energy",
    "peers_require_identical_table_and_uv",
    "primordial_zero_uv_matches_direct",
    "serial_restart_requires_original_table",
]
BLOCKS = [
    "a_magnetic_step_subcycles_only_the_dark_pairs",
    "bin_zero_is_a_shared_step",
    "fine_pairs_move_and_synchronize",
    "magnetic_bin_zero_matches_the_shared_solver",
    "magnetic_rejections_leave_the_box_unchanged",
    "rejection_leaves_the_synchronized_state_untouched",
]
MAGNETIC = [
    "a_field_in_uniform_gas_only_expands",
    "a_field_is_frozen_into_collapsing_gas",
    "a_uniform_field_survives_in_a_file",
    "an_alfven_wave_feels_the_expansion",
    "compression_works_against_the_field",
]
SUITES = {"tests": METHODS, "cooling": COUPLED, "blocks": BLOCKS, "magnetic": MAGNETIC}
NEGATIVE = ("rank", "missing", "changed", "receipt")
GRIDCHECK = ("gridtransfer", "finetransfer")
GRIDBOX = ("direct", "grid", "gridfine")
VOLUMES = ("transfer", "zerotransfer", "zero", "public", "fine", "prefix", "resume", *GRIDCHECK, *GRIDBOX)
LOWER = "af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf"
PARENT = "ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8"


def stage(root, case, parent=None, method=None, pair=None, *, magnetic=False, large_ranks=16):
    mpi = method is None
    low = case.startswith("low-")
    large = case.removeprefix("low-") in VOLUMES
    base = root/("mpi" if mpi else "root")
    inputs = json.loads((base/"build-input.json").read_bytes())
    build = json.loads((base/"out/build.json").read_bytes())
    assert build["plan"] == sha256((base/"build-input.json").read_bytes()).hexdigest()
    assert build["status"] == "finished" and not any(c["status"] for c in build["commands"])
    binary = "solver"
    if not mpi:
        binary, = [name for name, methods in SUITES.items() if method in methods]
        choices = SUITES[binary]
        if "methods" in build:
            assert build["methods"][binary] == choices
        else:
            assert binary == "tests" and build["revision"].startswith("e8cf7a3f3")
    ranks = (16 if case == "resume" else 8) if large else (2 if mpi else 1)
    if magnetic:
        assert large and pair is None and method is None
        assert large_ranks in (8, 16)
        ranks = (4 if case == "low-resume" else 8) if low else large_ranks
    if method in (COUPLED[0], COUPLED[3]):
        ranks = 3
    memory = "24Gi" if large else "4Gi"
    if magnetic and not low:
        memory = "32Gi"
    label = case if pair is None else f"pair-{case}-{len(pair['epochs'])}-{pair['seed']}"
    folder = root/label
    folder.mkdir()
    plan = dict(case=case, test=method, ranks=ranks, memory=memory, inputs={},
                revision=build["revision"], build=build["plan"], binary=build[binary])
    if magnetic:
        plan["magnetic_seed"] = 1.e-14
    files = []

    def put(path):
        dest = folder/path.name
        shutil.copyfile(path, dest)
        plan["inputs"][path.name] = sha256(dest.read_bytes()).hexdigest()
        files.append(path.name)

    def split(path, name, digest):
        parts = []
        with path.open("rb") as stream:
            while data := stream.read(PART):
                piece = f"{name}.part{len(parts):03d}"
                (folder/piece).write_bytes(data)
                files.append(piece)
                parts.append(piece)
        plan[name] = dict(parts=parts, sha256=digest)

    put(HERE/"case.py")
    if pair is not None:
        assert large and case.removeprefix("low-") in ("fine", "zero")
        plan["pair"] = pair
        put(HERE/"paired/paired_clock.py")
    split(base/"out"/(binary+".gz"), "program.gz", build[binary]["gz"])
    if mpi:
        runtime = HERE.parents[2]/"reana/m3/mpi_runtime.py" if magnetic else base/"mpi_runtime.py"
        if magnetic:
            assert sha256(runtime.read_bytes()).hexdigest() == inputs["drivers"]["mpi_runtime.py"]
        put(runtime)
        plan["wheels"] = build["wheels"]
    if large:
        put(HERE/"volume.py")
        put(HERE.parents[2]/"scripts/cosmic_formation.py")
        split(parent, "parent.bin", LOWER if low else PARENT)
        if case.removeprefix("low-") == "resume":
            previous = root/("low-prefix/out" if low else "prefix/out")
            receipt = json.loads((previous/"result.json").read_bytes())
            assert receipt["passed"] and receipt["plan"]["build"] == plan["build"]
            assert receipt["plan"].get("magnetic_seed") == plan.get("magnetic_seed")
            split(previous/"state.zip", "state.zip", receipt["state_zip"])
    sha = sha256()
    data = (json.dumps(plan, sort_keys=True, indent=2)+"\n").encode()
    sha.update(data)
    checksum = sha.hexdigest()
    (folder/"plan.json").write_bytes(data)
    step = dict(name="uv-"+label, environment=inputs["image"], compute_backend="kubernetes",
                kubernetes_cpu_request=str(ranks), kubernetes_cpu_limit=str(ranks),
                kubernetes_memory_limit=memory,
                commands=["timeout 3600 python3 -Bu case.py "+checksum])
    outputs = ["result.json", "progress"]
    if case.removeprefix("low-") == "prefix":
        outputs.append("state.zip")
    spec = dict(version="0.9.0", inputs=dict(files=files+["plan.json"]),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=outputs))
    (folder/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
    (folder/"intent").write_text(f"om26-uv-{checksum[:10]}-{label}\n")
    print(folder)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("build_folder", type=Path)
    cli.add_argument("group", choices=["units", "coupled", "blocks", "magnetic", "negative",
                                      *NEGATIVE, "transfer", "evolve", "resume",
                                      "fieldcheck", "fieldbox", "fieldresume", "field64check", "field64box",
                                      "gridcheck", "gridbox", "lowcheck", "lowbox"])
    cli.add_argument("--parent", type=Path)
    cli.add_argument("--field64-ranks", type=int, choices=(8, 16))
    args = cli.parse_args()
    if args.field64_ranks is not None and not args.group.startswith("field64"):
        cli.error("--field64-ranks applies only to the 64³ magnetic cases")
    base = args.build_folder
    if args.group == "units":
        for i, method in enumerate(METHODS):
            stage(base, "unit-"+str(i), method=method)
    elif args.group == "coupled":
        for i, method in enumerate(COUPLED):
            stage(base, "lookup-"+str(i), method=method)
    elif args.group in ("blocks", "magnetic"):
        for i, method in enumerate(SUITES[args.group]):
            stage(base, args.group+"-"+str(i), method=method)
    elif args.group in NEGATIVE:
        stage(base, args.group)
    elif args.group == "negative":
        for name in NEGATIVE:
            stage(base, name)
    else:
        if not args.parent:
            cli.error("volume cases require --parent")
        groups = dict(fieldcheck=("low-transfer", "low-zerotransfer", "low-finetransfer"),
                      fieldbox=("low-zero", "low-direct", "low-gridfine", "low-prefix"),
                      fieldresume=("low-resume",),
                      field64check=("transfer", "zerotransfer", "finetransfer"),
                      field64box=("zero", "direct", "gridfine"),
                      evolve=("zero", "public", "fine", "prefix"),
                      gridcheck=GRIDCHECK, gridbox=GRIDBOX,
                      lowcheck=["low-"+key for key in GRIDCHECK],
                      lowbox=["low-"+key for key in GRIDBOX])
        for name in groups.get(args.group, (args.group,)):
            stage(base, name, args.parent, magnetic=args.group.startswith("field"),
                  large_ranks=args.field64_ranks or 16)
