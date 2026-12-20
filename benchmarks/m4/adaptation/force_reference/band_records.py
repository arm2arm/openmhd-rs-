"""Reader for per-cell forces and potentials at previously archived closes."""
from math import fsum, isfinite
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_owners import require


def read_bands(data, side, counts):
    rows = iter(data.decode("ascii").splitlines())

    def take(*key):
        fields = next(rows, "").split()
        require(fields[:len(key)] == list(map(str, key)), "band order or identity")
        values = list(map(float, fields[len(key):]))
        require(all(map(isfinite, values)), "nonfinite band data")
        return values

    frames = []
    for index, count in enumerate(counts):
        frame = {}
        for law in ("volume", "transport"):
            for k in sorted({1, side//2-1}):
                for window in ("Raw", "Compensated"):
                    energy, diagonal = take("BAND", index, law, k, window)
                    field = [take("MODE", i) for i in range(count+64)]
                    require(all(len(r) == 4 for r in field), "force and potential")
                    frame[law, k, window] = energy, diagonal, field
        frames.append(frame)
    require(next(rows, None) is None, "trailing measurements")
    return frames


def check_sums(values, mass):
    """Forces sum to zero. Mass derivatives give twice the binding energy."""
    energy, diagonal, field = values
    sums = [fsum(m*x for m, x in zip(mass, column, strict=True))
            for column in zip(*field, strict=True)]
    require(max(map(abs, sums[:3])) <= 1e-10, "net force")
    require(abs(sums[3]-2*(energy-diagonal)) <= 1e-10, "mass derivative")
