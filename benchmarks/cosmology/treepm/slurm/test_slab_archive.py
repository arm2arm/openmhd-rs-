"""Verify the stored distributed PM measurements without MPI or a binary field dump."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest

from slab_report import check_small, compare, require, trees

ROOT = Path(__file__).resolve().parents[4]
SOURCE = "f9bbcfd6ff7a576f38c985533586cc96d7c2eb70"
ARCHIVE = ROOT / "tests/reference/c1_treepm" / SOURCE[:10] / "slabs.json.gz"
DIGEST = "fc1f3439164f35e1f80d6de83a8cfda8914ebd0d4253b31ca17e72126390075b"
SMALL = "323ae963868df56a958a59cf4fdd390b20f8e983b15b48c8bdb9b3503236c9ce"
TREE = "c68ad28d808544f4ccd118a43f2f1cdff6c356eb5cb713082b6908c951e3273c"
LAYOUTS = [(1, 1, 1), (1, 3, 1), (2, 4, 1), (2, 3, 2), (2, 9, 1)]
JOBS = list(range(7083, 7090)) + list(range(7091, 7095))


def read_archive():
    raw = gzip.decompress(ARCHIVE.read_bytes())
    require(sha256(raw).hexdigest() == DIGEST, "record digest")
    return json.loads(raw)


def audit(data):
    require(data["source"] == SOURCE, "revision")
    runs = data["runs"]
    require([r["job"] for r in runs] == JOBS, "run inventory")
    for run, layout in zip(runs[:5], LAYOUTS):
        require((run["nodes"], run["ranks"], run["threads"]) == layout, "small layout")
        require(run["digest"] == SMALL, "force comparison executable")
        check_small(run)

    for run in runs[5:]:
        require(run["digest"] == TREE, "tree executable")
    reductions = data["comparisons"]
    require([d["side"] for d in reductions] == [16, 64], "reduction inventory")
    results = []
    for index, reduction in enumerate(reductions):
        side = reduction["side"]
        first, second = runs[5 + 2 * index:7 + 2 * index]
        require(second["args"][1] == "slab-paired", "paired fixture")
        paired, energy = compare(first, second, side)
        require(reduction["fields"] == [first["fields"][0], second["fields"][0]],
                "reduced fields")
        require(reduction["paired"] == paired, "paired timings and communication")
        errors = reduction["relative"]
        require(set(errors) == {"short", "potential", "total", "energy"}, "error inventory")
        require(errors["energy"] == energy and all(0 <= v < 1e-10 for v in errors.values()),
                "field or energy tolerance")
        require(len(set(paired["received"])) == 1, "changed exchange volume")
        results.append((side, paired, errors))

    memory = []
    for run, mode in zip(runs[-2:], ("distributed", "slabs")):
        require(run["args"] == ["64", mode], "isolated run")
        stats, resource = trees(run, 64, 4)
        require(run["fields"][0] == reductions[1]["fields"][1], "isolated force field")
        paired_stats, _ = trees(runs[8], 64, 4)
        require(all(stats[k] == paired_stats[k] for k in ("input", "energy", "pairs", "groups", "exact")),
                "isolated tree")
        require(resource["received"] == (results[1][1]["received"][:1] if mode == "slabs" else []),
                "isolated exchange volume")
        memory.append(resource["peak_kib"])
    return results, memory


def table():
    results, memory = audit(read_archive())
    print("| Particles | PM grid | Root PM (ms) | Slab PM (ms) | Root step (s) | Slab step (s) | Received (bytes) |")
    print("| --- | --- | ---: | ---: | ---: | ---: | ---: |")
    for side, paired, _ in results:
        a, b = paired["root"], paired["slab"]
        print(f"| {side}³ | {2*side}³ | {1000*a['fft']:.3f} | {1000*b['fft']:.3f} | "
              f"{a['step']:.5f} | {b['step']:.5f} | {paired['received'][0]:,} |")
    print()
    print("| Particles | Short force | Potential | Total force | Energy |")
    print("| --- | ---: | ---: | ---: | ---: |")
    for side, _, errors in results:
        row = " | ".join(f"{errors[k]:.4e}" for k in ("short", "potential", "total", "energy"))
        print(f"| {side}³ | {row} |")
    print()
    print(f"Maximum rank RSS at 64³ in separate runs was {memory[0]:,} KiB with the root PM "
          f"and {memory[1]:,} KiB with slabs.")


class SlabArchive(unittest.TestCase):
    def setUp(self):
        self.data = read_archive()
        self.runs = self.data["runs"]

    def test_inventory_and_reductions(self):
        audit(self.data)

    def test_missing_layout(self):
        del self.runs[1]
        with self.assertRaisesRegex(ValueError, "inventory"):
            audit(self.data)

    def test_overlapping_affinity(self):
        self.runs[1]["records"][1][0] = self.runs[1]["records"][0][0]
        with self.assertRaisesRegex(ValueError, "oversubscription"):
            audit(self.data)

    def test_missing_retry(self):
        self.runs[4]["stdout"].remove("REJECT 2 8 8")
        with self.assertRaisesRegex(ValueError, "fault coverage"):
            audit(self.data)

    def test_duplicate_iteration(self):
        lines = self.runs[8]["records"][1]
        lines.extend(s for s in lines[:] if s.startswith("slab "))
        with self.assertRaisesRegex(ValueError, "PM scheduling"):
            audit(self.data)

    def test_changed_field(self):
        self.runs[8]["fields"][1] = "0" * 64
        with self.assertRaisesRegex(ValueError, "force hashes"):
            audit(self.data)

    def test_wrong_reduction(self):
        self.data["comparisons"][0]["fields"].reverse()
        with self.assertRaisesRegex(ValueError, "reduced fields"):
            audit(self.data)

    def test_nonfinite_force_error(self):
        self.data["comparisons"][1]["relative"]["total"] = float("nan")
        with self.assertRaisesRegex(ValueError, "tolerance"):
            audit(self.data)


if __name__ == "__main__":
    if sys.argv[1:] == ["--tables"]:
        table()
    else:
        unittest.main()
