"""Instrument a private source archive, without editing the checkout."""

import hashlib
from pathlib import Path
import subprocess
import sys

SOURCE = "3b82cb88c1fc29a8b950a43761cd403c3e493454"


def stage(dest):
    dest.mkdir(parents=True, exist_ok=False)
    archive = subprocess.check_output([
        "git", "archive", "--format=tar.gz", SOURCE, "Cargo.toml", "Cargo.lock",
        "rust-toolchain.toml", "apps", "crates",
    ])
    subprocess.run(["tar", "xzf", "-", "-C", dest], input=archive, check=True)
    print("archive", hashlib.sha256(archive).hexdigest())
    src = dest / "crates/galaxy-sim/src"
    observer = Path(__file__).with_name("probe.rs")
    (src / "cosmic/seed_gap.rs").write_bytes(observer.read_bytes())
    cosmic = src / "cosmic.rs"
    text = cosmic.read_text()
    edits = [
        ("mod adapt;", "mod adapt;\nmod seed_gap;"),
        ("let all = matter(&(0..count).collect::<Vec<_>>())?;",
         "let all = matter(&(0..count).collect::<Vec<_>>())?;\n"
         "                if self.a == 0.01 { seed_gap::symmetry(self, &all); }"),
        ("let mut potentials = long.potential;",
         "let pm = long.potential.clone();\n"
         "                let mut short = vec![0.; all.len()];\n"
         "                let mut potentials = long.potential;"),
        ("potentials[row[0] as usize] += row[4];",
         "potentials[row[0] as usize] += row[4];\n"
         "                    short[row[0] as usize] = row[4];"),
        ("seed_site = Some(model.minimum(self, &all, &potentials)?);",
         "seed_site = Some(model.minimum(self, &all, &potentials)?);\n"
         "                seed_gap::record(self, model, &all, &pm, &short, &potentials, seed_site.unwrap());"),
    ]
    for before, after in edits:
        if text.count(before) != 1:
            raise ValueError(before)
        text = text.replace(before, after)
    cosmic.write_text(text)
    for path in [cosmic, src / "cosmic/seed_gap.rs",
                 dest / "apps/openmhd-mpi/examples/cosmic-stars-mpi.rs",
                 dest / "apps/openmhd-mpi/examples/cosmic_stars/active.rs"]:
        print(path.relative_to(dest), hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
