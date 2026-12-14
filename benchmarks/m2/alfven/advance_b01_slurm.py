"""Release one next Slurm window after all three frames pass independent review."""
import argparse
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import re
import shutil
import subprocess
import tarfile

from checkpoint_pair_data import file_pin
from evolution_inputs import (RESOLVED_LIMITERS_CHECKPOINT_MODE, RESOLVED_RESUME_PARENTS, RESOLVED_WINDOW_MODES,
                              ROUNDED_CHART, ROUNDED_CHART_FIRST_WINDOW, require, sha)
from oblique_wave import END
from review_b01_period import WAVES, review_frame
from review_boost import checkpoint_workflow_id, deforming_pair
from review_checkpoint_window import checkpoint_parent
from slurm_b01_window import STRONG_BOOST_REVIEW, SUPPORT_REVIEW_READERS, read, review_worker_count, write


def closed_frame(previous, label, job):
    return closed_case(previous / "cases" / label, job)


def closed_case(stage, job):
    inputs = stage / "inputs"
    output = stage / "runs" / job
    workflow = checkpoint_workflow_id("slurm/" + job)
    submission = read(stage / "submit.json")
    intent = stage / "submit-intent.json"
    manifest = stage / "inputs.sha256"
    require(submission["job_id"] == job and submission["returncode"] == 0
            and submission["intent"] == file_pin(intent) and read(intent)["inputs"] == file_pin(manifest)
            and (output / "job.id").read_text().strip() == job, "original B01 allocation")
    declared = {line.split("  ", 1)[1] for line in manifest.read_text().splitlines()}
    require(declared == {"window.sbatch", *(f"inputs/{path.name}" for path in inputs.iterdir()
                                          if path.is_file() and not path.is_symlink())}
            and all(path.is_file() and not path.is_symlink() for path in inputs.iterdir()),
            "closed B01 allocation inputs")
    subprocess.run(["sha256sum", "--strict", "-c", "inputs.sha256"], cwd=stage,
                   check=True, stdout=subprocess.DEVNULL)
    checked = {}
    for line in (output / "outputs.sha256").read_text().splitlines():
        digest, name = line.split("  ", 1)
        require(Path(name).name == name and name not in checked and re.fullmatch(r"[0-9a-f]{64}", digest),
                "canonical B01 output inventory")
        checked[name] = digest
    for name in ("job.id", "result.json", "checkpoint.json", "checkpoint.bin", "review.json", "verified.json"):
        require(checked[name] == file_pin(output / name)["sha256"], "verified B01 output " + name)
    native = read(output / "result.json")
    capture = read(output / "checkpoint.json")
    review = read(output / "review.json")
    verified = read(output / "verified.json")
    checkpoint = file_pin(output / "checkpoint.bin")
    require(verified["workflow"] == review["workflow"] == native["workflow"] == workflow
            and verified["passed"] is True and review["passed"] is True and capture["complete"] is True
            and native["returncode"] == 0 and native["timed_out"] is False
            and verified["plan"] == file_pin(inputs / "review-plan.json")
            and verified["native"] == file_pin(output / "result.json")
            and verified["capture"] == file_pin(output / "checkpoint.json")
            and verified["review"] == file_pin(output / "review.json")
            and verified["checkpoint"] == capture["checkpoint"] == checkpoint
            and all(review["checkpoint"][key] == value for key, value in checkpoint.items())
            and review["raw_sha256"] == native["stdout_sha256"] == checked["stdout.raw"]
            and native["native_stdout_bytes"] == (output / "stdout.raw").stat().st_size
            and review["case"] == native["case"] == read(inputs / "case.json"), "closed independently reviewed B01 window")
    plan = read(inputs / "review-plan.json")
    parent = None
    if plan["parent"] is not None:
        parent_path = inputs / "parent-review.json"
        require(plan["parent"]["review"] == file_pin(parent_path), "pinned review of the preceding window")
        prior = read(parent_path)
        parent = dict(end=prior["final"]["time"], checkpoint_sha256=prior["checkpoint"]["sha256"],
                      review_sha256=plan["parent"]["review"]["sha256"], snapshot_sha256=prior["snapshot_sha256"],
                      initial_gas=prior["initial_gas"], case=prior["case"])
        if "original_checkpoint" in plan["parent"]:
            original, candidate = inputs / "parent-original.bin", inputs / "parent.bin"
            require(plan["parent"]["original_checkpoint"] == file_pin(original)
                    and plan["parent"]["checkpoint"] == file_pin(candidate), "original and migrated parent inputs")
            _, _, migration = checkpoint_parent(candidate.read_bytes(), prior, review["case"], original.read_bytes())
            require(review.get("parent_migration") == migration, "independently verified migration in the review")
    return stage, output, review, verified, parent


