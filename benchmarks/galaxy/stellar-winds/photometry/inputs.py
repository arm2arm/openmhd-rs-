"""Fetch only external photometry references, into a caller-selected cache."""
import argparse
import csv
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

from common import verify

VIZIER = ("https://vizier.cfa.harvard.edu/viz-bin/asu-tsv?"
          "-source=J/ApJ/703/1569/table3&Name=NGC%203184&-out.all")
SDSS = "https://www.sdss2.org/dr6/instruments/imager/filters/"
STANDARDS = "https://www.bruzual.org/bc03/src.tgz"
HASHES = {
    "g.dat": "238edfa6c0a4cb2f643621be2fb45488f15f92f626995469ac493ae44abca3f3",
    "r.dat": "088496c1c911b23897cd71e61c9f76bde15541bd65c0132c51baccd0e4170df4",
    "i.dat": "62291bba0281c534ded1da20e0685bc7fd131af637ef48621b53dce588928e82",
    "ngc3184.csv": "7000aceeb00f92c0a9803afcd7d633217f217820242ee6753a98b3ac6b2270a9",
    "src.tgz": "21e71a72f4587bc553e312b9883d80cec803701140d73f6966e729617d795402",
}


def profile(raw):
    """Hash the measurements, excluding query timestamps and generated record IDs."""
    lines = [line for line in raw.decode().splitlines() if line and not line.startswith("#")]
    records = csv.DictReader([lines[0], *lines[3:]], delimiter="\t")
    out = []
    for row in records:
        name, r = row["Name"].strip(), int(row["Arad"])
        if name != "NGC 3184":
            raise ValueError(f"unexpected galaxy {name}")
        if r <= 192:
            values = [float(row[f]) for f in ("g", "e_g", "r", "e_r", "i", "e_i")]
            out.append(f"{name},{r}," + ",".join(f"{v:.2f}" for v in values) + "\n")
    return "".join(out).encode()


def fetch(dest):
    dest.mkdir(parents=True, exist_ok=True)
    for name, expected in HASHES.items():
        path = dest / name
        if not path.exists():
            url = {"ngc3184.csv": VIZIER, "src.tgz": STANDARDS}.get(name, SDSS + name)
            with urlopen(url, timeout=60) as response:
                raw = response.read()
            if name == "ngc3184.csv":
                raw = profile(raw)
            if sha256(raw).hexdigest() != expected:
                raise ValueError(f"unexpected response for {name}, review the upstream release")
            with path.open("xb") as f:
                f.write(raw)
        print(name, verify(path, expected).stat().st_size)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dest", type=Path)
    fetch(parser.parse_args().dest)
