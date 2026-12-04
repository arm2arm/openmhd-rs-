"""Run one budgeted checkpoint segment of a registered residual C02 wave."""

import json
from pathlib import Path
import re
from uuid import UUID

from evolution_inputs import COMPACT_MESH_SCALED_RESIDUAL, RESIDUAL_PROFILES, require, sha, verify_selection


def invocation(case, request):
    profile = case["face_reconstruction"]
    require(profile in RESIDUAL_PROFILES and "boost" not in case,
            "registered unboosted residual wave")
    require(set(request) == {"steps", "seconds", "previous"}
            and type(request["steps"]) is int and request["steps"] > 0
            and type(request["seconds"]) is int and 0 < request["seconds"] <= case["seconds"],
            "positive segment length and bounded wait")
    previous = request["previous"]
    args = [*case["args"][1:], str(request["steps"])]
    segment = ("mesh-scaled-residual-segment-v1" if profile == COMPACT_MESH_SCALED_RESIDUAL
               else "residual-segment-v1")
    if previous is None:
        return [f"evolve-{segment}", *args, "checkpoint.bin"]
    require(set(previous) == {"workflow", "step", "bytes", "sha256"}
            and str(UUID(previous["workflow"])) == previous["workflow"]
            and type(previous["step"]) is int and previous["step"] > 0
            and type(previous["bytes"]) is int and previous["bytes"] > 0
            and re.fullmatch(r"[0-9a-f]{64}", previous["sha256"]), "previous accepted checkpoint identity")
    return [f"resume-{segment}", *args, "previous.bin", "checkpoint.bin"]


def verify_previous(directory, previous):
    path = directory / "previous.bin"
    if previous is None:
        require(not path.exists(), "unexpected checkpoint for initial segment")
    else:
        state = path.read_bytes()
        require(len(state) == previous["bytes"] and sha(state) == previous["sha256"],
                "previous accepted checkpoint bytes")


def main():
    from run import capture, split_file, write_report

    directory = Path.cwd()
    case = json.loads((directory / "case.json").read_bytes())
    request = json.loads((directory / "segment.json").read_bytes())
    verify_selection(case, (directory / "catalog.txt").read_bytes(),
                     (directory / "catalog.json").read_bytes(), (directory / "mesh-index.json").read_bytes())
    require(sha(Path(__file__).read_bytes()) == case["segment_runner"]
            and sha((directory / "run.py").read_bytes()) == case["runner"], "segment and native capture sources")
    argv = invocation(case, request)
    verify_previous(directory, request["previous"])
    result = capture(case, argv, request["seconds"])
    checkpoint = split_file(directory / "checkpoint.bin", "checkpoint") if result["returncode"] == 0 else None
    write_report(dict(**result, segment=request, segment_args=argv, checkpoint_parts=checkpoint))


if __name__ == "__main__":
    main()
