"""Check the registered 32³ clock replay and deliberate alterations of the log."""
import json
from pathlib import Path
import sys
import tarfile

from verify import schedule, sha, require, emit


def guard(report, data):
    changes = (
        (b"step=1 ", b"step=2 ", "endpoint"),
        (b"drifts=4", b"drifts=1", "dyadic levels"),
        (b"hole=None", b"hole=Some(0)", "opening sink"),
        (b"dark=[32254,", b"dark=[32253,", "opening particle inventory"),
        (b"stars=[0, 0, 0]", b"stars=[0, 1, 0]", "opening particle inventory"),
        (b"MPI_TEAM 1 1", b"MPI_TEAM 1 2", "teams"),
        (b"COMPLETE a", b"PARTIAL a", "completion"),
    )
    refused = []
    for before, after, label in changes:
        altered = data.replace(before, after, 1)
        require(data != altered, "missing mutation")
        try:
            schedule("low-direct", dict(report, progress=sha(altered)), altered)
        except ValueError as exc:
            require(str(exc) == "low-direct "+label, str(exc))
            refused.append(label)
        else:
            raise ValueError("accepted "+label)
    return refused


def main():
    root = Path(__file__).resolve().parent
    records = {}
    clocks = {}
    manifest = json.loads((root/"radiation-cases.json").read_bytes())
    collecting = sys.argv[1:] == ["--collect"]
    require(collecting or len(sys.argv) == 1, "usage")
    with tarfile.open(root/"radiation.tar.xz", "r:xz") as archive:
        for name in ("direct", "prefix", "resume"):
            data = archive.extractfile(name+".json").read()
            require(sha(data) == manifest[name]["result"], "input "+name)
            records[name] = json.loads(data)
    if collecting:
        logs = {k: (root/"progress"/("low-"+k)).read_bytes() for k in records}
    else:
        with tarfile.open(root/"progress.tar.xz", "r:xz") as archive:
            logs = {k: archive.extractfile("low-"+k).read() for k in records}
    for name in records:
        clocks[name] = schedule("low-"+name, records[name], logs[name])["rows"]
    joined = clocks["prefix"]+clocks["resume"]
    require(joined == clocks["direct"], "joined schedule")
    refused = guard(records["direct"], logs["direct"])
    result = emit(dict(restart_exact=True, steps=len(joined), refused=refused,
                       direct=sha(logs["direct"]), clock=sha(emit(joined))))
    output = root/"clock-controls.json"
    if collecting:
        output.write_bytes(result)
    else:
        require(result == output.read_bytes(), "clock guard replay")
    print("RESULT", sha(result))


if __name__ == "__main__":
    main()
