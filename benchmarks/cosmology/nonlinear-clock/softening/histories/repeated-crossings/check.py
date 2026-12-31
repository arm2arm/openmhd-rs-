"""Audit the recorded REANA controls and extract the three live crossings."""
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"link-traces"))
from audit import check
from packet import require

SOURCE = "78bc5f627b1f3d4bd3e7189b0201f5d12a096f46"
MODULE = "block::crossing::checkpoint::repeated::"
TESTS = [
    ("same_pair_exits_without_inheriting_either_hold", [3, 2, 2], 2),
    ("a_new_slowdown_reuses_only_the_previous_proposal", [3, 2, 1], 2),
    ("a_faster_encounter_refines_immediately_after_a_hold", [2, 1, 3], 3),
]


def vectors(line):
    return [json.loads(text) for text in re.findall(r"\[[\d, ]+\]", line)]


def crossing(previous, proposed, partner):
    """Apply the pair rule to the two already recorded opening proposals."""
    pair = (0, partner)
    fastest = max(previous[i] for i in pair)
    applied = proposed.copy()
    if max(proposed[i] for i in pair) < fastest:
        for i in pair:
            if previous[i] == fastest:
                applied[i] = fastest
    return applied


def holds(proposed, used):
    return [(100+3*i, a, b) for i, (a, b) in enumerate(zip(proposed, used)) if a != b]


def replay():
    record = json.loads((HERE/"controls.json").read_bytes())
    require(record["source"] == SOURCE and set(record["controls"]) == {"cosmology"}, "source")
    cases = record["controls"]["cosmology"]
    require(set(cases) == {"case0", "case1", "case2"}
            and len({j["name"] for j in cases.values()}) == 3, "independent cases")
    for n, (name, expected, final_bin) in enumerate(TESTS):
        job = cases["case"+str(n)]
        method = MODULE+name
        check(job, ["timeout", "240", "./solver", "--exact", method, "--nocapture"],
              {"solver": record["binary"]}, 1, "2Gi")
        text = job["progress"]
        prefix = "test "+method+" ... "
        require(prefix in text and "\nok\n" in text
                and "test result: ok. 1 passed; 0 failed" in text, "control "+name)
        text = text.replace(prefix, "", 1)

        def line(label):
            found, = [s for s in text.splitlines() if s.startswith(label+" ")]
            return found

        positions = [float(x) for x in re.findall(r"\d+\.\d+e[-+]?\d+", line("separations"))]
        tied = n == 0
        require([r < 0.01 for r in positions] == [not tied, tied, tied, not tied],
                "crossing directions")
        proposals = vectors(line("proposed"))
        require([v[0] for v in proposals] == expected, "initial, held and final proposals")
        first, second, third = proposals
        partner = len(first)-1
        used = crossing(first, second, 1)
        final = crossing(second, third, partner)
        hypothetical = crossing(used, third, partner)
        require(final[0] == final_bin, "final applied bin")

        # Each retained entry contains full ID, proposed bin and applied bin.
        pattern = r"namespace: 7, counter: (\d+) \}\), (\d+), (\d+)\)"
        recorded = [[tuple(map(int, row)) for row in re.findall(pattern, group)]
                    for group in line("retained").split("] [")]
        require(recorded == [holds(second, used), holds(third, final)], "retained particles")

        populations, kicks = vectors(line("final"))
        require(populations == [final.count(i) for i in range(max(final)+1)]
                and len(kicks) == len(populations) and kicks[final_bin] > 0, "work")
        yield name, positions, proposals, recorded, final, hypothetical, populations, kicks


if __name__ == "__main__":
    print("case", "r0", "r1", "next_r1", "next_r2", "proposed", "holds",
          "final", "if_previous_applied", "final_counts", "kicks", sep="\t")
    for name, r, *data in replay():
        print(name, *r, *(json.dumps(v, separators=(",", ":")) for v in data), sep="\t")
