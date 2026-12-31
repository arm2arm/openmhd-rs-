"""Reproduce the short interface controls without advancing any gas locally."""
import argparse
import lzma
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from convergence import require
from prepare import FLAGS, IMAGE_SHA, PREFIX, prepare, script, sha

BINARY = "54cebe953f3b9ebc2ab0924af2a97ef3411ee1e4bcba2e0df30b4eb64233a9be"
GROUPS = {"controls": "msi-a41e5d6f"}
HEAT = {
    "jump": "convergence::check_perpendicular_jump_in_shock_frame",
    "energy": "the_energy_of_gas_and_field_is_conserved",
    "observer": "stages::observing_preserves_the_evolution",
    "passive": "frozen::the_passive_tracer_preserves_a_heated_restart",
    "stationary": "split::stationary_samples_and_curls_agree",
    "heated": "a_magnetic_shock_heats_the_gas_as_the_exact_one",
}
DAMP = {
    "damped": "damping_does_not_spoil_a_shock",
    "restart": "damping_keeps_the_energy_and_a_restart",
    "watch": "a_careful_run_stops_before_its_force_is_unstable",
    "rest": "gas_at_rest_stays_at_rest",
}


def commands(phase):
    require(phase == "controls", "invalid study")
    for label, name in HEAT.items():
        yield label, f"{FLAGS} {PREFIX}{name}"
    for label, name in DAMP.items():
        yield label, f"{FLAGS} magnetic::carried::damp::tests::{name}"


def archive(label):
    suffix = ".txt.xz" if label in ("observer", "passive", "stationary") else ".txt"
    return HERE / "rows" / (label + suffix)


def receipts():
    for label, command in commands("controls"):
        path = archive(label)
        data = path.read_bytes()
        if path.suffix == ".xz":
            data = lzma.decompress(data)
        name, digest, content = data.split(b"\n", 2)
        require(name.decode() == f"om26-{GROUPS['controls']}-{label}.1", label + " workflow")
        require(digest.decode() == sha(script(command, BINARY).encode()) + "  execute.sh", label + " command")
        raw, receipt = content.split(b"--- REANA receipt ---\n")
        lines = receipt.decode().splitlines()
        require(lines[-4] == BINARY + "  solver" and lines[-2:] == ["status 0", sha(raw) + "  progress"],
                label + " receipt")
        text = raw.decode()
        require(text.startswith(f"\nrunning 1 test\ntest {command.split()[-1]} ... ") and
                text.count("test result: ok. 1 passed; 0 failed; 0 ignored;") == 1, label + " verdict")
        if label == "passive":
            pairs = re.findall(r"^REPLAY (.+)$", text, re.MULTILINE)
            require(len(pairs) == 2 and "\nHEAT " in text, "missing passive records")
            for pair in pairs:
                gas, field, trial_gas, trial_field = pair.split()
                require(gas == trial_gas and field == trial_field, "passive restart changed")
        if label == "stationary":
            require("CONSTANT " in text and "MAP 8 0." in text, "missing stationary records")
        print(label, name.decode(), "verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["receipts", "controls"])
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "receipts":
        receipts()
    elif args.binary and args.destination:
        prepare(args.action, args.binary.read_bytes(), args.destination, matrix=commands)
    else:
        parser.error("Staging requires a binary and a new directory")
