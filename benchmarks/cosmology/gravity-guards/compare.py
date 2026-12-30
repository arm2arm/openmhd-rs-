"""Verify the frozen Rust results and compare measured MPI records byte for byte."""
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).parent
LIVE = ROOT.parent / "live-k08-mpi"
TESTS = {
    "cosmic::returns::tests::one_bad_return_rejects_all_owners_before_the_sink_broadcast",
    "cosmic::returns::tests::empty_owner_accepts_only_empty_force_rows",
    "construction_rejects_different_gravity_mesh_sizes",
    "common_retry_after_ordinary_and_block_clock_mismatches",
    "a_divided_box_has_the_bits_of_a_whole_one",
    "bin_zero_is_a_shared_step",
    "rejection_leaves_the_synchronized_state_untouched",
    "fine_pairs_move_and_synchronize",
    "bin_zero_repeats_active_k08_and_refused_depth_preserves_the_sink",
}


def endpoints(data):
    return [line for line in data.splitlines() if line.startswith(("BOX ", "HOLE "))]


def check():
    run = json.loads((ROOT / "receipts.json").read_text())
    baseline = json.loads((LIVE / "evidence" / "receipts.json").read_text())
    expected = {r["case"]: r["output_sha256"] for r in baseline}
    tests, mpi = set(), set()
    binaries = set()
    for rec in run["workflows"]:
        command, output = rec["args"], rec["progress"]
        if sha256(output.encode()).hexdigest() != rec["output_sha256"]:
            raise ValueError(f"changed output for {rec['name']}")
        if command[2] == "./solver":
            test = command[4]
            # --nocapture can print the block clock report before the verdict.
            if (command[3] != "--exact" or test in tests
                    or f"running 1 test\ntest {test} ... " not in output
                    or "ok\n\ntest result: ok. 1 passed; 0 failed;" not in output):
                raise ValueError(f"invalid or duplicate test {test}")
            tests.add(test)
            continue
        mode = command[-1]
        if (mode in mpi or command[4:6] != ["case.py", "4"]
                or output.splitlines()[-1] != f"verified {mode} 4"
                or sha256((LIVE / "case.py").read_bytes()).hexdigest() != rec["inputs"]["case.py"]):
            raise ValueError(f"invalid or duplicate MPI run {mode}")
        binaries.add(rec["inputs"]["solver"])
        mpi.add(mode)
        ref = (LIVE / "evidence" / f"{mode}4.txt").read_bytes()
        if sha256(ref).hexdigest() != expected[mode + "4"]:
            raise ValueError(f"changed baseline {mode}")
        if len(endpoints(output)) != 7 or endpoints(output) != endpoints(ref.decode()):
            raise ValueError(f"changed MPI records in {mode}")
    if tests != TESTS or mpi != {"divided", "guard"} or len(binaries) != 1:
        raise ValueError("missing cases or mixed MPI executables")
    print(f"{run['source']} passed {len(tests)} Rust controls and {len(mpi)} MPI comparisons")


if __name__ == "__main__":
    check()
