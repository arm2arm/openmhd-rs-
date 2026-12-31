"""One REANA trajectory, restarting at every locked scale factor."""
from csv import DictReader
from pathlib import Path
from tempfile import TemporaryDirectory

from cosmic_formation import require
import volume


def replay(plan, prefix, invoke):
    case, pair = plan["case"], plan["pair"]
    steps, seed = pair["epochs"], pair["seed"]
    require(len(steps) in (27, 54) and steps[-1] == .205 and .202 in steps
            and all(a < b for a, b in zip([.2]+steps, steps)), "source epochs")
    require(seed in ((17,) if case.startswith("low-") else (17, 18, 19)),
            "stochastic seed")
    require(plan["ranks"] == 8 and case.removeprefix("low-") in ("fine", "zero"),
            "paired modes")
    args = volume.command(case)
    require(args[3] == "0.205" and args[5] == "box" and args[8] == "17", "driver layout")
    args[8] = str(seed)
    logs = []
    with TemporaryDirectory(dir="/tmp", prefix="openmhd-paired-") as work:
        folder = Path(work)/"box"
        args[5] = str(folder)
        for i, stop in enumerate(steps, 1):
            args[3] = repr(stop)
            logs.append(invoke(prefix+args))
            with (folder/"sources.tsv").open() as stream:
                rows = list(DictReader(stream, delimiter="\t"))
            require(len(rows) == i and int(rows[-1]["step"]) == i
                    and float(rows[-1]["a"]) == stop, f"source history at {i}")
            require((folder/"restart.bin").is_file(), "missing restart")
            if i < len(steps):
                for snapshot in folder.glob("a-*.bin"):
                    snapshot.unlink()
            print("Accepted", i, stop, flush=True)
        measured = volume.inspect(plan, folder, "\n".join(logs))
        require(measured["steps"] == measured["adaptive_updates"] == len(steps)
                and [r["a"] for r in measured["history"]] == steps, "block history")
        require(measured["source_energy_residual"] <= 1e-9, "source energy")
        if case.endswith("zero"):
            require(measured["sources"]["heated"] == 0., "dark background")
        return measured
