"""Report maxima from archived states after the registered reductions."""
import json
from math import fsum
from pathlib import Path

from power import MD, MG, parse


def budgets(path, cases):
    peaks = {}

    def record(label, x):
        peaks[label] = max(peaks.get(label, 0), abs(x))

    for name, result in cases.items():
        rows = list(parse((path/(name+".txt")).read_text()))
        states = [r for tag, r in rows if tag == "STATE"]
        steps = [r for tag, r in rows if tag == "STEP"]
        for tag, r in rows:
            if tag == "PART":
                record("recoil", r["recoil"])
        for r in states:
            record("gas mass", r["mg"]/MG - 1)
            record("dark mass", r["md"]/MD - 1)
        for x, y, s in zip(states, states[1:], steps):
            record("gas work", y["eg"]-x["eg"]-s["wg"]-s["w0"]-s["w1"])
            record("dark work", y["kd"]-x["kd"]-s["wd"])
        total = fsum(x["defect"] for x in result["interactions"].values())
        record("partition", total - result["defect"])
        for k, v in result["peaks"].items():
            record(k, v)
        for k in ("incidence", "target", "gcl", "paired_max", "seconds", "rss"):
            if k in result:
                record(k, result[k])
    return peaks


if __name__ == "__main__":
    for directory, packet in [("rows", "results.json"), ("sampling-rows", "sampling.json")]:
        cases = json.loads(Path(packet).read_bytes())["cases"]
        print(directory, json.dumps(budgets(Path(directory), cases), sort_keys=True, indent=2))
