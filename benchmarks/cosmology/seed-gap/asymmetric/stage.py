"""Private archive of the original probe with one dark particle displaced."""

import hashlib
from pathlib import Path
import runpy
import sys


def stage(dest):
    original = Path(__file__).resolve().parents[1] / "stage.py"
    runpy.run_path(str(original))["stage"](dest)
    path = dest / "apps/openmhd-mpi/examples/cosmic-stars-mpi.rs"
    text = path.read_text()
    before = """            if i % 4 == 1 {
                position[0] += 0.02 * width;
            }"""
    if text.count(before) != 1:
        raise ValueError("unexpected lattice generator")
    after = before + """
            if i == 1 {
                let dx = width / side as f64;
                assert_eq!(position, [6.46875, 2.34375, 2.34375]);
                position[0] += dx / 8.;
                position[1] -= dx / 4.;
                position[2] -= 3. * dx / 8.;
                assert_eq!(position, [6.859375, 1.5625, 1.171875]);
            }"""
    path.write_text(text.replace(before, after))
    print("displaced_driver", hashlib.sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
