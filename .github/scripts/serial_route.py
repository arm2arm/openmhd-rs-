"""Select the docs route only with an audited tree diff and green main baseline."""

import json
import os
import re
import subprocess
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen


# Positive list: much of docs/ is evidence, including Markdown and figures.
PROSE = {
    b"README.md",
    b"prompt.md",
    b"docs/ARCHITECTURE.md",
    b"docs/CI_SPEEDUP.md",
    b"docs/CODEX_HANDOFF.md",
    b"docs/DEVELOPMENT_STATUS.md",
    b"docs/FAQ.md",
    b"docs/GETTING_STARTED.md",
    b"docs/GUIDE.md",
    b"docs/ISSUE_BACKLOG.md",
    b"docs/MAC_CODEX_SETUP.md",
    b"docs/OVERVIEW.md",
    b"docs/PARALLEL_HPC.md",
    b"docs/README.md",
    b"docs/ROADMAP.md",
    b"docs/architecture/README.md",
}
NAME = rb"[A-Za-z0-9][A-Za-z0-9_-]*"
GUIDE = re.compile(rb"docs/(?:guides|tutorials)/(?:%s/)*%s\.md" % (NAME, NAME))
MOVIE_PAGE = re.compile(rb"docs/(?:galaxy/)?%s[_-]MOVIES?\.md" % NAME)
MEDIA = re.compile(rb"docs/images/(?:%s/)+%s(?:\.(?:jpe?g|mp4|webm)|[-_]poster\.png)" % (NAME, NAME))
# Generated graphics, pinned films and directories with evidence sidecars.
EVIDENCE = {
    b"c03_recovery_20261212", b"coupled_2d", b"geometry3_actual_20261123", b"knowledge_graph",
    b"m1_completion", b"m1_wave_loop", b"m3_parallel", b"m4_pilots_20261212",
    b"mesh_motion", b"mesh_motion_3d_preview", b"nbody_merger_100", b"overview",
    b"stellar-winds", b"vector_potential",
}
SHA = re.compile(r"[0-9a-f]{40}")
RAW_FILE = re.compile(rb":(100644|000000) 100644 ([0-9a-f]{40}) ([0-9a-f]{40}) ([MA])")
# Keep these names in sync with ci.yml so an incomplete run cannot prove a base.
TOOLCHAIN = "Install pinned Rust toolchain"
SHARDS = ("workspace", "potential-programs", "potential-local-steps", "potential-library")
FULL_STEPS = {
    "lint": {
        TOOLCHAIN,
        "Run cargo fmt --check",
        "Run cargo clippy --all-targets --all-features -- -D warnings",
        "Run cargo build --workspace --lib --bins --examples --locked",
        "Run cargo test -p mhd-vector-pot --doc --locked",
    },
    **{f"tests ({name})": {TOOLCHAIN, "Run the selected tests"} for name in SHARDS},
    "archives": {
        "Regenerate published tables from committed rows",
        "Run python3 -m unittest discover -s .github/scripts",
    },
    "replays": {
        "Replay the bitwise checks with their original versions",
        "Reproduce the M5 scientific release tables and recorded decisions",
        "Replay the other archived evidence",
    },
    "check": {"Require every job"},
}
GATES = {
    "Run python3 scripts/check_m0_spec.py",
    "Run python3 scripts/check_reference_packet.py",
    "Run python3 benchmarks/m2/c03/check_freeze.py",
}


def git(*args):
    return subprocess.check_output(
        ["git", "--no-replace-objects", *args], stderr=subprocess.PIPE, timeout=30
    )


def docs_diff(raw):
    # --no-renames represents each rename as a deletion and addition. The
    # deletion forces full checks, including moves across the allowlist.
    fields = raw.split(b"\0")
    if not raw or fields.pop() != b"" or len(fields) % 2:
        return False
    seen = set()
    for metadata, path in zip(fields[::2], fields[1::2]):
        header = RAW_FILE.fullmatch(metadata)
        if not header or path in seen:
            return False
        seen.add(path)
        mode, old, new, status = header.groups()
        if new == b"0" * 40 or old == new:
            return False
        if (mode, old == b"0" * 40, status) not in {(b"100644", False, b"M"), (b"000000", True, b"A")}:
            return False
        if path in PROSE or GUIDE.fullmatch(path) or MOVIE_PAGE.fullmatch(path):
            continue
        if not MEDIA.fullmatch(path) or path.split(b"/")[2] in EVIDENCE:
            return False
    return True


