#!/usr/bin/env python3
"""Build a self-contained HTML explorer, a vector overview and an indexed PDF atlas."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess
from xml.etree import ElementTree

from reportlab.pdfgen.canvas import Canvas

from drawing import H, W
from inventory import read
from plates import BLOCKS, connections, flows, matrix, overview, trees

HERE = Path(__file__).resolve().parent


def generate(root, output, label):
    def git(*args):
        return subprocess.check_output(["git", *args], cwd=root, text=True).strip()

    version = git("rev-parse", "--short=8", "HEAD")
    if git("status", "--porcelain", "--", "Cargo.toml", "Cargo.lock", "crates", "apps"):
        raise ValueError("Commit or isolate pending product changes before labelling a snapshot")
    if not label:
        label = git("branch", "--show-current") or "detached"
    data = read(root)
    counts = Counter(k for pkg in data.values() for k, _, _ in pkg["targets"])
    modules = [m for pack in data.values() for m in pack["modules"]]
    counts.update(files=len({m[1] for m in modules}), modules=len(modules),
                  test_modules=sum(m[3] for m in modules),
                  normal=sum(len(p["deps"]) for p in data.values()),
                  development=sum(len(p["dev"]) for p in data.values()))
    model = dict(revision=version, label=label, counts=counts, roles=BLOCKS,
                 packages={k: data[k] for k in BLOCKS})
    output.mkdir(exist_ok=True, parents=True)
    (output/"inventory.json").write_text(json.dumps(model, indent=2, ensure_ascii=False)+"\n")
    pdf = Canvas(str(output/"architecture.pdf"), pagesize=(W, H), invariant=1, pageCompression=1)
    pdf.setTitle(f"OpenMHD-RS | Software architecture | {label} {version}")
    pdf.setAuthor("OpenMHD-RS")
    pdf.setSubject("Cargo workspaces, software flow and Rust source index")
    plates = [overview(pdf, data, version), matrix(pdf, data, version), *flows(pdf, data, version)]
    trees(pdf, data, version)
    plates.append(connections(pdf, data, version))
    pdf.save()
    for name, svg in zip(("architecture", "dependencies", "mhd", "gravity", "execution", "connections"), plates):
        ElementTree.fromstring(svg)
        (output/(name+".svg")).write_text(svg+"\n", encoding="utf-8")
    page = (HERE/"explorer.html").read_text(encoding="utf-8")
    raw = json.dumps(model, separators=(",", ":"), ensure_ascii=False).replace("<", r"\u003c")
    html = page.replace("__INVENTORY__", raw).replace("__PLATES__", "".join(
        f'<section class="plate" id="v{i}" {"hidden" if i else ""}>{svg}</section>'
        for i, svg in enumerate(plates)))
    (output/"architecture.html").write_text(html, encoding="utf-8")
    print(version, label, dict(counts), "HTML bytes", len(html.encode()))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=HERE.parents[1])
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--label")
    args = cli.parse_args()
    generate(args.root.resolve(), args.output.resolve(), args.label)
