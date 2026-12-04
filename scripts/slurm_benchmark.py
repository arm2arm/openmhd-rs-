"""Stage, submit and verify OpenMHD benchmark campaigns on Slurm."""

import argparse
from collections import defaultdict
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
M3 = Path("reana/m3")
GRAVITY = Path("benchmarks/m3/gravity-threading")
ARCHIVES = Path("tests/reference/m3_parallel")
REPLAY = ARCHIVES / "hybrid-26750efba-26750efba.tar.gz"
GRAVITY_ARCHIVE = Path("tests/reference/m3_gravity_threading")
HYBRID_MANIFEST = Path("apps/openmhd-mpi/Cargo.toml")
FLIP = Path("docs/galaxy/fixtures/m2c_tessellation_flip.txt")
ANALYTIC_GEOMETRY = Path("docs/galaxy/fixtures/geometry3_analytic_v1.json")
JITTER = Path("crates/mhd-vector-pot/tests/fixtures/m2c_shared_jitter.bits")

sys.path[:0] = [str(ROOT / M3), str(ROOT / GRAVITY)]
from case import matrix as gravity_matrix
from fixtures import fixture
from mpi_matrix import fixed, indexed_mesh, strong
from mpi_reduce import byteset
from verify_node_scaling import bundle, load_case


def require(condition, label):
    if not condition:
        raise ValueError(label)


def pin(path):
    body = path.read_bytes()
    return dict(bytes=len(body), sha256=hashlib.sha256(body).hexdigest())


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, indent=2, sort_keys=True, allow_nan=False)
            stream.write("\n")
            stream.flush()
            os.link(temporary, path)
        finally:
            temporary.unlink()


def archive_source(run):
    subprocess.run(["git", "diff", "--quiet", "HEAD"], cwd=ROOT, check=True)
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    paths = ["Cargo.toml", "Cargo.lock", "rust-toolchain.toml", "crates", "apps",
             str(M3), str(GRAVITY), str(FLIP), str(ANALYTIC_GEOMETRY), "scripts/slurm_benchmark.py",
             "examples/slurm/campaign.sbatch", str(REPLAY),
             str(ARCHIVES / "cases-512c762ebb.tar.gz"),
             str(ARCHIVES / "large-kdk-512c762ebb-131cbfc7.tar.gz"),
             str(GRAVITY_ARCHIVE / "registration.json"), str(GRAVITY_ARCHIVE / "records.tar.gz")]
    archive = run / "source.tar"
    subprocess.run(["git", "archive", "--format=tar", "--prefix=source/",
                    "--output=" + str(archive), revision, "--", *paths], cwd=ROOT, check=True)
    with tarfile.open(archive) as source:
        members = source.getmembers()
        require(all((m.isfile() or m.isdir()) and Path(m.name).parts[0] == "source"
                    and ".." not in Path(m.name).parts
                    for m in members), "source archive contains unexpected paths")
        source.extractall(run, members=members)
    files = {str(path.relative_to(run / "source")): pin(path)
             for path in (run / "source").rglob("*") if path.is_file()}
    return revision, pin(archive), files


