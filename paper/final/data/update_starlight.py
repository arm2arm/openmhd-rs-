"""Rebuild the two galaxy tables in place, or compare with --check."""
from pathlib import Path
import argparse
import importlib.util
import json

PAPER = Path(__file__).resolve().parents[1]
ROOT = PAPER.parents[1] / "benchmarks/galaxy/stellar-winds"
FILE = PAPER / "sections/06d_starlight.tex"


def gas_rows():
    spec = importlib.util.spec_from_file_location("wind_summary", ROOT / "summary.py")
    summary = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(summary)
    pairs = []
    for archive in (ROOT, ROOT / "fivefold"):
        runs = [summary.verify(archive / "rows" / (key + ".tsv"), archive)
                for key in ("kinetic", "thermal")]
        if runs[0][0] != runs[1][0]:
            raise ValueError(f"{archive}: the disc pair has different initial measurements")
        for rows in runs:
            result = summary.measures(rows)
            result["late"] = f'{summary.average(rows[20:], "out"):.4f}'
            pairs.append(result)
    for key, name in [
        ("Instantaneous SFR", "Star formation"),
        ("Out on both sides", "Outward"),
        ("Out above 50 km/s", r"Outward above $50\,\mathrm{km\,s^{-1}}$"),
        ("In on both sides", "Inward"),
        ("Net outward", "Net outward"),
        ("late", "Outward, 100--500 Myr"),
        ("Paired kicks", "Kick pairs"),
        ("First sustained A₂ ≥ 0.2, aligned rings (Myr)", "Bar onset (Myr)"),
        ("Final A₂, aligned rings", "Final aligned $A_2$"),
    ]:
        yield " & ".join([name, *(p[key] for p in pairs)]) + r" \\"


def camera_rows():
    camera = json.loads((ROOT / "detector/combined.json").read_text())
    for fname, label in [("record", "Original"), ("populations", "Revised")]:
        cases = json.loads((ROOT / "transfer" / (fname + ".json")).read_text())["cases"]
        for key, feedback in [("kinetic", "Kicks"), ("thermal", "Thermal")]:
            run = cases[key]["runs"]["main"]
            fields = [label, feedback]
            for view in ["face", "edge"]:
                a = run["views"][view]
                fields.extend(f"{100*a[k][0]:.2f}" for k in ("direct_fraction", "total_fraction"))
            fields.append(f'{100*run["escape_fractions"][2]:.2f}')
            yield " & ".join(fields) + r" \\"
            if fname == "populations":
                for view in ("face", "edge"):
                    record, = [r for r in camera if (r["case"], r["view"]) == (key, view)]
                    if record["input_pitch_kpc"] != .25 or len(record["bands"]) != 3:
                        raise ValueError("unexpected detector input")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    original = FILE.read_text(encoding="utf-8")
    new = original
    for name, rows in [("gas", gas_rows()), ("transfer", camera_rows())]:
        start, end = "% begin " + name + " rows\n", "% end " + name + " rows"
        if new.count(start) != 1 or new.count(end) != 1:
            raise ValueError(name)
        before, tail = new.split(start)
        _, after = tail.split(end)
        new = before + start + "\n".join(rows) + "\n" + end + after
    if args.check:
        if original != new:
            raise SystemExit("galaxy tables differ from the committed results")
        print("Both galaxy tables agree with the archived measurements.")
    else:
        FILE.write_text(new, encoding="utf-8")


if __name__ == "__main__":
    main()
