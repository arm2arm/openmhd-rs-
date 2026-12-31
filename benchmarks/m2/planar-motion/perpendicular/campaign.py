"""One REANA workflow for each coupled vector-potential shock case."""
import argparse
import lzma
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SHOCK = HERE.parents[2] / "galaxy/stellar-winds/magnetic/shock"
sys.path.append(str(SHOCK))
from prepare import FLAGS, IMAGE_SHA, prepare, script, sha

BINARY = "40caa7de24d1fdb1a7d0a8f3a6191efda10bb5ff513ba081e3377a588a42c269"
GROUPS = {"controls": "pms-c8b4db30e", "profiles": "pms-8b4db30e"}
BRANCHES = ("fixed", "moving")
SIZES = (16, 32, 64)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def commands(phase):
    require(phase in GROUPS, "unknown phase")
    if phase == "controls":
        yield "jump", f"{FLAGS} jump"
        cases = [(trial, 16) for trial in ("uniform", "probe")]
        branches = BRANCHES
    else:
        cases = [("shock", n) for n in SIZES]
        branches = preflight()
    for motion in branches:
        for trial, n in cases:
            tag = f"{motion}-{n if phase == 'profiles' else trial}"
            env = f"env CASE={trial} MOTION={motion} PLANES={n}"
            yield tag, f"{env} {FLAGS} --ignored perpendicular"


def path_for(phase, tag):
    return HERE / "rows" / phase / (tag+".txt.xz")


def packet(phase, tag, command):
    raw = lzma.decompress(path_for(phase, tag).read_bytes())
    name, digest, body = raw.split(b"\n", 2)
    require(name.decode() == f"om26-{GROUPS[phase]}-{tag}.1", tag+" workflow")
    require(digest.decode() == sha(script(command, BINARY).encode())+"  execute.sh", tag+" command")
    output, receipt = body.split(b"--- REANA receipt ---\n")
    lines = receipt.decode().splitlines()
    require(lines[-4] == BINARY+"  solver" and lines[-1] == sha(output)+"  progress", tag+" digest")
    text = output.decode()
    test = command.split()[-1]
    require(text.startswith(f"\nrunning 1 test\ntest {test} ... "), tag+" test identity")
    ok = lines[-2] == "status 0"
    if ok:
        require("test result: ok. 1 passed; 0 failed; 0 ignored;" in text, tag+" completion")
    else:
        require(lines[-2] == "status 101" and "test result: FAILED." in text, tag+" failure")
    return ok, text


def receipts(phase):
    return {tag: packet(phase, tag, command) for tag, command in commands(phase)}


def preflight():
    from reduction import controls
    return controls(receipts("controls"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["receipts", "preflight", *GROUPS])
    parser.add_argument("binary", type=Path, nargs="?")
    parser.add_argument("destination", type=Path, nargs="?")
    args = parser.parse_args()
    if args.action == "receipts":
        for key in GROUPS:
            rows = receipts(key)
            print(key, len(rows), "receipts and recorded failures", [k for k,(ok,_) in rows.items() if not ok])
    elif args.action == "preflight":
        print("Eligible branches", preflight())
    elif args.binary and args.destination:
        prepare(args.action, args.binary.read_bytes(), args.destination, matrix=commands)
    else:
        parser.error("Staging requires a binary and a new directory")
