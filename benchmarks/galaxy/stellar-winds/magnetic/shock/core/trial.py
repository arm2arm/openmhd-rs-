"""One independent REANA package per shock startup case."""
import argparse
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from convergence import require
from prepare import FLAGS, IMAGE_SHA, PREFIX, prepare, script, sha

BINARY = "0515032dad96235058ba750cd0c686146296ef6c9f14c1a3cdba38e89d43df9a"
GROUPS = {"controls": "msc-c0dad69ee", "profiles": "msc-0dad69ee"}
CONTROLS = {
    "jump": PREFIX + "convergence::check_perpendicular_jump_in_shock_frame",
    "balance": PREFIX + "precision::periodic_rotation_has_flat_magnetic_pressure",
    "replay": PREFIX + "core::guarded_damped_replay_preserves_both_restarts",
    "energy": PREFIX + "the_energy_of_gas_and_field_is_conserved",
    "watch": "magnetic::carried::damp::tests::a_careful_run_stops_before_its_force_is_unstable",
}
WATCH = "it is stronger than what its damping was tested with"
SIZES = (96, 144, 192)
MODES = ("flow", "fixed", "hold", "park", "quiet")


def commands(phase):
    if phase == "controls":
        for tag, test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase == "profiles", phase)
    for mode in MODES:
        for n in SIZES:
            env = f"env STARTUP={mode} CELLS={n}"
            yield f"{mode}-{n}", f"{env} {FLAGS} --ignored {PREFIX}core::compare"


def path_for(phase, tag):
    suffix = ".txt.xz" if phase == "profiles" or tag == "replay" else ".txt"
    return HERE / "rows" / phase / (tag + suffix)


def packet(phase, tag, command):
    return checked(phase, tag, command, path_for(phase, tag), GROUPS[phase], BINARY)


def checked(phase, tag, command, path, group, binary):
    data = path.read_bytes()
    if path.suffix == ".xz":
        data = lzma.decompress(data)
    name, digest, body = data.split(b"\n", 2)
    require(name.decode() == f"om26-{group}-{tag}.1", tag + " workflow")
    require(digest.decode() == sha(script(command, binary).encode()) + "  execute.sh", tag + " script")
    raw, receipt = body.split(b"--- REANA receipt ---\n")
    lines = receipt.decode().splitlines()
    require(lines[-4] == binary + "  solver" and lines[-1] == sha(raw) + "  progress", tag + " checksums")
    text = raw.decode()
    require(text.startswith(f"\nrunning 1 test\ntest {command.split()[-1]} ... "), tag + " test")
    if phase != "controls" and "\nSTOP " in text:
        require(lines[-2] == "status 101" and "test result: FAILED." in text and WATCH in text,
                tag + " stop")
    else:
        require(lines[-2] == "status 0" and "test result: ok. 1 passed; 0 failed; 0 ignored;" in text,
                tag + " status")
    return text


def receipts():
    rows = {}
    for phase in GROUPS:
        rows[phase] = {tag: packet(phase, tag, cmd) for tag, cmd in commands(phase)}
        failures = [tag for tag, body in rows[phase].items() if "\nSTOP " in body]
        print(phase, len(rows[phase]), "receipts verified, guard stops", failures)
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["receipts", *GROUPS])
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "receipts":
        receipts()
    elif args.binary and args.destination:
        prepare(args.action, args.binary.read_bytes(), args.destination, matrix=commands)
    else:
        parser.error("Staging requires a binary and a new directory")
