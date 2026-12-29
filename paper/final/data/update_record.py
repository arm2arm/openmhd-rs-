#!/usr/bin/env python3
"""Regenerate the development tables and catalogue from one archived snapshot.

Run with --check to detect drift. No access to session logs or networks.
"""
import argparse
import csv
import json
from pathlib import Path
import re
from collections import Counter

PAPER = Path(__file__).resolve().parents[1]
GRAPH = PAPER.parents[1] / "docs/data/knowledge_graph"
ROADMAP = {
    "M0": "Paper-to-code numerical specification",
    "M1": "Serial numerical reference",
    "M2": "Moving 3D Voronoi mesh and MHD",
    "M3": "Hybrid MPI and Rayon",
    "M4": "Mesh adaptation, clocks and gravity",
    "M5": "Scientific source release and validation archive",
    "M6a": "2D magnetised gravitoturbulence in a shearing sheet",
    "M6b": "Stratified self-gravitating gas and dust discs",
    "C1": "Periodic dark-matter cosmology",
    "C2": "Gas and magnetic fields in an expanding box",
    "C3": "Galaxy formation in large-scale structure",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def tex(s):
    return (s.replace("&", r"\&").replace("_", r"\_").replace("%", r"\%")
            .replace("#", r"\#").replace("³", "$^3$").replace("^3 ", "$^3$ "))


def number(value):
    return f"{value:,}".replace(",", r"\,")


def row(*cells):
    return "    " + " & ".join(map(str, cells)) + r" \\"


def replace(text, key, body):
    start, end = "% begin " + key + "\n", "% end " + key + "\n"
    require(text.count(start) == text.count(end) == 1, "missing or repeated block " + key)
    before, remainder = text.split(start)
    _, after = remainder.split(end)
    return before + start + "\n".join(body) + "\n" + end + after


def usage_rows():
    path = PAPER / "data/token-usage.csv"
    info = json.loads((PAPER / "data/usage.json").read_text())
    # The knowledge graph stops earlier. Its complete days must agree with this record.
    last = json.loads((GRAPH / "usage.json").read_text())["cutoff_utc"][:10]
    complete = [[line for line in file.read_text().splitlines()[1:] if line[:10] < last]
                for file in (GRAPH / "token_usage.csv", path)]
    require(complete[0] == complete[1], "daily usage records differ")
    agents = {"Codex": Counter(), "Claude": Counter()}
    fields = [("Model responses", "responses"), ("Cached input", "cached"),
              ("Uncached input", "uncached"), ("Generated output", "output"),
              ("Total tokens", "total")]
    seen = set()
    with path.open(newline="") as stream:
        for record in csv.DictReader(stream):
            key = record["date_utc"], record["agent"]
            require(key not in seen, "duplicate daily counter")
            seen.add(key)
            values = [int(record[k]) for k in ("responses", "cached_input", "uncached_input",
                                                "output", "total_tokens")]
            require(min(values) >= 0 and sum(values[1:4]) == values[-1], "inconsistent token total")
            if "/" in key[0]:
                require(values[-1] == info["undated_tokens"], "undated usage disagrees")
            agents[key[1].split(",")[0]].update(dict(zip([k for _, k in fields], values)))
    require(max(k[0] for k in seen) == info["cutoff_utc"][:10], "cutoff disagrees")
    combined = sum(agents.values(), Counter())
    require(agents == info["agents"] and combined == info["combined"], "usage summary disagrees")
    for title, key in fields:
        if key == "total":
            yield r"    \midrule"
        yield row(title, *(number(t[key]) for t in [*agents.values(), combined]))


def computing_rows():
    path = GRAPH / "compute_hours.csv"
    require(path.read_bytes() == (PAPER / "data/compute-hours.csv").read_bytes(),
            "daily core-hour records differ")
    with path.open(newline="") as stream:
        records = list(csv.DictReader(stream))
    amounts = []
    for key, label, source in [
        ("nnewl4", "Cluster nnewl4", "Slurm accounting"),
        ("nnewl2", "Cluster nnewl2", "Scheduler log from 3 December"),
        ("reana", "REANA", "Workflow runtime and requested cores"),
        ("github", "GitHub tests", "Estimate from up to 12 runs per day"),
    ]:
        hours = sum(float(r[key]) for r in records)
        amounts.append(hours)
        yield row(label, number(round(hours / 100) * 100), source)
    yield r"    \midrule"
    yield row("Total", number(round(sum(amounts) / 100) * 100), "")


def milestone_rows(data):
    require(set(data["roadmap"]) == set(ROADMAP), "review the milestone list")
    later = json.loads((PAPER / "data/roadmap.json").read_text())["roadmap"]
    require(set(later) == set(ROADMAP), "review the later milestone list")
    before = done = total = 0
    for stage, name in ROADMAP.items():
        b, d, n = data["roadmap"][stage]["done"], later[stage]["done"], later[stage]["total"]
        require(0 <= b <= d <= n == data["roadmap"][stage]["total"], "invalid roadmap counts")
        yield row(stage, name, b, d, n, n - d)
        before += b
        done += d
        total += n
        if stage == "M5":
            yield r"    \midrule"
            yield row("", "Core and release subtotal", before, done, total, total - done)
            yield r"    \midrule"
    yield r"    \midrule"
    yield row("", r"\textbf{Full roadmap}", before, done, total, total - done)


def components(data, keys):
    for c in data["components"]:
        refs = [rf"\citealp{{{keys[wid]}}} ({n})" for wid, n in c["cited"][:4]]
        yield row(f"{tex(c['name'])} ({c['group']}, {c['status']})", ", ".join(refs) or "---")


def catalogue(data, keys):
    for area, name in data["areas"]:
        entries = [w for w in data["works"] if w["area"] == area]
        yield rf"\paragraph{{{tex(name)} ({len(entries)}).}}"
        yield r"\begin{itemize}\small\setlength{\itemsep}{1pt}"
        for w in entries:
            extra = " (named method)" if w["kind"] == "named" else ""
            yield rf"  \item \citealp{{{keys[w['id']]}}}{extra} --- {tex(w['role'])}"
        yield r"\end{itemize}"
        yield ""


def growth(data):
    for name, previous, current in [
        ("Reachable commits", [731, 1587, 2657, 3398], data["n_commits_main"]),
        ("Rust lines", [58389, 92566, 138694, 188431], sum(data["final_loc"].values())),
        ("3D mesh and MHD lines", [25631, 51624, 81934, 102214], data["final_loc"]["3D mesh & MHD"]),
        ("Works and named methods", [56, 74, 79, 91], len(data["works"])),
        ("Tracked components", [27, 37, 42, 47], len(data["components"])),
    ]:
        yield row(name, *map(number, [*previous, current]))


def main(check):
    data = json.loads((GRAPH / "data.json").read_text())
    keys = json.loads((PAPER / "kg_keys.json").read_text())
    require(data["public"] == data["snapshot"] and not data["unlinked"], "unlinked sources")
    require(not data["uncatalogued"], "review catalogue identifiers")
    require(set(keys) == {w["id"] for w in data["works"]}, "missing or extra bibliography keys")
    all_bib = "\n".join((PAPER / f).read_text() for f in ("references.bib", "references_kg.bib"))
    bib_keys = re.findall(r"@\w+\{([^,]+),", all_bib)
    for k in keys.values():
        require(bib_keys.count(k) == 1, "missing or repeated citation " + k)
    for file, updates in [
        ("07_ai_development", {"growth": growth(data), "usage": usage_rows(), "hours": computing_rows()}),
        ("E_literature", {"roadmap": milestone_rows(data), "components": components(data, keys),
                          "catalogue": catalogue(data, keys)}),
    ]:
        path = PAPER / "sections" / (file + ".tex")
        old = result = path.read_text()
        require(data["snapshot"][:8] in old, "update snapshot attribution in " + file)
        for block, contents in updates.items():
            result = replace(result, block, contents)
        if result != old:
            if check:
                raise SystemExit("out of date: " + file)
            path.write_text(result)
        print(file, ", ".join(updates), data["snapshot"][:8])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    main(parser.parse_args().check)
