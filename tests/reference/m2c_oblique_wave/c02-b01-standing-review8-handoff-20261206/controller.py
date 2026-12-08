"""Continue the strict B01 standing chain with eight independent reviewer workers."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys

from advance_b01_slurm import closed_case, prepare
from evolution_inputs import RESOLVED_LIMITERS_CHECKPOINT_MODE, RESOLVED_LIMITERS_RESUME_MODE
from oblique_wave import END
from recovery_support import checked_members, inactive, observed, pin, queue, read, release, require, submit, write

SOURCE = "2e09bd5504d8521c7f0f2134516a3ca90de949fa"
BINARY = "2f128c8e82e20cbf88b63c7695e37e3282e5bdfe1cc5aa0eea0d060a02ed4df7"
CATALOG = "f31243c3888da60ca66d3b401da2bedde8a444bd6b4cab7d0c1cdf1068e4ffc3"
ALLOCATIONS = {"standing": (8, (None, None, None))}
WAVE = "standing"
root, history = (Path(arg).resolve(strict=True) for arg in sys.argv[1:3])
checked_members(root, "stage.sha256")
require(pin(history / "controller.sha256") == {"bytes": 5923,
        "sha256": "219730173c37816a03dfaea99bc5a2205284b506571636b99695ca3244064085"},
        "the exact verified standing-wave reviewer history")
checked_members(history, "controller.sha256")


def labels(wave):
    return [f"{wave}-{boost}" for boost in range(3)]



def case_selection(case, wave, window, boost):
    mode=RESOLVED_LIMITERS_CHECKPOINT_MODE if window==1 else RESOLVED_LIMITERS_RESUME_MODE
    require((case["source"],case["binary"],case["catalog_sha256"],case["wave"],case["window"],case["boost"],
             case["n"],case["mesh"],case["motion"],case["threads"],case["cap_count"],case["event_level"],
             case["args"][0])==(SOURCE,BINARY,CATALOG,wave,window,boost,8,"regular","deforming",4,128,8,mode),
            "unchanged registered common binary, catalogue, limiter, mesh motion, clock and boost")
    return case



def check_prepared(directory, wave, window, *, review_workers=8):
    prepared=read(directory/"prepared.json")
    require((prepared["wave"],prepared["window"])==(wave,window)
            and prepared["parent"]==pin(directory/"parent-window.json")
            and set(prepared["cases"])==set(labels(wave)), "same checked prepared window")
    for boost,label in enumerate(labels(wave)):
        case=directory/"cases"/label
        inputs=case/"inputs"
        case_selection(read(inputs/"case.json"),wave,window,boost)
        checked_members(case,"inputs.sha256")
        plan=read(inputs/"review-plan.json")
        preflight=read(inputs/"preflight.json")
        require(plan["workers"]==review_workers and plan["case"]==pin(inputs/"case.json")
                and preflight["plan"]==pin(inputs/"review-plan.json") and preflight["native_executed"] is False
                and pin(case/"inputs.sha256")==prepared["cases"][label], "preflighted matching case and affinity")
    return prepared



def release_window(directory, wave, window):
    prepared=check_prepared(directory,wave,window)
    names={label:f"openmhd-m2c-b01-{label}-w{window}-2e09bd5" for label in labels(wave)}
    gate_name=f"openmhd-m2c-b01-{wave}-w{window}-2e09bd5-review"
    inactive(queue(),set(),set(names.values())|{gate_name})
    receipts=directory/"receipts"
    receipts.mkdir()
    workers,nodes=ALLOCATIONS[wave]
    jobs={}
    for label,node in zip(labels(wave),nodes):
        case=directory/"cases"/label
        launcher=case/"window.sbatch"
        name=names[label]
        job=submit(receipts,case,name,launcher,[case],workers,16,"06:00:00",node=node,
                   threads_per_core=1)
        stored=receipts/f"{name}.stored.sbatch"
        subprocess.run(["scontrol","write","batch_script",job,str(stored)],stdout=subprocess.PIPE,check=True)
        require(pin(stored)==pin(launcher),"exact held native launcher")
        intent=case/"submit-intent.json"
        write(intent,dict(args=read(receipts/f"{name}.intent.json")["arguments"],inputs=prepared["cases"][label]))
        start=read(receipts/f"{name}.submit.json")
        write(case/"submit.json",dict(intent=pin(intent),job_id=job,returncode=start["returncode"],
                                    stdout=start["stdout"],stderr=start["stderr"]))
        jobs[label]=job
    window_path=directory/"submissions.json"
    write(window_path,dict(plan=pin(directory/"prepared.json"),jobs=jobs))
    comparison=directory/"comparison"
    comparison.mkdir()
    gate=submit(receipts,comparison,gate_name,root/"compare.sbatch",[root,history,wave,window],
                1,4,"00:30:00",list(jobs.values()),node=None)
    stored=receipts/"gate.stored.sbatch"
    subprocess.run(["scontrol","write","batch_script",gate,str(stored)],stdout=subprocess.PIPE,check=True)
    require(pin(stored)==pin(root/"compare.sbatch"),"held gate uses the same pinned launcher")
    dispatch=dict(gate=gate,window=window,jobs=jobs,submission=pin(window_path))
    write(directory/"dispatch.json",dispatch)
    release(receipts, {**{names[label]: jobs[label] for label in reversed(labels(wave))}, gate_name: gate})
    print(wave,window,dispatch,flush=True)
    return dispatch


def selected():
    choice = read(root / "selection.json")
    original = Path(choice["previous_root"]).resolve(strict=True)
    require(choice["wave"] == WAVE and choice["last_original_window"] == 7
            and choice["old_gate"] == "952" and choice["next_workers"] == 8,
            "the exact standing window-seven handoff")
    checked_members(original, "stage.sha256")
    return choice, original


def recorded_old_gate(choice, original, *, held):
    window = choice["last_original_window"]
    previous = original / WAVE / f"window{window}"
    ticket = read(previous / "dispatch.json")
    submissions = read(previous / "submissions.json")
    require(ticket["gate"] == choice["old_gate"] and ticket["window"] == window
            and ticket["jobs"] == {"standing-0": "949", "standing-1": "950", "standing-2": "951"}
            and ticket["submission"] == pin(previous / "submissions.json")
            and submissions["jobs"] == ticket["jobs"] and submissions["plan"] == pin(previous / "prepared.json"),
            "the original completed-or-live native frame identities")
    state = observed(ticket["gate"])
    require(state["JobId"] == ticket["gate"]
            and state["JobName"] == f"openmhd-m2c-b01-{WAVE}-w{window}-2e09bd5-review"
            and state["WorkDir"] == str(previous / "comparison")
            and state["Command"] == str(original / "compare.sbatch")
            and state["JobState"] == "PENDING" and state["ExitCode"] == "0:0"
            and state["Requeue"] == "0" and state["Restarts"] == "0",
            "the original gate has never started")
    require((state["Priority"] == "0") == held, "the expected original gate hold")
    require(not (original / WAVE / f"window{window+1}").exists(),
            "the original chain has no prepared or released next window")
    return previous, ticket, state


def rehearsal():
    choice, original = selected()
    previous, ticket, old = recorded_old_gate(choice, original, held=False)
    check_prepared(previous, WAVE, 7, review_workers=4)
    completed = original / WAVE / "window6"
    check_prepared(completed, WAVE, 6, review_workers=4)
    shadow = root / "rehearsal"
    decision = prepare(completed, WAVE, shadow, review_workers=8)
    require(read(shadow / "parent-window.json") == read(previous / "parent-window.json")
            and decision["passed"] and not decision["complete"],
            "the new reviewer preparation reproduces the original accepted comparison")
    manifest = check_prepared(shadow, WAVE, 7)
    receipts = {}
    changeable = {"inputs/review-plan.json", "inputs/preflight.json"}
    for label in labels(WAVE):
        a = previous / "cases" / label
        b = shadow / "cases" / label
        before, after = checked_members(a, "inputs.sha256"), checked_members(b, "inputs.sha256")
        changes = {name.as_posix() for name, digest in after.items() if before[name] != digest}
        require(set(before) == set(after) and changes == changeable, "only the reviewer and its receipts changed")
        base = read(a / "inputs/review-plan.json")
        candidate = read(b / "inputs/review-plan.json")
        require(base["workers"] == 4 and candidate["workers"] == 8
                and all(candidate[key] == value for key, value in base.items() if key not in {"readers","workers"}),
                "both plans retain the exact executable, starting checkpoint and science inputs")
        receipts[label] = dict(original=pin(a / "inputs.sha256"), candidate=manifest["cases"][label],
                               changed=sorted(changes), preflight=pin(b / "inputs/preflight.json"))
    write(root / "rehearsal.json", dict(
        original_gate=old["JobId"], old_dispatch=pin(previous / "dispatch.json"),
        matched_parent=pin(shadow / "parent-window.json"), frames=receipts,
        original_workers=4, review_workers=8, native_threads=4, native_executed=False))


def handoff():
    choice, original = selected()
    previous, ticket, old = recorded_old_gate(choice, original, held=False)
    proof = read(root / "rehearsal.json")
    require(proof["old_dispatch"] == pin(previous / "dispatch.json") and proof["original_gate"] == ticket["gate"]
            and set(proof["frames"]) == set(labels(WAVE)) and proof["review_workers"] == 8,
            "the successful rehearsal for these exact inputs")
    check_prepared(previous, WAVE, 7, review_workers=4)
    pending = tuple(re.findall(r"afterok:([0-9]+)\(unfulfilled\)", old["Dependency"]))
    require(pending and set(pending) <= set(ticket["jobs"].values()), "one or more original frames still gate release")
    for label, job in ticket["jobs"].items():
        if job not in pending:
            closed_case(previous / "cases" / label, job)
    name = "openmhd-m2c-b01-standing-w7-2e09bd5-review8-handoff"
    inactive(queue(), set(), {name, *(f"openmhd-m2c-b01-{label}-w8-2e09bd5" for label in labels(WAVE))})
    receipts = root / "migration-receipts"
    receipts.mkdir()
    comparison = root / "window7-comparison"
    comparison.mkdir()
    launcher = root / "compare.sbatch"
    job = submit(receipts, comparison, name, launcher, [root, history, 7], 1, 4, "00:30:00", pending, node=None)
    stored = receipts / "handoff.stored.sbatch"
    subprocess.run(["scontrol", "write", "batch_script", job, str(stored)],
                   stdout=subprocess.PIPE, check=True)
    require(pin(stored) == pin(launcher), "the original held source-specific replacement gate")
    write(root / "handoff.json", dict(rehearsal=pin(root / "rehearsal.json"),
          selection=pin(root / "selection.json"), old_root=str(original), stage=pin(root / "stage.sha256"),
          old_dispatch=pin(previous / "dispatch.json"), old_gate=ticket["gate"],
          new_gate=job, waits=pending, original_jobs=ticket["jobs"]))
    _, _, before = recorded_old_gate(choice, original, held=False)
    write(receipts / "old-before-hold.json", before)
    command = ["scontrol", "hold", ticket["gate"]]
    write(receipts / "hold.intent.json", dict(arguments=command))
    outcome = subprocess.run(command, capture_output=True, text=True)
    write(receipts / "hold.receipt.json", dict(returncode=outcome.returncode,
          stdout=outcome.stdout, stderr=outcome.stderr))
    require(outcome.returncode == 0, "holding the exact unstarted predecessor gate was acknowledged")
    _, _, after = recorded_old_gate(choice, original, held=True)
    write(receipts / "old-held.json", after)
    release(receipts, {name:job})
    print(json.dumps(dict(old_gate=ticket["gate"], new_gate=job, waits=pending)), flush=True)


def advance(window):
    wave = WAVE
    handoff_proof = read(root / "handoff.json")
    current = os.environ["SLURM_JOB_ID"]
    require(len(os.sched_getaffinity(0)) == int(os.environ["SLURM_CPUS_PER_TASK"]) == 1
            and handoff_proof["stage"] == pin(root / "stage.sha256"),
            "the exact staged independent gate")
    if window == 7:
        choice, original = selected()
        previous, initial, _ = recorded_old_gate(choice, original, held=True)
        require(current == handoff_proof["new_gate"] and initial["jobs"] == handoff_proof["original_jobs"]
                and initial["gate"] == handoff_proof["old_gate"]
                and handoff_proof["old_dispatch"] == pin(previous / "dispatch.json"),
                "the replacement gate joins the unchanged original frames")
        previous_workers = 4
        comparison = root / "window7-comparison"
    else:
        previous = root / wave / f"window{window}"
        initial = read(previous / "dispatch.json")
        require(initial["gate"] == current and initial["window"] == window
                and initial["submission"] == pin(previous / "submissions.json")
                and initial["jobs"] == read(previous / "submissions.json")["jobs"],
                "the checked source-specific native triplet")
        previous_workers = 8
        comparison = previous / "comparison"
    check_prepared(previous, wave, window, review_workers=previous_workers)
    following = root / wave / f"window{window+1}"
    decision = prepare(previous, wave, following, review_workers=8)
    require(decision["window"] == window and 0 < decision["end"] <= END, "the next single checked checkpoint boundary")
    write(comparison / "verified-period-step.json", dict(
        next_decision=pin(following / "parent-window.json"), passed=decision["passed"], end=decision["end"],
        period_complete=decision["complete"], native_jobs=initial["jobs"], gate=current))
    require(decision["passed"] is True, "both registered boost comparisons before continuation")
    if window == 7:
        recorded_old_gate(choice, original, held=True)
    if decision["complete"]:
        write(root / wave / "period-end.json", dict(time=END,last_window=window,
              comparison=pin(comparison / "verified-period-step.json"), history=pin(root / "handoff.json")))
    else:
        release_window(following, wave, window+1)


if __name__ == "__main__":
    action = sys.argv[3]
    if action == "rehearse":
        rehearsal()
    elif action == "handoff":
        handoff()
    elif action == "advance":
        advance(int(sys.argv[4]))
    else:
        raise ValueError(f"unrecognized controller action {action}")