def adopt_exact_rounding(inputs, readers):
    source = Path(__file__).resolve().parent
    change = read(source / "exact_rounding_sources.json")["files"]
    require(set(change) == {"fourier_cell.py", "initial_geometry.py"}, "exact Fourier rounding source pair")
    for name, pins in change.items():
        target = inputs / name
        candidate = source / name
        require(file_pin(target) == readers[name] == pins["previous"]
                and file_pin(candidate) == pins["replacement"], "reviewed original and replacement " + name)
        shutil.copyfile(candidate, target)
        require(file_pin(target) == pins["replacement"], "staged exact rounding source " + name)
        readers[name] = pins["replacement"]


def qualified_integer_moment_reader(root):
    prefix_path = root / "verification.json"
    full_path = root / "full-qualification.json"
    module = root / "initial_geometry.py"
    prefix, full = read(prefix_path), read(full_path)
    original, candidate = prefix["original"], file_pin(module)
    require(prefix["schema"] == "m2c-b01-exact-integer-cell-moments-prefix-v1"
            and full["schema"] == "m2c-b01-exact-integer-cell-moments-full-qualification-v1"
            and full["prefix_trial"] == file_pin(prefix_path)
            and prefix["bounded_pairs_exact"] is True and full["matched_complete_replay"] is True
            and full["replay"]["scientific_bytes_identical"] is True
            and full["reader_controls"]["passed"] == 21 and full["native_rerun"] is False
            and candidate == prefix["candidate"] == full["candidate"] and original != candidate,
            "qualified exact-integer moment reader and original module")
    return dict(previous=original, replacement=candidate, prefix=file_pin(prefix_path), qualification=file_pin(full_path))


def qualified_stdout_packer(root, runner):
    verification = root / "verification.json"
    proof = read(verification)
    sources = root / "sources.tar.gz"
    require(proof["schema"] == "openmhd-newton-matched-compression-evidence-v1"
            and proof["sources"] == file_pin(sources), "qualified lossless capture sources")
    with tarfile.open(sources, "r:gz") as archive:
        selected = json.load(archive.extractfile("selection.json"))
    result = proof["results"]
    level = proof["comparison"]["selected_level"]
    source = runner.read_bytes()
    require(type(level) is int and level == 1 and result["native_rerun"] is False
            and result["raw_scientific_bytes_identical"] is True and result["native"] == selected["native"]
            and [row["level"] for row in result["trials"]] == [9, 3, 1, 1, 3, 9]
            and all(row["raw_sha256"] == selected["raw"] for row in result["trials"])
            and dict(bytes=len(source), sha256=sha(source)) == selected["runner"],
            "exact captured runner and matched lossless compression trials")
    standard = b'gzip.GzipFile(filename="", fileobj=dest, mode="wb", mtime=0)'
    fast = b'gzip.GzipFile(filename="", fileobj=dest, mode="wb", mtime=0, compresslevel=1)'
    require(source.count(standard) == 1, "one native stdout compression setting")
    body = source.replace(standard, fast, 1)
    return body, dict(previous=selected["runner"], replacement=dict(bytes=len(body), sha256=sha(body)),
                      level=level, qualification=file_pin(verification))


