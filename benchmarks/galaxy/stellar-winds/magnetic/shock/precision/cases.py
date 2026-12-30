"""One independent REANA package per guarded-shock case."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.append(str(HERE.parent))
from convergence import require
from prepare import FLAGS, IMAGE_SHA, PREFIX, prepare, script, sha

BINARY = "cadde960f683be1a80d0e6c51bc96a04755062e1be84cbc8a93ac36ee5fd286b"
GROUPS = {"controls": "msp-cc4b955e6", "standard": "msp-c4b955e6", "weak": "msp-wc4b955e6"}
CONTROLS = {
    "jump": PREFIX + "convergence::check_perpendicular_jump_in_shock_frame",
    "balance": PREFIX + "precision::periodic_rotation_has_flat_magnetic_pressure",
    "energy": PREFIX + "the_energy_of_gas_and_field_is_conserved",
    "watch": "magnetic::carried::damp::tests::a_careful_run_stops_before_its_force_is_unstable",
}
WATCH = "it is stronger than what its damping was tested with"
SIZES = (96, 144, 192)


def commands(phase):
    if phase == "controls":
        for tag, test in CONTROLS.items():
            yield tag, f"{FLAGS} {test}"
        return
    require(phase in ("standard", "weak"), phase)
    field = 0.8 if phase == "standard" else 0.4
    for mode in ("abrupt", "turn", "wide"):
        for n in SIZES:
            if mode == "wide" and (n == 144 or field != 0.8):
                continue
            env = f"env RETURN={mode} CELLS={n} FIELD={field}"
            yield f"{mode}-{n}", f"{env} {FLAGS} --ignored {PREFIX}precision::guarded_ladder"


def packet(phase, tag, command):
    path = HERE / "rows" / phase / (tag + ".txt")
    name, digest, body = path.read_bytes().split(b"\n", 2)
    require(name.decode() == f"om26-{GROUPS[phase]}-{tag}.1", tag + " workflow")
    require(digest.decode() == sha(script(command, BINARY).encode()) + "  execute.sh", tag + " script")
    raw, receipt = body.split(b"--- REANA receipt ---\n")
    lines = receipt.decode().splitlines()
    require(lines[-4] == BINARY + "  solver" and lines[-1] == sha(raw) + "  progress", tag + " checksums")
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
    stopped = False
    for phase in GROUPS:
        if phase == "weak" and not stopped:
            continue
        rows[phase] = {tag: packet(phase, tag, cmd) for tag, cmd in commands(phase)}
        failures = [tag for tag, body in rows[phase].items() if "\nSTOP " in body]
        stopped |= bool(failures)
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
