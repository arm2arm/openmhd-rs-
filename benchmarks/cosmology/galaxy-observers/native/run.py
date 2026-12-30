"""Run a registered dense control in a clean REANA workspace and archive its outputs."""
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from measure import ENDS, check_archive, prepare, require, save


def command(args):
    result = subprocess.run(["./solver", *args], stdout=subprocess.PIPE, check=True)
    return result.stdout


def integrate(root, case):
    runs = []
    box = root / "box"
    for index, end in enumerate(ENDS[case], 1):
        args = ["stars-zero-uv", "--dense", "4", str(end), "1", str(box), "0.678", "1e-12", "17"]
        if case == "launch":
            args.extend(["--wind-fraction", "0.25", "--wind-loading", "1e8"])
        elif case != "dense":
            radius = "245" if case == "active" else "1"
            args.extend(["--k08-bh", str(ENDS[case][0]), "0", radius,
                         "--wind-fraction", "0.1", "--wind-loading", "2"])
        output = command(args).decode().strip()
        require(output.startswith("COMPLETE "), output)
        checkpoint = box / f"a-{end}.bin"
        require(checkpoint.read_bytes() == (box / "restart.bin").read_bytes(), "restart differs")
        prefix = root / f"part-{index}"
        prefix.mkdir()
        for path in box.glob("*.tsv"):
            shutil.copyfile(path, prefix / path.name)
        runs.append(dict(argv=args, stdout=output))
    save(root / "commands.json", runs)
    for a in (0.01, *ENDS[case]):
        path = box / f"a-{a}.bin"
        (root / f"live-{a}.tsv").write_bytes(command(["export", case, str(path)]))
    prepare(root, case)
    # Exercise the actual command-line reader in addition to the in-process audit.
    result = subprocess.check_output([sys.executable, "-B", "observers.py", str(root / "manifest.json")])
    (root / "observed.json").write_bytes(result)
    report = check_archive(root, case)
    save(root / "audit.json", report)
    print(case, "verified", report["steps"], "accepted steps")


if __name__ == "__main__":
    case, archive = sys.argv[1:]
    require(case in ENDS, "unknown fixture")
    root = Path("outputs")
    root.mkdir()
    try:
        integrate(root, case)
    finally:
        # Keep the native data even on a failed observer comparison.
        with tarfile.open(archive, "w:gz") as stream:
            for file in sorted(root.rglob("*")):
                if file.is_file():
                    stream.add(file, arcname=str(file.relative_to(root)))
