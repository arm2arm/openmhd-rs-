"""Generate a small periodic mixed-clock box and run its synchronized restart controls."""
import csv
import math
from pathlib import Path
import subprocess
import sys

N = 16
EPS = 1.0 / (50 * N)
BOX = 1.0
OMEGA_M = 0.3
H0 = G = 1.0
MASS = 3 * OMEGA_M * H0**2 / (8 * math.pi * G)


def generate(path):
    with path.open("x") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow("id mass x y z vx vy vz".split())
        for i in range(N**3):
            cell = [i % N, i // N % N, i // N**2]
            x = [(c + 0.5 + 0.125 * math.sin((i*3+k)*1.23456789))/N for k, c in enumerate(cell)]
            if i < 2:
                x = [0.998 + 0.004*i, 0.025, 0.04]
            m = (0.75 if i % 2 == 0 else 1.25) * MASS / N**3
            writer.writerow([i+1, m, *x, 0.001*math.sin(i), 0.002*math.cos(3*i), 0.003*math.sin(5*i)])


def run(exe, threads, lanes, source, start, epochs, output):
    path = Path(output + ".epochs")
    path.write_text(" ".join(map(str, epochs)) + "\n")
    args = [exe, "--threads", str(threads), "--treepm-quadrupole", str(EPS), "0.3"]
    if lanes:
        args += ["--tree-lanes", str(lanes)]
    args += ["--block-step", "0.001", "8", str(source), str(BOX), str(2*N), str(OMEGA_M),
             str(H0), str(G), str(start), "0.005", str(path), output]
    subprocess.run(args, check=True, timeout=360)


if __name__ == "__main__":
    exe, mode = sys.argv[1:]
    if mode == "restart":
        run(exe, 1, 144, "../team/live/particles-0001.csv", 1.004, [1.008], "live")
    else:
        generate(Path("input.csv"))
        workers, width = {"plain": (1, 0), "single": (1, 144), "team": (4, 144)}[mode]
        run(exe, workers, width, "input.csv", 1., [1.004, 1.008], "live")
    print("FINISHED", mode)