def cases_for(suite):
    if suite == "analysis":
        return []
    if suite == "canary":
        mesh = [fixed("flip-mesh", 1, 1, True), fixed("flip-mesh", 2, 1)]
        gravity = {k: v for k, v in gravity_matrix().items() if v["n"] == 2 and v["ranks"] == 2}
    elif suite in ("mesh", "mesh-calibration"):
        n = 8 if suite == "mesh" else 4
        mesh = [fixed("jitter-mesh", 1, threads, n=n, repeats=3) for threads in (1, 2, 4, 8)]
        gravity = {}
    elif suite == "indexed-geometry":
        mesh = [dict(case, label=case.get("label", f"indexed-n{case['n']}"))
                for case in indexed_mesh().values()]
        gravity = {}
    elif suite == "field-operators":
        mesh = [fixed(label, ranks, threads, reference, rank_stderr=True, **options)
                for label in ("moving-curl3", "curl-flux3", "point-curl3")
                for ranks, threads, reference, options in (
                    (1, 1, True, {}), (2, 2, False, {}), (4, 1, False, {}),
                    (4, 1, False, {"halo": "full"}))]
        mesh.extend(fixed("point-curl3", 8, 1, rank_stderr=True, **options)
                    for options in ({}, {"halo": "full"}, {"reverse": True}))
        gravity = {}
    elif suite == "inter-node":
        fixtures = [dict(fixed("jitter-mesh", 1, 1), label=f"indexed-n{side}", n=side,
                         problem="deform", indexed=True, expect_periodic_crossing=True,
                         times=["0.75"], timeout=1800) for side in (9, 16)]
        fixtures.append(fixed("point-curl3", 1, 1))
        mesh = []
        for case in fixtures:
            mesh.append(dict(case, nodes=1, reference=True, rank_stderr=True))
            modes = ("sparse", "full") if case["family"] == "field3" else ("sparse",)
            mesh.extend(dict(case, nodes=nodes, ranks=8, halo=mode, repeats=3, rank_stderr=True)
                        for mode in modes for nodes in (1, 2))
        gravity = {}
    elif suite == "hybrid":
        mesh, gravity = strong(), {}
    else:
        mesh, gravity = [], gravity_matrix()
    tasks = []
    for case in mesh:
        tasks.append(dict(kind="hybrid", case=case, memory=4096,
                          minutes=math.ceil((case["timeout"] * case["repeats"] + 120) / 60)))
    for label, case in gravity.items():
        tasks.append(dict(kind="gravity", case=case, label=label, memory=2048, minutes=10))
    return tasks


def groups_for(tasks):
    groups = defaultdict(list)
    for index, row in enumerate(tasks):
        case = row["case"]
        group = (case.get("nodes", 1), case["ranks"], case["threads"], row["memory"], row["minutes"])
        groups[group].append(index)
    return [dict(ranks=ranks, threads=threads, memory=memory, minutes=minutes, tasks=indices,
                 **({"nodes": nodes} if nodes > 1 else {}))
            for (nodes, ranks, threads, memory, minutes), indices in groups.items()]


def prepare(run, suite):
    run.mkdir(parents=True, exist_ok=False)
    revision, source_archive, files = archive_source(run)
    tasks = cases_for(suite)
    write(run / "plan.json", dict(schema="openmhd.slurm.benchmark-plan.v1", source=revision,
                                source_archive=source_archive, files=files, suite=suite, tasks=tasks,
                                groups=groups_for(tasks)))
    print(run / "plan.json")


def load(run):
    plan = read(run / "plan.json")
    require(plan["schema"] == "openmhd.slurm.benchmark-plan.v1"
            and plan["tasks"] == cases_for(plan["suite"])
            and plan["groups"] == groups_for(plan["tasks"]), "immutable campaign catalogue")
    return plan


def check_source(run, plan, names=None):
    if names is None:
        require(pin(run / "source.tar") == plan["source_archive"], "original Git source archive")
        names = plan["files"]
    for name in names:
        path = run / "source" / name
        require(not path.is_symlink() and pin(path) == plan["files"][str(name)],
                "staged source or input changed: " + str(name))


def build_features(plan, name):
    if plan["suite"] in ("indexed-geometry", "inter-node") and name == "openmhd-mpi":
        return ["moving-mesh/large-geometry-budget"]
    return []


def reuse_build(run, prior, plan, configuration):
    old_plan = load(prior)
    old_config = read(prior / "submission/configuration.json")
    verified = read(prior / "verified.json")
    source = prior / "build"
    receipt = read(source / "receipt.json")
    require(verified["passed"] is True and verified["plan"] == pin(prior / "plan.json")
            and receipt["source"] == plan["source"] == old_plan["source"]
            and receipt["archive"] == plan["source_archive"] == old_plan["source_archive"]
            and all(configuration[key] == old_config[key]
                    for key in ("mpi_prefix", "mpi", "rust_bin", "libraries")),
            "verified build for the same source archive and site environment")
    names = {"openmhd-mpi" if row["kind"] == "hybrid" else "gravity-kernel" for row in plan["tasks"]}
    target = run / "build"
    target.mkdir()
    for name in sorted(names):
        binary = receipt["binaries"][name]
        require(binary.get("features", []) == build_features(plan, name)
                and pin(source / name) == binary["file"], "reused compiled executable and features")
        shutil.copy2(source / name, target / name)
    require(pin(source / "logs/commands.log") == receipt["log"], "reused build log")
    (target / "logs").mkdir()
    shutil.copyfile(source / "logs/commands.log", target / "logs/commands.log")
    shutil.copyfile(source / "receipt.json", target / "receipt.json")
    write(run / "submission/reused-build.json", dict(job_id=receipt["job_id"], source=receipt["source"],
                                                     receipt=pin(target / "receipt.json")))