def qualified_strong_boost_review(verification, integer_moment_root, reader):
    source = Path(__file__).resolve().parent
    replay = read(verification)
    previous = integer_moment_root / "full-qualification.json"
    reference = read(previous)["replay"]
    module = source / "review_checkpoint_window.py"
    require(file_pin(previous) == reader["qualification"]
            and replay["matched"] is True and replay["native_executed"] is False
            and (replay["workers"], replay["archived_job"], replay["intervals"], replay["snapshots"], replay["cells"])
                == (12, reference["original"], reference["verified_intervals"],
                    reference["verified_snapshots"], reference["cell_averages"])
            and replay["scientific"] == reference["independent_comparison"]
            and replay["checkpoint_reader"] == file_pin(module)
            and replay["candidate"] == reader["replacement"], "the complete matched twelve-worker B01 replay")
    body = module.read_bytes()
    bound = b"1 <= workers <= 12"
    require(body.count(bound) == 1, "one qualified worker bound")
    old = body.replace(bound, b"1 <= workers <= 8", 1)
    return dict(schema=STRONG_BOOST_REVIEW, qualification=file_pin(verification),
                previous_checkpoint_reader=dict(bytes=len(old), sha256=sha(old)),
                checkpoint_reader=replay["checkpoint_reader"], moment_reader=reader["replacement"],
                wrapper=file_pin(source / "slurm_b01_window.py"),
                launcher=file_pin(source / "slurm_b01_window.sbatch"))


def rounded_chart_candidate(root):
    source = (root / "revision.txt").read_text().strip()
    proof = read(root / "migration.json")
    binary = (root / "target/release/examples/m2c-alfven").read_bytes()
    require(re.fullmatch(r"[0-9a-f]{40}", source)
            and all((root / f"{step}.returncode").read_text().strip() == "0"
                    for step in ("format", "clippy", "build", "migration"))
            and proof["schema"] == "m2c-b01-rounded-chart-checkpoint-preflight-v1"
            and proof["passed"] is True and proof["evolved"] is False and proof["binary"] == sha(binary)
            and set(proof["parents"]) == {f"{wave}-{boost}" for wave in WAVES for boost in range(3)},
            "completed rounded-chart build and six verified checkpoint transitions")
    return source, proof, gzip.compress(binary, mtime=0)


