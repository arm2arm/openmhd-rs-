"""Post hoc decomposition of magnetic energy in the two archived fixed-grid crossings."""
from hashlib import sha256
import json
import math
import sys

from full import FRAMES, HERE, PINS, SHORT, TUBE, require

sys.path.insert(0, str(SHORT))
import rectangular as rect


def split_energy(grid, step, seed, rows):
    """The uniform advection shifts every saved frame by whole cells."""
    shift, rem = divmod(step, 64)
    require(not rem and len(seed) == len(rows) == grid.COUNT, "nonintegral translation or missing cells")
    reference = []
    for i in range(grid.COUNT):
        x, y, z = grid.position(i)
        reference.append(seed[grid.index(x-shift, y-shift, z-2*shift)])
    actual = [q[12:15] for q in rows]
    error = [tuple(x-y for x, y in zip(a, b)) for a, b in zip(actual, reference)]

    def dot(left, right):
        return math.fsum(x*y for a, b in zip(left, right) for x, y in zip(a, b))

    def axial(field):
        return [((2*z-x)/math.sqrt(5),) for x, _, z in field]

    def transverse(field):
        return [((2*x+z)/math.sqrt(5), y) for x, y, z in field]

    norm = dot(seed, seed)
    require(dot(reference, reference) == norm > 0, "translation changed the initial norm")

    def terms(old, delta, new):
        linear, quadratic = 2*dot(old, delta)/norm, dot(delta, delta)/norm
        change = (dot(new, new)-dot(old, old))/norm
        return dict(linear=linear, quadratic=quadratic, net=change, residual=change-(linear+quadratic))

    total = terms(reference, error, actual)
    along = terms(axial(reference), axial(error), axial(actual))
    across = terms(transverse(reference), transverse(error), transverse(actual))
    return dict(step=step, time=step*grid.DT, total=total, axial=along, transverse=across,
                component_residual={k: total[k]-along[k]-across[k] for k in ("linear", "quadratic", "net")},
                relative_vector_rms=math.sqrt(total["quadratic"]),
                energy_over_initial=dot(actual, actual)/norm,
                translated_vector_l1_over_scale=math.fsum(math.dist(a, b) for a, b in zip(actual, reference))
                / (grid.COUNT*grid.FIELD))


def read(fine):
    grid = rect.FINE if fine else rect.COARSE
    folder = HERE/"rows" if fine else TUBE/"crossing"
    key = "fixed-32" if fine else "fixed"
    saved = HERE/"fixed.json" if fine else folder/"summary.json"
    tag = ("cab592e8eafe67e57086dc3b58ea6b50c4f84c32ed59df6d6fc7b28f50c9320c" if fine
           else PINS["crossing/summary.json"])
    require(sha256(saved.read_bytes()).hexdigest() == tag, "changed fixed-grid results")
    report = json.loads(saved.read_bytes())["cases"][key]
    receipt = json.loads((folder/"provenance.json").read_bytes())["runs"][key]
    require(receipt["archived_sha256"] == report["archived_sha256" if fine else "sha256"], "archive binding")
    last = 64*grid.N
    frames = FRAMES if fine else tuple(range(0, last+1, 64))
    history = []
    with rect.packet((folder/(key+".txt.gz")).read_bytes(), receipt) as stream:
        header = "INCLINED_RECTANGULAR_V1" if fine else "INCLINED_TUBE_V1"
        dt, = grid.record(stream, [header, "fixed", str(grid.N), str(last)], 1)
        require(dt == grid.DT, "wrong clock")
        for step in range(last+1):
            if step:
                for stage in range(2):
                    grid.record(stream, ["S", str(step), str(stage)], 5)
                    if fine:
                        rect.fourier(stream, step, stage)
            if step not in frames:
                continue
            rows = grid.frame(stream, "fixed", step)
            if not step:
                seed = [q[12:15] for q in rows]
            history.append(split_energy(grid, step, seed, rows))
        grid.record(stream, ["END", str(last)], 0)
        require(not stream.read(), "trailing records")
    require(len(history) == len(report["history"]), "frame inventory")
    for row, original in zip(history, report["history"]):
        require(row["time"] == original["time"] and row["step"] == original["step"]
                and row["energy_over_initial"] == original["energy_over_initial"], "changed magnetic energy")
    require(math.isclose(history[-1]["translated_vector_l1_over_scale"],
                         report["translated_initial_vector_l1_over_scale"], rel_tol=1e-14), "translated endpoint")
    residuals = [abs(error) for row in history for error in
                 [row["total"]["residual"], row["axial"]["residual"], row["transverse"]["residual"],
                  *row["component_residual"].values()]]
    return dict(workflow=receipt["name"], native_sha256=receipt["output_sha256"],
                history=history, max_abs_residual=max(residuals))


if __name__ == "__main__":
    print(json.dumps({str(n): read(n == 32) for n in (16, 32)}, sort_keys=True, indent=2, allow_nan=False))
