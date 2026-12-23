"""Select the docs route only with an audited tree diff and green main baseline."""

import json
import os
import re
import subprocess
from http.client import HTTPException
from pathlib import Path
from urllib.request import Request, urlopen


PROSE = {
    b"README.md",
    b"prompt.md",
    b"docs/CI_SPEEDUP.md",
    b"docs/galaxy/ROTATING_VORONOI_DISK_MOVIES.md",
}
MEDIA = re.compile(rb"docs/images/rotating_voronoi_disk/[a-z0-9][a-z0-9-]*\.(jpg|mp4)")
SHA = re.compile(r"[0-9a-f]{40}")
RAW_FILE = re.compile(rb"(:(?:100644|000000)) 100644 [0-9a-f]{40} [0-9a-f]{40} ([MA])")
# Keep these names in sync with ci.yml so a skipped Rust step cannot prove a base.
TOOLCHAIN = "Install pinned Rust toolchain"
SHARDS = ("workspace", "potential-programs", "potential-local-steps", "potential-library")
RUST_STEPS = {
    "lint": {
        TOOLCHAIN,
        "Run cargo fmt --check",
        "Run cargo clippy --all-targets --all-features -- -D warnings",
        "Run cargo build --workspace --lib --bins --examples --locked",
        "Run cargo test -p mhd-vector-pot --doc --locked",
    },
    **{f"tests ({name})": {TOOLCHAIN, "Run the selected tests"} for name in SHARDS},
    "archives": set(),
    "replays": set(),
    "check": {"Require every job"},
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
    for metadata, path in zip(fields[::2], fields[1::2]):
        header = RAW_FILE.fullmatch(metadata)
        if not header or header.groups() not in {(b":100644", b"M"), (b":000000", b"A")}:
            return False
        if path not in PROSE and not MEDIA.fullmatch(path):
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
        jobs = actions_get(f"runs/{run_id}/attempts/{attempt}/jobs?per_page=100")["jobs"]
        passed = {
            job["name"]: {step["name"] for step in job["steps"] if step["conclusion"] == "success"}
            for job in jobs if job["conclusion"] == "success"
        }
        if all(name in passed and steps <= passed[name] for name, steps in RUST_STEPS.items()):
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
        return False, "The exact base SHA has no verified full Rust check on a main push."
    run_id, attempt = baseline
    return True, (
        f"The merge changes audited docs and media only. The full Rust check passed at `{base_sha}` "
        f"in [main push run {run_id}, attempt {attempt}](https://github.com/{repository}/actions/runs/{run_id}/attempts/{attempt})."
    )


def main():
    try:
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        docs_only, reason = select_route(
            os.environ["GITHUB_EVENT_NAME"], event, os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_SHA"]
        )
    except (OSError, ValueError, KeyError):
        docs_only, reason = False, "The Actions event could not be read."
    summary = f"### Serial check: {'documentation' if docs_only else 'full'}\n\n{reason}\n"
    print(summary)
    with Path(os.environ["GITHUB_STEP_SUMMARY"]).open("a") as output:
        output.write(summary)
    with Path(os.environ["GITHUB_OUTPUT"]).open("a") as output:
        output.write(f"docs_only={str(docs_only).lower()}\n")


if __name__ == "__main__":
    main()