def prepare(previous, wave, destination, *, exact_rounding=False, review_workers=None,
            case_directories=None, reuse_vertex_supports=False, rounded_chart=None, reviewer_source=None,
            integer_moment_reader=None, stdout_compression_proof=None, strong_boost_review=None,
            translated_cover_proof=None):
    submitted = read(previous / "submissions.json")
    require(submitted["plan"] == file_pin(previous / "prepared.json"), "original prepared B01 window")
    jobs = submitted["jobs"]
    labels = [f"{wave}-{boost}" for boost in range(3)]
    if case_directories is None:
        frames = [closed_frame(previous, label, jobs[label]) for label in labels]
    else:
        prepared = read(previous / "prepared.json")
        require(set(case_directories) == set(labels)
                and all(file_pin(case_directories[label] / "inputs.sha256") == prepared["cases"][label]
                        for label in labels), "external case directories match the prepared window")
        frames = [closed_case(case_directories[label], jobs[label]) for label in labels]
    window = frames[0][2]["case"]["window"]
    reports = [frame[2] for frame in frames]
    parent_mode = reports[0]["case"]["args"][0]
    first_mode = RESOLVED_RESUME_PARENTS.get(parent_mode, parent_mode)
    require(first_mode in RESOLVED_WINDOW_MODES, "registered resolved B01 limiter profile")
    require(len({jobs[label] for label in labels}) == 3, "three distinct native B01 jobs")
    for boost, (_, _, report, verified, parent) in enumerate(frames):
        review_frame(report, verified["review"], wave, boost, window, parent, first_mode)
    comparisons = [deforming_pair(reports[0], reports[boost]) for boost in (1, 2)]
    end = reports[0]["final"]["time"]
    passed = all(pair["passed"] is True for pair in comparisons)
    cover = None
    if passed and end != END:
        plans = [read(frame[0] / "inputs/review-plan.json") for frame in frames]
        if translated_cover_proof is not None or any("translated_cover" in plan for plan in plans):
            from adopt_translated_cover import select_cover

            require(not exact_rounding and not reuse_vertex_supports
                    and all(option is None for option in (review_workers, rounded_chart, reviewer_source,
                                                         integer_moment_reader, stdout_compression_proof,
                                                         strong_boost_review)),
                    "translate the cover separately from other B01 changes")
            cover = select_cover(translated_cover_proof, frames, plans, wave, window)
    if rounded_chart is not None:
        require(re.fullmatch(r"[0-9a-f]{40}", reviewer_source or "")
                and first_mode == RESOLVED_LIMITERS_CHECKPOINT_MODE and window == ROUNDED_CHART_FIRST_WINDOW - 1
                and review_workers in (4, 8) and reuse_vertex_supports,
                "rounded chart starts from the reviewed limiter window with the qualified independent workers")
        candidate_source, migration, program = rounded_chart_candidate(rounded_chart)
    reader = None
    reader_name = "initial_geometry.py"
    if integer_moment_reader is not None and passed and end != END:
        require(rounded_chart is None and not exact_rounding and review_workers is None
                and not reuse_vertex_supports and window >= ROUNDED_CHART_FIRST_WINDOW
                and first_mode == RESOLVED_LIMITERS_CHECKPOINT_MODE,
                "separate reader change at a completed rounded-chart window")
        reader = qualified_integer_moment_reader(integer_moment_reader)
        for old, _, report, _, _ in frames:
            inputs = old / "inputs"
            plan = read(inputs / "review-plan.json")
            require(report["case"]["periodic_chart"] == ROUNDED_CHART and plan["reuse_vertex_supports"] is True
                    and plan["readers"][reader_name] == file_pin(inputs / reader_name) == reader["previous"],
                    "same reviewed prior cell-moment reader in each frame")
    packer = None
    if stdout_compression_proof is not None and passed and end != END:
        require(rounded_chart is None and window >= ROUNDED_CHART_FIRST_WINDOW
                and first_mode == RESOLVED_LIMITERS_CHECKPOINT_MODE, "lossless capture on the rounded B01 continuation")
        runner_bytes, packer = qualified_stdout_packer(stdout_compression_proof, frames[0][0] / "inputs/run.py")
        for old, _, report, _, _ in frames:
            inputs = old / "inputs"
            plan = read(inputs / "review-plan.json")
            require(report["case"]["periodic_chart"] == ROUNDED_CHART
                    and report["case"]["runner"] == packer["previous"]["sha256"]
                    and plan["readers"]["run.py"] == file_pin(inputs / "run.py") == packer["previous"],
                    "the same verified capture runner in all three frames")
    strong = None
    if strong_boost_review is not None and passed and end != END:
        require(reader is not None, "twelve-worker review requires the qualified integer moment reader")
        strong = qualified_strong_boost_review(strong_boost_review, integer_moment_reader, reader)
        for old, _, _, _, _ in frames:
            inputs = old / "inputs"
            plan = read(inputs / "review-plan.json")
            name = "review_checkpoint_window.py"
            require(plan["workers"] == 8
                    and plan["readers"][name] == file_pin(inputs / name) == strong["previous_checkpoint_reader"],
                    "same reviewed eight-worker checkpoint reader in each frame")
    destination.mkdir(parents=True)
    origins = {label: frame[3] for label, frame in zip(labels, frames)}
    decision = dict(wave=wave, window=window, end=end, inputs=origins, pairs=comparisons,
                    passed=passed, complete=end == END)
    if rounded_chart is not None:
        decision["migration"] = file_pin(rounded_chart / "migration.json")
    if reader is not None:
        decision["integer_moment_reader"] = reader
    if packer is not None:
        decision["stdout_packer"] = packer
    if strong is not None:
        decision["strong_boost_review"] = strong
    if cover is not None:
        decision["translated_cover"] = cover.receipt
    write(destination / "parent-window.json", decision)
    if not passed or end == END:
        return decision

    cases = {}
    for label, (old, output, report, verified, _), old_plan in zip(labels, frames, plans):
        case = dict(report["case"], parent_sha256=verified["checkpoint"]["sha256"], window=window+1)
        boost = case["boost"]
        case["args"] = [RESOLVED_WINDOW_MODES[first_mode], wave, "catalog.txt", "4", "128", "8",
                        str(boost), "parent.bin", "checkpoint.bin"]
        stage = destination / "cases" / label
        inputs = stage / "inputs"
        inputs.mkdir(parents=True)
        (stage / "runs").mkdir()
        for path in (old / "inputs").iterdir():
            if path.name not in {"case.json", "review-plan.json", "preflight.json", "parent.bin", "parent-original.bin",
                                 "parent-review.json"}:
                shutil.copyfile(path, inputs / path.name)
        shutil.copyfile(old / "window.sbatch", stage / "window.sbatch")
        shutil.copyfile(output / "review.json", inputs / "parent-review.json")
        parent = dict(checkpoint=verified["checkpoint"], review=verified["review"])
        parent_file = inputs / "parent.bin"
        plan = dict(old_plan, parent=parent)
        if rounded_chart is None:
            shutil.copyfile(output / "checkpoint.bin", parent_file)
        else:
            row = migration["parents"][label]
            body = rounded_chart / "parents" / label / "candidate.bin"
            require(row["old_checkpoint"] == verified["checkpoint"] and row["new_checkpoint"] == file_pin(body)
                    and row["prior_review"] == verified["review"]["sha256"], "verified transition for this exact frame")
            shutil.copyfile(output / "checkpoint.bin", inputs / "parent-original.bin")
            shutil.copyfile(body, parent_file)
            parent.update(original_checkpoint=parent["checkpoint"], checkpoint=file_pin(parent_file))
            case.update(binary=migration["binary"], source=candidate_source, parent_sha256=parent["checkpoint"]["sha256"],
                        periodic_chart=ROUNDED_CHART, build="newton-rounded-chart-" + candidate_source[:10],
                        reviewer=reviewer_source)
            require((inputs / "program.gz").is_file(), "original program in the copied staging directory")
            (inputs / "program.gz").write_bytes(program)
            plan.update(program_gzip=file_pin(inputs / "program.gz"), reviewer_source=reviewer_source)
        if reader is not None:
            shutil.copyfile(integer_moment_reader / reader_name, inputs / reader_name)
            require(file_pin(inputs / reader_name) == reader["replacement"], "same qualified reader staged")
            plan["readers"][reader_name] = reader["replacement"]
            plan["integer_moment_reader"] = reader
            case["integer_moment_qualification"] = reader["qualification"]["sha256"]
        if packer is not None:
            (inputs / "run.py").write_bytes(runner_bytes)
            require(file_pin(inputs / "run.py") == packer["replacement"], "same qualified capture runner staged")
            plan["readers"]["run.py"] = packer["replacement"]
            plan["stdout_packer"] = packer
            case["runner"] = packer["replacement"]["sha256"]
        write(inputs / "case.json", case)
        plan["case"] = file_pin(inputs / "case.json")
        if exact_rounding:
            adopt_exact_rounding(inputs, plan["readers"])
        reader_updates = set()
        source = Path(__file__).resolve().parent
        if review_workers is not None:
            require(type(review_workers) is int and review_workers in (4, 8), "registered B01 review workers")
            reader_updates.update(("jitter_reference.py", "review_checkpoint_window.py", "slurm_b01_window.py"))
            shutil.copyfile(source / "slurm_b01_window.sbatch", stage / "window.sbatch")
            plan["workers"] = review_workers
        if reuse_vertex_supports:
            reader_updates.update(SUPPORT_REVIEW_READERS)
            plan["reuse_vertex_supports"] = True
        if rounded_chart is not None:
            reader_updates.add("evolution_inputs.py")
        if strong is not None:
            reader_updates.update(("review_checkpoint_window.py", "slurm_b01_window.py"))
            shutil.copyfile(source / "slurm_b01_window.sbatch", stage / "window.sbatch")
            require(file_pin(stage / "window.sbatch") == strong["launcher"], "qualified B01 worker launcher")
            plan["workers"] = 12 if boost == 2 else 8
            plan["strong_boost_review"] = strong
        for name in sorted(reader_updates):
            shutil.copyfile(source / name, inputs / name)
            plan["readers"][name] = file_pin(inputs / name)
        if cover is not None:
            cover.stage(inputs, plan)
        write(inputs / "review-plan.json", plan)
        checked = subprocess.run(["python3", "-B", "slurm_b01_window.py", "--preflight"],
                                 cwd=inputs, check=True, capture_output=True, text=True)
        (inputs / "preflight.json").write_text(checked.stdout)
        require(read(inputs / "preflight.json")["plan"] == file_pin(inputs / "review-plan.json")
                and read(inputs / "preflight.json")["native_executed"] is False, "checked resumed input and reviewed parent")
        paths = sorted(path for path in stage.rglob("*") if path.is_file())
        with (stage / "inputs.sha256").open("x") as stream:
            for path in paths:
                stream.write(f"{file_pin(path)['sha256']}  {path.relative_to(stage)}\n")
        cases[label] = file_pin(stage / "inputs.sha256")
    write(destination / "prepared.json", dict(wave=wave, window=window+1,
                                              parent=file_pin(destination / "parent-window.json"), cases=cases))
    return decision