def submit(args):
    run = args.run.resolve()
    plan = load(run)
    check_source(run, plan)
    if plan["suite"] == "inter-node":
        require(args.node and args.peer_node and args.node != args.peer_node,
                "the inter-node suite needs two distinct nodes in the selected partition")
        listed = subprocess.check_output(["sinfo", "-Nh", "-p", args.partition, "-o", "%N"], text=True)
        require({args.node, args.peer_node}.issubset(listed.split()),
                "both inter-node benchmark hosts must belong to the requested Slurm partition")
    else:
        require(not args.peer_node, "--peer-node applies to the inter-node suite")
    if plan["tasks"]:
        require(args.mpi and args.mpi_prefix and args.rust_bin
                and (args.mpi_prefix / "bin/mpicc").is_file() and (args.rust_bin / "cargo").is_file(),
                "benchmark cases require the site MPI and pinned Rust toolchain")
    state = run / "submission"
    state.mkdir(exist_ok=False)
    (run / "logs").mkdir()
    configuration = dict(plan=pin(run / "plan.json"), partition=args.partition, node=args.node,
                         mpi=args.mpi, mpi_prefix=str(args.mpi_prefix.resolve()) if args.mpi_prefix else None,
                         rust_bin=str(args.rust_bin.resolve()) if args.rust_bin else None,
                         libraries=os.environ.get("LD_LIBRARY_PATH", ""))
    if args.peer_node:
        configuration["peer_node"] = args.peer_node
    write(state / "configuration.json", configuration)
    jobs = {}

    def send(label, stage, *, nodes=1, ranks=1, threads=1, memory=2048, minutes=10, parent=None, array=None):
        command = ["sbatch", "--parsable", "--nodes=" + str(nodes), "--partition=" + args.partition,
                   "--job-name=openmhd-" + label, "--ntasks=" + str(ranks),
                   "--cpus-per-task=" + str(threads), "--mem=" + str(memory) + "M",
                   "--time=" + str(minutes), "--output=" + str(run / "logs/%x-%j.log"),
                   "--kill-on-invalid-dep=yes"]
        if nodes == 2:
            command.extend([f"--nodelist={args.node},{args.peer_node}", f"--ntasks-per-node={ranks // nodes}"])
        elif args.node:
            command.append("--nodelist=" + args.node)
        if plan["suite"] == "inter-node":
            command.append("--threads-per-core=1")
        if args.account:
            command.append("--account=" + args.account)
        if parent:
            command.append("--dependency=afterok:" + parent)
        if array:
            command.append("--array=" + array)
        command += [str(run / "source/examples/slurm/campaign.sbatch"), str(run), *stage]
        write(state / (label + ".intent.json"), dict(argv=command))
        result = subprocess.run(command, text=True, capture_output=True)
        write(state / (label + ".json"), dict(returncode=result.returncode, stdout=result.stdout,
                                              stderr=result.stderr))
        token = result.stdout.strip().split(";", 1)[0]
        require(result.returncode == 0 and token.isdecimal(), "Slurm submission " + label + ": " + result.stderr)
        jobs[label] = token
        print(label, token, flush=True)
        return token

    if plan["tasks"]:
        if args.build_from:
            reuse_build(run, args.build_from.resolve(), plan, configuration)
            dependency = None
        else:
            dependency = send("build", ["build"], threads=8, memory=8192, minutes=45)
        for index, group in enumerate(plan["groups"]):
            dependency = send("cases-" + str(index), ["case", str(index)], parent=dependency,
                              nodes=group.get("nodes", 1), ranks=group["ranks"], threads=group["threads"],
                              memory=group["memory"], minutes=group["minutes"],
                              array="0-" + str(len(group["tasks"]) - 1) + "%1")
    else:
        dependency = None
    send("review", ["review"], parent=dependency, minutes=20,
         memory=4096 if plan["suite"] == "inter-node" else 2048)
    write(state / "jobs.json", jobs)


