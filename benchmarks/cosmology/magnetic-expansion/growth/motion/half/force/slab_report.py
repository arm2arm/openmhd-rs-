"""Evaluate the slab integral on the same initial catalogue as the point sum."""
import json
from math import fsum

from measure import HERE, catalogue, controls, report, require
from opening import mode
from slab import exchange


def planes(n, data, gas):
    counts, centres = [], []
    for i in range(n):
        plane = data[i::n]
        x, m = plane[0][0][0], plane[0][1]
        require(len(plane) == n*n, "plane count")
        for j, (pos, mass) in enumerate(plane):
            shift = .5 if gas else 0.
            expected = ((i+shift)/n if gas else x, (j % n+shift)/n, (j//n+shift)/n)
            require(max(abs(a-b) for a, b in zip(pos, expected, strict=True)) < 1.e-14
                    and abs(mass/m-1.) < 1.e-14, "transverse uniformity")
        counts.append(fsum(mass for _, mass in plane))
        centres.append(x)
    return counts, centres


def compare():
    controls("slab-controls.json", ("opening.py", "slab.py", "test_slab.py"), "Slab", 4)
    point = report()
    require(point == json.loads((HERE/"response.json").read_bytes()), "point replay")
    result = {}
    for n in (8, 16):
        data, _, _ = catalogue(n)
        gm, gas_x = planes(n, data[:n**3], True)
        dm, dark_x = planes(n, data[n**3:], False)
        gas, dark = exchange(gm, dm, dark_x)
        net = abs(fsum(g*m for g, m in zip(gas+dark, gm+dm, strict=True)))
        require(net < 1.e-14, "slab net force")
        original = point["by_resolution"][str(n)]["projections"]
        rows = {"net_force": net}
        for target, source, xs, acceleration in (
                ("gas", "dm", gas_x, gas), ("dm", "gas", dark_x, dark)):
            same = original[target][target]
            cross = mode(xs, acceleration)
            rows[target] = dict(point_same=same, point_cross=original[target][source],
                                point_sum=original[target]["sum"], volume_cross=cross,
                                mixed_sum=same+cross,
                                continuum_cross=point["continuum"][source],
                                continuum_sum=point["continuum"]["sum"])
        result[str(n)] = rows
    return result


if __name__ == "__main__":
    print(json.dumps(compare(), sort_keys=True, indent=2, allow_nan=False))