def submit(destination, *, node="nnew001"):
    proof = read(destination / "prepared.json")
    require(proof["parent"] == file_pin(destination / "parent-window.json"), "original passing window comparison")
    jobs = {}
    for name, manifest in proof["cases"].items():
        stage = destination / "cases" / name
        require(file_pin(stage / "inputs.sha256") == manifest and not (stage / "submit-intent.json").exists(),
                "fresh verified continuation")
        subprocess.run(["sha256sum", "--strict", "-c", "inputs.sha256"], cwd=stage,
                       check=True, stdout=subprocess.DEVNULL)
        case = read(stage / "inputs/case.json")
        label = f"openmhd-m2c-b01-{name}-w{proof['window']}-{case['source'][:7]}"
        out = subprocess.run(["squeue", "--noheader", f"--name={label}", "--format=%i"],
                             check=True, capture_output=True, text=True)
        require(not out.stdout.strip(), "one allocation per next B01 frame")
        stage = stage.resolve()
        plan = read(stage / "inputs/review-plan.json")
        workers = review_worker_count(plan, case)
        if "strong_boost_review" in plan:
            require(file_pin(stage / "window.sbatch") == plan["strong_boost_review"]["launcher"],
                    "qualified B01 worker launcher")
        memory = "24G" if workers == 12 else "16G"
        command = ["sbatch", "--parsable", "--nodes=1", "--ntasks=1", "--partition=pilot",
                   f"--cpus-per-task={workers}", f"--mem={memory}", "--time=6:00:00", f"--job-name={label}",
                   f"--chdir={stage}", f"--output={stage / 'slurm-%j.out'}", f"--error={stage / 'slurm-%j.err'}"]
        if node is not None:
            command.append(f"--nodelist={node}")
        if workers >= 8:
            command.append("--threads-per-core=1")
        command.extend((str(stage / "window.sbatch"), str(stage)))
        intent = stage / "submit-intent.json"
        write(intent, dict(args=command, inputs=manifest, utc=datetime.now(timezone.utc).isoformat()))
        result = subprocess.run(command, cwd=stage, capture_output=True, text=True)
        job = result.stdout.strip().split(";", 1)[0]
        acknowledged = result.returncode == 0 and re.fullmatch(r"[1-9][0-9]*", job) is not None
        write(stage / "submit.json", dict(intent=file_pin(intent), returncode=result.returncode, stdout=result.stdout,
                                          stderr=result.stderr, job_id=job if acknowledged else None))
        require(acknowledged and job not in jobs.values(), "uncertain or duplicate continuation submission")
        jobs[name] = job
    write(destination / "submissions.json", dict(plan=file_pin(destination / "prepared.json"), jobs=jobs,
                                                utc=datetime.now(timezone.utc).isoformat()))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("previous", type=Path)
    parser.add_argument("wave", choices=WAVES)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--exact-rounding", action="store_true")
    parser.add_argument("--review-workers", type=int, choices=(4, 8))
    parser.add_argument("--reuse-vertex-supports", action="store_true")
    parser.add_argument("--integer-moment-reader", type=Path)
    parser.add_argument("--stdout-compression-proof", type=Path)
    parser.add_argument("--strong-boost-review", type=Path)
    parser.add_argument("--translated-cover-proof", type=Path,
                        help="adopt the qualified translated search once after a reviewed B01 window")
    args = parser.parse_args()
    decision = prepare(args.previous.resolve(), args.wave, args.destination.resolve(),
                       exact_rounding=args.exact_rounding, review_workers=args.review_workers,
                       reuse_vertex_supports=args.reuse_vertex_supports, integer_moment_reader=args.integer_moment_reader,
                       stdout_compression_proof=args.stdout_compression_proof, strong_boost_review=args.strong_boost_review,
                       translated_cover_proof=args.translated_cover_proof)
    if not decision["passed"]:
        return 1
    if not decision["complete"]:
        submit(args.destination.resolve())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
