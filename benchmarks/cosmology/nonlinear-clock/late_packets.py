"""Verify retained REANA receipts and stage native files for late_review.py."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile

from late_case import CASES, SOURCE, arguments, digest

HERE = Path(__file__).resolve().parent
STORE = HERE.parents[2] / "tests/reference/c1_nonlinear_clock/late-1d7e6b3b46"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def receipts():
    meta = json.loads((STORE / "provenance.json").read_bytes())
    rows, controls = {}, set()
    for name, run in meta["runs"].items():
        log = (STORE / (name + ".txt")).read_bytes()
        restored = log + b"\n" * run["trailing_lfs_removed"]
        require(hashlib.sha256(log).hexdigest() == run["archived_sha256"]
                and hashlib.sha256(restored).hexdigest() == run["output_sha256"]
                and run["return_code"] == 0, f"{name} receipt")
        if name not in CASES:
            test = run["args"][1]
            require(run["args"] == ["./solver", test, "--exact", "--nocapture"]
                    and run["inputs"]["solver"] in meta["binaries"].values()
                    and f"test {test} ... " in log.decode()
                    and b"test result: ok. 1 passed; 0 failed; 0 ignored;" in log, name)
            controls.add(test)
            continue
        row = json.loads(log)
        require(run["args"] == ["python3", "-B", "late_case.py", name]
                and run["inputs"] == {"solver": meta["binaries"]["cosmology-box"],
                                      "initial.csv": SOURCE, "late_case.py": digest(HERE / "late_case.py")}
                and run["cpu"] == run["threads"] == 8 and run["memory"] == "20Gi"
                and row["case"] == name and row["command"] == arguments(name)
                and row["initial"] == SOURCE and row["binary"] == run["inputs"]["solver"], name)
        rows[name] = row
    require(rows.keys() == CASES.keys() and controls == {
        "tests::snapshot_preserves_stored_canonical_momentum",
        "tests::initial_particle_csv_converts_peculiar_velocity",
        "treepm_mixed_clocks_match_the_direct_split_and_restart",
        "block_step_failure_and_restart_keep_synchronized_state",
        "gaussian_split_preserves_zero_force_on_coincident_and_uniform_particles",
        "mesh_refinement_recovers_flat_lambda_cdm_linear_growth",
        "timestep_refinement_converges_to_fixed_mesh_linear_growth",
    }, "case inventory")
    return rows


def unpack(packet, dest, row):
    require(digest(packet) == row["packet"], f"changed packet {packet}")
    dest.mkdir(parents=True, exist_ok=False)
    with tarfile.open(packet, "r:gz") as archive:
        require(sorted(archive.getnames()) == sorted(row["files"]), "packet inventory")
        for name, expected in row["files"].items():
            member = archive.getmember(name)
            require(member.isfile() and name == Path(name).name, "invalid member")
            content = archive.extractfile(member).read()
            require(hashlib.sha256(content).hexdigest() == expected, f"changed {name}")
            (dest / name).write_bytes(content)
    (dest / "receipt.json").write_text(json.dumps(row, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--unpack", nargs=2, type=Path, metavar=("PACKETS", "OUTPUT"))
    options = parser.parse_args()
    runs = json.loads((STORE / "provenance.json").read_bytes())["runs"]
    for key, row in receipts().items():
        if options.unpack:
            source, out = options.unpack
            unpack(source / key / "endpoint.tar.gz", out / key, row)
        else:
            print(key, runs[key]["name"])