def actions_get(path):
    url = f"https://api.github.com/repos/{os.environ['GITHUB_REPOSITORY']}/actions/{path}"
    request = Request(url, headers={
        "Accept": "application/vnd.github+json",
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
        "X-GitHub-Api-Version": "2022-11-28",
    })
    with urlopen(request, timeout=10) as response:
        return json.load(response)


def green_baseline(base_sha, repository):
    runs = actions_get(
        f"workflows/ci.yml/runs?branch=main&event=push&head_sha={base_sha}"
        "&status=success&per_page=20"
    )["workflow_runs"]
    for run in runs:
        if (
            run["event"] != "push" or run["head_branch"] != "main"
            or run["head_sha"] != base_sha or run["conclusion"] != "success"
            or run["path"] != ".github/workflows/ci.yml"
            or run["head_repository"]["full_name"] != repository
        ):
            continue
        run_id = int(run["id"])
        attempt = int(run["run_attempt"])
        page = actions_get(f"runs/{run_id}/attempts/{attempt}/jobs?per_page=100")
        jobs = page["jobs"]
        if len(jobs) != page["total_count"] or any(
            job["run_id"] != run_id or job["run_attempt"] != attempt or job["head_sha"] != base_sha
            or job["conclusion"] != "success" or any(step["conclusion"] != "success" for step in job["steps"])
            for job in jobs
        ):
            continue
        passed = {job["name"]: {step["name"] for step in job["steps"]} for job in jobs}
        # Before the shared route job these three checks ran in archives.
        gates = passed.get("route", passed.get("archives", set()))
        if (len(passed) == len(jobs) and GATES <= gates
                and all(steps <= passed.get(name, set()) for name, steps in FULL_STEPS.items())):
            return run_id, attempt
    return None


def select_route(event_name, event, repository, merge_sha):
    if event_name != "pull_request":
        return False, "This event always runs the full suite."

    try:
        pr = event["pull_request"]
        base, head = pr["base"], pr["head"]
        base_sha, head_sha = base["sha"], head["sha"]
        if base["ref"] != "main" or base["repo"]["full_name"] != repository:
            return False, "The PR does not target this repository's main branch."
        if not all(SHA.fullmatch(sha) for sha in (merge_sha, base_sha, head_sha)):
            return False, "The merge, base, or head SHA could not be verified."
        if git("rev-parse", "HEAD").decode().strip() != merge_sha:
            return False, "The checkout is not the event's merge commit."
        if git("show", "-s", "--format=%P", merge_sha).decode().split() != [base_sha, head_sha]:
            return False, "The checkout does not have the event's base and head as parents."
        raw = git(
            "diff", "--raw", "-z", "--no-abbrev", "--no-renames", "--no-ext-diff", "--no-textconv",
            "--ignore-submodules=none", base_sha, merge_sha, "--",
        )
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        return False, "The PR merge diff could not be verified."

    if not docs_diff(raw):
        return False, "The merge diff is empty or contains changes outside the audited docs and media set."
    try:
        baseline = green_baseline(base_sha, repository)
    except (HTTPException, OSError, ValueError, TypeError, KeyError):
        return False, "The main branch Actions baseline could not be verified."
    if baseline is None:
        return False, "The exact base SHA has no verified full check on a main push."
    run_id, attempt = baseline
    return True, (
        f"The merge changes audited docs and media only. The full check passed at `{base_sha}` "
        f"in [main push run {run_id}, attempt {attempt}](https://github.com/{repository}/actions/runs/{run_id}/attempts/{attempt})."
    )


def main():
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        docs_only, reason = select_route(
            os.environ["GITHUB_EVENT_NAME"], event, os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
        )
    except Exception as error:
        # Malformed event/API data and unexpected errors must never opt us out.
        docs_only, reason = False, f"Could not select the documentation route ({type(error).__name__})."
    summary = f"### Serial check: {'documentation' if docs_only else 'full'}\n\n{reason}\n"
    print(summary)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as output:
        output.write(summary)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        output.write(f"docs_only={str(docs_only).lower()}\n")


if __name__ == "__main__":
    main()
