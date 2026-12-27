#!/usr/bin/env python3
"""Check the replay against the original pair and tabulate the measured frames."""
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
CASES = ("kinetic", "thermal")
VIEWS = ("face", "edge")


def cases(archive):
    return json.loads((archive/"evidence.json").read_text())["cases"]


def manifests(output, archive=HERE):
    for case, ref in cases(archive).items():
        lines = (archive/ref["frame_index"]).read_text().splitlines()[1:]
        text = "".join(f"{line.split()[-1]}  frames/frame-{i:04d}.bin\n"
                       for i, line in enumerate(lines))
        text += f'{ref["history_sha256"]}  history.tsv\n{ref["restart_sha256"]}  frames/restart.bin\n'
        if len(lines) != 101 or sha256(text.encode()).hexdigest() != ref["manifest_sha256"]:
            raise ValueError(f"{case} reference changed")
        (output/f"{case}.manifest").write_text(text)


def collect(states, cache, maps, output, archive=HERE):
    proof = cases(archive)
    output.mkdir(exist_ok=True, parents=True)
    for case in CASES:
        run = states/case
        digests = (run/"checksums").read_text().splitlines()
        if (len(digests) != 101 or
                sha256((run/"history.tsv").read_bytes()).hexdigest() != proof[case]["history_sha256"]):
            raise ValueError(f"{case} incomplete or changed measurements")
        rows = []
        for i, check in enumerate(digests):
            sample = json.loads((cache/case/f"{i:04d}.json").read_text())
            image = json.loads((maps/case/f"{i*5:04d}.json").read_text())
            file = f"snapshots/{i:04d}.bin"
            if (check != sample["checkpoint"]+"  "+file or
                    sha256((run/file).read_bytes()).hexdigest() != sample["checkpoint"] or
                    sample["case"] != case or image["case"] != case or
                    sample["index"] != i or image["myr"] != 5*i or not image["measured"] or
                    sample["stars"] != image["stars"]):
                raise ValueError(f"{case} sample {i} is unmatched")
            sample["v_flux"] = [[image[v]["aperture_lnu"][j] for j in (0, 3)] for v in VIEWS]
            rows.append(json.dumps(sample, allow_nan=False, separators=(",", ":")))
        (output/f"{case}.jsonl").write_text("\n".join(rows)+"\n")


def table(directory, archive=HERE):
    proof = cases(archive)
    results = {}
    for case in CASES:
        lines = (directory/f"{case}.jsonl").read_text().splitlines()
        if len(lines) != 101:
            raise ValueError("the complete 0 to 500 Myr series is required")
        losses = []
        for i, line in enumerate(lines):
            row = json.loads(line)
            if (row["case"] != case or row["index"] != i or abs(row["time_gyr"]-.005*i) > 1e-12
                    or len(bytes.fromhex(row["checkpoint"])) != 32 or len(row["v_flux"]) != 2):
                raise ValueError("invalid index or sample")
            if i and not (0 < row["dusty_cells"] <= row["gas_cells"] and
                          0 <= row["max_relative_volume_error"] < 1.e-6):
                raise ValueError("invalid dust geometry")
            if not all(0 < direct <= intrinsic for direct, intrinsic in row["v_flux"]):
                raise ValueError("invalid direct light")
            losses.append([1-direct/intrinsic for direct, intrinsic in row["v_flux"]])
        if losses[0] != [0., 0.] or row["checkpoint"] != proof[case]["restart_sha256"]:
            raise ValueError("unexpected initial or final state")
        results[case] = losses
    print("| Myr | Winds face-on | Winds edge-on | Thermal face-on | Thermal edge-on |")
    print("|---:|---:|---:|---:|---:|")
    for i in (0, 1, 10, 20, 40, 60, 80, 100):
        values = [f"{value:.1%}" for case in CASES for value in results[case][i]]
        print(f"| {5*i} | " + " | ".join(values) + " |")


if __name__ == "__main__":
    {"manifests": manifests, "collect": collect, "table": table}[sys.argv[1]](*map(Path, sys.argv[2:]))
