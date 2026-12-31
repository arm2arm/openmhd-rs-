"""Reduce the last complete rows of an aborted MPI history without inferring an endpoint."""
import argparse
from io import StringIO
import json
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from measure import H, WIDTH, digest, field, rates, read, require, table
from run import CASES, command, epochs


def summaries(tables, parent):
    names = rates.birth_files(tables)
    require(len(names) == 8 and
            set(tables) == {*names, "holes.tsv", "sources.tsv", "winds.tsv", "history.tsv"},
            "all rank histories")
    ledger = rates.measure(StringIO(tables["sources.tsv"]),
                           [StringIO(tables[k]) for k in names],
                           StringIO(tables["holes.tsv"]), H, WIDTH,
                           parent["groups"]["all_rows"]["mass"]["gas"])
    sources, holes, winds = [table(tables[k+".tsv"]) for k in ("sources", "holes", "winds")]
    require(sources and len(sources) == len(holes) == len(winds), "incomplete source step")
    for s, h, w in zip(sources, holes, winds, strict=True):
        require(all(s[k] == h[k] == w[k] for k in ("a", "step")), "different epochs")
    return dict(last_step=int(sources[-1]["step"]), last_a=float(sources[-1]["a"]),
                formed=float(sources[-1]["formed"]), returned=float(sources[-1]["returned"]),
                expected=float(sources[-1]["expected"]), drawn=float(sources[-1]["drawn"]),
                peak_expected_sfr=max(float(s["expected_sfr_msun_yr"]) for s in sources),
                final_expected_sfr=float(sources[-1]["expected_sfr_msun_yr"]),
                bh_mass=float(holes[-1]["mass"]), bh_accreted=float(holes[-1]["accreted"]),
                events=int(winds[-1]["events"]), rates=ledger)


def reduce(directory, case, workflow):
    """Use the unmodified progress, receipt and box/*.tsv from one workflow."""
    parent = read(HERE/"evidence/z4.json")
    log = (directory/"progress").read_bytes()
    receipt = (directory/"receipt").read_text().splitlines()
    require(receipt[-2:] == ["status 1", digest(log)+"  progress"], "failed receipt")
    text = log.decode()
    n, _, end = CASES[case]
    require(n == 8 and field(text, "COMMAND") == command(case, parent["anchor"]), "MPI arguments")
    inputs = {k: v for v, k in re.findall(r"^([0-9a-f]{64})  (\S+)$", "\n".join(receipt[:-2]), re.M)}
    require(inputs["parent.bin"] == parent["parent"] == epochs(case)[2], "wrong C2 snapshot")
    lines = [row for row in text.splitlines() if
             re.search(r"rejected source rank=|rejected a stellar source|source in cell [0-9]+:", row)]
    require(lines and "OUTPUT state.zip" not in text, "missing source error or unexpected output")
    tables = {p.name: p.read_bytes().decode("ascii") for p in (directory/"box").glob("*.tsv")}
    summary = summaries(tables, parent)
    require(summary["last_a"] < float(end), "unexpected final epoch")
    return dict(case=case, name=workflow, requested_a=float(end), complete=False, inputs=inputs,
                receipt=receipt, rejection=lines, tables=tables, summary=summary)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("directory", type=Path)
    cli.add_argument("case", choices=["z4shared", "z4adaptive", "z4refined"])
    cli.add_argument("workflow")
    args = cli.parse_args()
    print(json.dumps(reduce(args.directory, args.case, args.workflow), indent=2, sort_keys=True,
                     allow_nan=False))