def command(argv, folder, env):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / ("commands.log" if argv[0] != "python3" else "runner.log")
    with path.open("ab") as log:
        log.write((json.dumps(argv) + "\n").encode())
        log.flush()
        run = subprocess.run(argv, cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT)
    require(run.returncode == 0, "command failed in " + str(path) + ": " + " ".join(argv))
    return run


def memory_peak():
    for line in Path("/proc/self/cgroup").read_text().splitlines():
        if line.startswith("0::"):
            scope = Path("/sys/fs/cgroup") / line[3:].lstrip("/")
            job = "job_" + os.environ["SLURM_JOB_ID"]
            for parent in (scope, *scope.parents):
                if parent.name == job:
                    path = parent / "memory.peak"
                    if path.is_file():
                        return int(path.read_text())
    return None


def build(run, plan, env):
    source = run / "source"
    build_dir = run / "build"
    build_dir.mkdir()
    release = re.search(r'^channel = "([^"]+)"', (source / "rust-toolchain.toml").read_text(), re.M)[1]
    require(subprocess.check_output(["rustc", "--version"], env=env, text=True).split()[1] == release,
            "project Rust toolchain " + release)
    binaries = {}
    needed = {row["kind"] for row in plan["tasks"]}
    logs = build_dir / "logs"
    builds = {}
    if "hybrid" in needed:
        builds["openmhd-mpi"] = (source / HYBRID_MANIFEST, build_dir / "hybrid-target")
    if "gravity" in needed:
        builds["gravity-kernel"] = (source / GRAVITY / "Cargo.toml", build_dir / "gravity-target")
    for name, (manifest, target) in builds.items():
        options = ["--manifest-path", str(manifest)]
        features = build_features(plan, name)
        compile_options = ["--features", ",".join(features)] if features else []
        selected = dict(env, CARGO_TARGET_DIR=str(target), CARGO_BUILD_JOBS=os.environ["SLURM_CPUS_PER_TASK"])
        command(["cargo", "fmt", *options, "--all", "--", "--check"], logs, selected)
        command(["cargo", "clippy", *options, *compile_options, "--release", "--all-targets", "--locked", "--",
                 "-D", "warnings"], logs, selected)
        command(["cargo", "build", *options, *compile_options, "--release", "--locked"], logs, selected)
        dest = build_dir / name
        if name == "openmhd-mpi":
            shutil.copyfile(target / "release" / name, dest)
            dest.chmod(0o755)
        else:
            command(["mpicc", "-std=c11", "-O3", "-fopenmp", "-fno-fast-math", "-ffp-contract=off",
                     "-Wall", "-Wextra", "-Werror", str(source / GRAVITY / "gravity_kernel.c"),
                     str(target / "release/libgravity_bench_team.a"), "-ldl", "-lpthread", "-lm",
                     "-o", str(dest)], logs, env)
        linked = subprocess.check_output(["ldd", str(dest)], env=env, text=True)
        require("libmpi" in linked and "not found" not in linked, "site MPI dynamic linkage")
        binaries[name] = dict(file=pin(dest), libraries=linked, features=features)
    write(build_dir / "receipt.json", dict(job_id=os.environ["SLURM_JOB_ID"], source=plan["source"],
                                           archive=plan["source_archive"], binaries=binaries,
                                           compiler=subprocess.check_output(["rustc", "-Vv"], env=env, text=True),
                                           platform=Path("/etc/os-release").read_text(),
                                           mpi=subprocess.check_output(["mpicc", "--showme:version"],
                                                                       env=env, text=True).strip(),
                                           log=pin(logs / "commands.log"), memory_peak_bytes=memory_peak()))


