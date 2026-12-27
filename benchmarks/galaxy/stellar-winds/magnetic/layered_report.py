"""Verify the independently checked layer sample and reproduce its budget table."""

from math import isfinite
import json
from pathlib import Path
import re
import sys

from graded_controls import HERE, digest, require


SOURCE = "28fb1e2"
EXECUTABLE = "f357d89f5d7f591a224c895fe5a9fdd3f9dd4318467fd28b9c22710f5e8976ab"
EXPECTED = {
    "laypre": {"build": "verified"},
    "laylib": {"buffer": "models::layered::tests::inner_buffer_has_twenty_eight_positive_slabs",
               "edge": "models::layered::tests::fractional_edge_does_not_create_a_sliver",
               "cost": "models::layered::tests::exact_cost_or_rejection_before_sampling"},
    "layint": {"atomic": "invalid_start_does_not_change_any_population"},
    "laywhole": {"sample": "whole_sample_preflight"},
}


def record(base, group, case):
    path = base / group / case
    workflow = "oc3-" + group + "-" + case + ".1"
    status, = json.loads((path / "status.last").read_bytes())
    require(workflow == (path / "intent").read_text().strip() + ".1"
            and status["name"] + "." + str(status["run_number"]) == workflow, case)
    return dict(workflow=workflow, status=status["status"],
                receipt=(path / "out/receipt").read_text(),
                progress=(path / "out/progress").read_text())


def verify(rows):
    require(set(rows) == {case for items in EXPECTED.values() for case in items}, "case set")
    header = rows["build"]["progress"].splitlines()
    require(header[0].startswith(SOURCE) and header[-1] == "verified", "preflight")
    binary = {line.split()[1]: line.split()[0] for line in header if re.fullmatch(r"[a-f0-9]{64}  \w+", line)}
    require(binary["full"] == EXECUTABLE, "release")
    for group, items in EXPECTED.items():
        for case, test in items.items():
            entry = rows[case]
            receipt = entry["receipt"].splitlines()
            name = "oc3-" + group + SOURCE + "-" + case + ".1"
            require(entry["workflow"] == name and entry["status"] == "finished"
                    and receipt[-1] == "status 0", name)
            if case == "build":
                require(digest((HERE / "layered/preflight.sh").read_bytes()) + "  solver" in receipt, name)
                continue
            exe = {"laylib": "galaxy_sim", "layint": "layered", "laywhole": "full"}[group]
            output = entry["progress"]
            require(binary[exe] + "  solver" in receipt and test + ": test" in header
                    and "test " + test + " ..." in output
                    and "test result: ok. 1 passed; 0 failed" in output, name)
    sample = rows["sample"]["progress"]
    tokens = dict(re.findall(r"(\w+)=([\w.+-]+)", sample))
    require("momentum=[0.0, 0.0, 0.0]" in sample and int(tokens["bodies"]) == 1_275_000, "sample identity")
    for k in ("bodies_sha256", "gas_sha256"):
        require(len(bytes.fromhex(tokens[k])) == 32, k)
    for k, expected, tolerance in (("mass", 0.5, 1e-12), ("metals", 0.005, 1e-14), ("heat", 108., 2e-10)):
        require(abs(float(tokens[k]) - expected) < tolerance, k)
    require(0 < int(tokens["fine_sites"]) == 56 * int(tokens["core_columns"])
            < int(tokens["disc_sites"]) <= 3_000_000, "core layers")
    return tokens


def main():
    directory = HERE / "layered"
    target = directory / "sample.json"
    if len(sys.argv) == 2:
        rows = {case: record(Path(sys.argv[1]), group + SOURCE, case)
                for group, items in EXPECTED.items() for case in items}
        verify(rows)
        with target.open("x") as f:
            json.dump(rows, f, indent=2)
            f.write("\n")
    data = verify(json.loads(target.read_bytes()))
    print(f"The revised disc has {int(data['disc_sites']):,} sites in {int(data['columns']):,} columns, "
          f"including {int(data['fine_sites']):,} sites in the fine layers.")
    print(f"The {int(data['extended_columns']):,} extended columns put "
          f"{float(data['extended_mass']) / float(data['mass']):.4%} of the gas beyond the original vertical cut.")
    print()
    print("| Quantity | Original | Layered | Relative change |")
    print("|:---|---:|---:|---:|")
    for key, title in (("kinetic", "Kinetic energy"), ("Lz", "Angular momentum about z")):
        old, new = float(data["original_" + key]), float(data[key])
        require(isfinite(old) and isfinite(new) and min(old, new) > 0, key)
        print(f"| {title} | {old:.6f} | {new:.6f} | {new / old - 1:+.5%} |")


if __name__ == "__main__":
    main()
