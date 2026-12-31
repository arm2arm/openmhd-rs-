"""Print the pooled comparisons from the archived fixed-cohort reduction."""
import csv
import gzip
import json
import sys


def rows(report):
    for stage, epochs in [("history", report["histories"]), ("restart", [report["restart"]])]:
        for epoch in epochs:
            for field in ("position", "velocity"):
                for name, response in epoch[field]["responses"].items():
                    for sample, metrics in response["comparisons"].items():
                        for kind in ("bulk", "internal", "total"):
                            data = metrics[kind]
                            a, b = data["selected"], data["control"]
                            yield (stage, epoch["a"], field, name, sample, kind, a["objects"], b["objects"],
                                   a["n"], b["n"], a["rms"], b["rms"], data["ratio"], a["median"], b["median"])


if __name__ == "__main__":
    with gzip.open(sys.argv[1]) as f:
        report = json.load(f)
    writer = csv.writer(sys.stdout, delimiter="\t", lineterminator="\n")
    writer.writerow(("stage", "a", "field", "response", "sample", "component",
                     "objects", "controls", "particles", "control_particles", "rms", "control_rms",
                     "rms_ratio", "median", "control_median"))
    for row in rows(report):
        writer.writerow([format(v, ".8g") if isinstance(v, float) else v for v in row])