def execute_case(run, plan, group_index, env):
    group = plan["groups"][group_index]
    index = group["tasks"][int(os.environ["SLURM_ARRAY_TASK_ID"])]
    row = plan["tasks"][index]
    case = dict(row["case"])
    if plan["suite"] == "inter-node":
        configuration = read(run / "submission/configuration.json")
        nodes = [configuration["node"]]
        if case["nodes"] == 2:
            nodes.append(configuration["peer_node"])
        actual = subprocess.check_output(["scontrol", "show", "hostnames", os.environ["SLURM_JOB_NODELIST"]],
                                         text=True).split()
        require(sorted(actual) == sorted(nodes), "Slurm job reserved the registered nodes")
        case.update(slurm_nodes=nodes, writer_node=os.environ["SLURMD_NODENAME"])
    folder = run / "cases" / str(index)
    folder.mkdir(parents=True, exist_ok=False)
    source = run / "source"
    check_source(run, plan, [M3 / "mpi_runtime.py", M3 / "mpi_case.py", GRAVITY / "case.py",
                             GRAVITY / "fixtures.py", FLIP, JITTER])
    if "slurm_nodes" in case:
        check_source(run, plan, [M3 / "slurm_layout.py"])
    build_dir = run / "build"
    built = read(build_dir / "receipt.json")
    require(built["source"] == plan["source"] and built["archive"] == plan["source_archive"], "case build source")
    name = "openmhd-mpi" if row["kind"] == "hybrid" else "gravity-kernel"
    binary = build_dir / name
    binary_receipt = built["binaries"][name]
    require(pin(binary) == binary_receipt["file"]
            and binary_receipt.get("features", []) == build_features(plan, name), "Slurm build binary and features")
    os.link(binary, folder / name)
    case.update(source=plan["source"], parent=built["job_id"])
    if row["kind"] == "hybrid":
        case["binary_sha256"] = pin(binary)["sha256"]
        script = source / M3 / "mpi_case.py"
        if case["problem"] == "flip":
            shutil.copyfile(source / FLIP, folder / "flip.txt")
        if case.get("tangent"):
            shutil.copyfile(source / JITTER, folder / "jitter.bits")
        outputs = ("result.json", "output.tar.gz", "process.log")
    else:
        catalogue, reference = fixture(case["n"], source / ARCHIVES)
        (folder / "catalogue.txt").write_bytes(catalogue)
        write(folder / "reference.json", reference)
        case.update(executable=pin(binary)["sha256"], catalogue=pin(folder / "catalogue.txt")["sha256"],
                    reference=pin(folder / "reference.json")["sha256"])
        script = source / GRAVITY / "case.py"
        outputs = ("result.json", "forces.csv", "timings.csv", "process.log")
    write(folder / "case.json", case)
    command(["python3", "-B", str(script)], folder, env)
    require(read(folder / "result.json")["case"] == case, "completed selected case")
    write(folder / "receipt.json", dict(job_id=os.environ["SLURM_JOB_ID"],
                                       array_id=os.environ["SLURM_ARRAY_JOB_ID"],
                                       array_task=int(os.environ["SLURM_ARRAY_TASK_ID"]),
                                       node=os.environ["SLURMD_NODENAME"], case=pin(folder / "case.json"),
                                       memory_peak_bytes=memory_peak(), outputs={n: pin(folder / n) for n in outputs}))


def compare(run, label, rows, env, archive=False, kind="strong"):
    folder = run / "review" / label
    folder.mkdir(parents=True)
    first = rows[0][1]
    settings = first["case"]
    identities = []
    for i, (identifier, result, raw) in enumerate(rows):
        result_path = folder / f"case-{i}.json"
        archive_path = folder / f"case-{i}.tar.gz"
        if archive:
            result_path.write_bytes(result.pop("_archived"))
        else:
            case_dir = run / "cases" / result.pop("_index")
            result_path.write_bytes((case_dir / "result.json").read_bytes())
            if kind == "topology":
                shutil.copyfile(case_dir / "process.log", folder / f"case-{i}.log")
        archive_path.write_bytes(raw)
        identities.append({("uuid" if archive else "job_id"): identifier,
                           "result_sha256": pin(result_path)["sha256"],
                           "archive_sha256": pin(archive_path)["sha256"]})
    plan = dict(label=settings["label"], source=settings["source"], parent=settings["parent"],
                exe=settings["binary_sha256"], kind=kind, cases=identities)
    if not archive:
        plan["scheduler"] = "slurm"
    write(folder / "comparison.json", plan)
    command(["python3", "-B", str(run / "source" / M3 / "mpi_reduce.py")], folder, env)
    return folder / "verified.json"


