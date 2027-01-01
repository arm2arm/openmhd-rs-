"""Descriptive change at the persistent peak, using one final direction throughout."""
from math import hypot, isclose
from review import compare, parse

_, matched = compare()
assert matched
steps, checks, cells, terms = parse()
assert {peak for _, _, peak in checks.values()} == {15822}
last = len(steps)
axis = terms[last, "NN"][-3:]


def project(seq, k):
    return sum(a*b for a, b in zip(axis, terms[seq, k][-3:])) / hypot(*axis)


print("At row 15822 along final NN, term, initial, final, change in seeds")
change = {}
for k in ["WW", "WN", "NW", "NN", "Iw", "Cw", "X", "total"]:
    x, y = project(0, k), project(last, k)
    change[k] = y - x
    print(k, f"{x:.10f} {y:.10f} {change[k]:.10f}")
assert isclose(change["NN"], sum(change[k] for k in ("WW", "Iw", "Cw", "X")), abs_tol=1e-10, rel_tol=0)
assert isclose(change["total"], change["NN"] - change["WW"], abs_tol=1e-10, rel_tol=0)
print("NN magnitude change", terms[last, "NN"][1] - terms[0, "NN"][1])
