"""Install the geometric experiment in the private overlay of the archived solver."""
import argparse
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/"midpoint"))
from prepare import prepare


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("target", type=Path)
    opt = cli.parse_args()
    prepare(opt.target)
    (opt.target/"crates/cosmology/src/block/midpoint.rs").write_bytes((HERE/"geometry.rs").read_bytes())