def replay(run, env):
    index, files = bundle(run / "source" / REPLAY)
    rows = []
    for uid, entry in index.items():
        if set(entry["outputs"]) != {"result.json", "output.tar.gz", "process.log"}:
            continue
        body = files[entry["outputs"]["result.json"]]
        result = json.loads(body)
        selection = result["case"]
        if selection["label"] == "flip-mesh" and not selection.get("scaling"):
            load_case(index, files, uid)
            rows.append((uid, dict(result, _archived=body), files[result["archive_sha256"]]))
    require(len(rows) >= 2 and sum(row[1]["case"]["reference"] for row in rows) == 1,
            "multiple original flip layouts and one reference")
    path = compare(run, "archived-flip", rows, env, archive=True)
    reference = next(row for row in rows if row[1]["case"]["reference"])
    return path, byteset(run / "review/archived-flip" / f"case-{rows.index(reference)}.tar.gz")


def replay_gravity_archive(run):
    from report import review as archived_review

    archived = run / "source" / GRAVITY_ARCHIVE
    _, verdict = archived_review(archived / "records.tar.gz", (archived / "registration.json").read_bytes(),
                                run / "source" / ARCHIVES)
    path = run / "review" / "archived-gravity.json"
    write(path, verdict)
    return path


def review(run, plan, env):
    verified = {}
    by_family = defaultdict(list)
    force = {}
    jobs = set()
    for i, row in enumerate(plan["tasks"]):
        folder = run / "cases" / str(i)
        receipt = read(folder / "receipt.json")
        job = receipt["job_id"]
        require(job not in jobs and receipt["case"] == pin(folder / "case.json")
                and all(pin(folder / n) == value for n, value in receipt["outputs"].items()), "original task closure")
        jobs.add(job)
        result = read(folder / "result.json")
        require(result["case"] == read(folder / "case.json") and result["case"]["source"] == plan["source"]
                and all(result["case"][k] == v for k, v in row["case"].items()), "registered case and source")
        if row["kind"] == "hybrid":
            by_family[row["case"]["label"]].append((job, dict(result, _index=str(i)),
                                                   (folder / "output.tar.gz").read_bytes()))
        else:
            from case import placements, read_forces, timings
            config = result["case"]
            data = (folder / "forces.csv").read_bytes()
            require(pin(folder / "forces.csv")["sha256"] == result["forces_sha256"]
                    and pin(folder / "timings.csv")["sha256"] == result["timings_sha256"]
                    and pin(folder / "process.log")["sha256"] == result["log_sha256"], "gravity output identities")
            require(read_forces(data.decode(), (folder / "catalogue.txt").read_bytes(),
                                read(folder / "reference.json")) == result["physics"]
                    and timings((folder / "timings.csv").read_text()) == result["medians"]
                    and placements((folder / "process.log").read_text(), config)
                    == {int(k): v for k, v in result["placement"].items()}, "independent force, time and placement replay")
            same = force.setdefault(config["n"], data)
            require(data == same, "same force CSV across gravity backends and layouts")
            verified[row["label"]] = dict(job_id=job, category="gravity", medians=result["medians"],
                                           memory_peak_bytes=receipt["memory_peak_bytes"])
    if plan["suite"] in ("analysis", "canary"):
        path, reference = replay(run, env)
        verified["archived-flip"] = pin(path)
        if plan["suite"] == "analysis":
            verified["archived-gravity"] = pin(replay_gravity_archive(run))
        if "flip-mesh" in by_family:
            current = by_family["flip-mesh"][0][1]
            require(current["scientific"] ==
                    {name: hashlib.sha256(body).hexdigest() for name, body in reference.items()
                     if name != "ownership.csv"}, "native flip reproduces archived scientific files")
    for label, rows in by_family.items():
        if plan["suite"] == "inter-node":
            kind = "topology"
        else:
            kind = "layout" if plan["suite"] in ("mesh", "mesh-calibration") else "strong"
        verified[label] = pin(compare(run, label, rows, env, kind=kind))
    write(run / "verified.json", dict(schema="openmhd.slurm.benchmark-result.v1",
                                      source=plan["source"], suite=plan["suite"], cases=len(jobs),
                                      plan=pin(run / "plan.json"), review_job_id=os.environ["SLURM_JOB_ID"],
                                      checks=verified, passed=True))


def worker(run, stage, index):
    plan = load(run)
    configuration = read(run / "submission/configuration.json")
    require(configuration["plan"] == pin(run / "plan.json"), "submitted plan identity")
    if configuration["node"]:
        allowed = {configuration["node"]}
        if stage == "case" and plan["groups"][index].get("nodes") == 2:
            allowed.add(configuration["peer_node"])
        require(os.environ["SLURMD_NODENAME"] in allowed, "requested Slurm node")
    env = dict(os.environ, OPENMHD_JOB_SCHEDULER="slurm", OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1")
    if plan["tasks"]:
        mpi = Path(configuration["mpi_prefix"])
        env.update(OPENMHD_SLURM_MPI=configuration["mpi"], MPICC=str(mpi / "bin/mpicc"))
        env["PATH"] = os.pathsep.join((configuration["rust_bin"], str(mpi / "bin"), env["PATH"]))
        env["LD_LIBRARY_PATH"] = os.pathsep.join(
            (str(mpi / "lib"), str(mpi / "lib64"), configuration["libraries"])).rstrip(os.pathsep)
    env["PYTHONPATH"] = os.pathsep.join(map(str, (run / "source" / M3, run / "source" / GRAVITY)))
    if stage == "build":
        check_source(run, plan)
        build(run, plan, env)
    elif stage == "case":
        execute_case(run, plan, index, env)
    else:
        check_source(run, plan)
        review(run, plan, env)


def wait(run, minutes):
    pending = read(run / "submission/jobs.json")
    deadline = time.monotonic() + 60 * minutes
    absent = 0
    while time.monotonic() < deadline:
        path = run / "verified.json"
        if path.is_file():
            value = read(path)
            require(value["review_job_id"] == pending["review"] and value["passed"] is True
                    and value["plan"] == pin(run / "plan.json"), "original review job result")
            print(path)
            return
        rows = subprocess.check_output(["squeue", "--noheader", "--jobs=" + ",".join(pending.values()),
                                        "--format=%T"], text=True).splitlines()
        absent = 0 if rows else absent + 1
        require(absent < 3, "the submitted jobs ended without a verified result; see " + str(run / "logs"))
        time.sleep(10)
    raise TimeoutError("Slurm workflows are still unsettled; see " + str(run / "submission/jobs.json"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    stage = cli.add_parser("prepare")
    stage.add_argument("run", type=Path)
    stage.add_argument("suite", choices=("canary", "mesh", "mesh-calibration", "indexed-geometry",
                                         "field-operators", "inter-node", "hybrid", "gravity", "analysis"))
    check = cli.add_parser("check")
    check.add_argument("run", type=Path)
    start = cli.add_parser("submit")
    start.add_argument("run", type=Path)
    start.add_argument("--partition", required=True)
    start.add_argument("--node")
    start.add_argument("--peer-node", help="second Slurm node for the inter-node campaign")
    start.add_argument("--account")
    start.add_argument("--mpi")
    start.add_argument("--mpi-prefix", type=Path)
    start.add_argument("--rust-bin", type=Path)
    start.add_argument("--build-from", type=Path)
    invoke = cli.add_parser("worker")
    invoke.add_argument("run", type=Path)
    invoke.add_argument("stage", choices=("build", "case", "review"))
    invoke.add_argument("index", type=int, nargs="?")
    observe = cli.add_parser("wait")
    observe.add_argument("run", type=Path)
    observe.add_argument("--minutes", type=int, default=180)
    args = parser.parse_args()
    if args.action == "prepare":
        prepare(args.run.resolve(), args.suite)
    elif args.action == "check":
        plan = load(args.run)
        check_source(args.run, plan)
        print(plan["source"], plan["suite"], len(plan["tasks"]), "cases", len(plan["groups"]), "arrays")
    elif args.action == "submit":
        submit(args)
    elif args.action == "worker":
        worker(args.run.resolve(), args.stage, args.index)
    else:
        wait(args.run.resolve(), args.minutes)


if __name__ == "__main__":
    main()
