"""Check the registered material translation tests against the 8168 probe."""
from math import isfinite
from pathlib import Path
import sys


def parse(path):
    static, boosts = path.read_text().split("case local speed step ")
    archive = {}
    for line in static.splitlines()[1:]:
        name, fit, *row = line.split()
        assert len(row) == 10 and all(isfinite(float(x)) for x in row)
        assert (name, fit) not in archive
        archive[name, fit] = row
    tests = {}
    for line in boosts.splitlines()[1:]:
        case, local, speed, step, *row = line.split()
        key = case, local, int(speed), int(step)
        assert key not in tests
        assert len(row) == 7 and all(isfinite(float(x)) for x in row)
        tests[key] = row
    return archive, tests


original, control = parse(Path(__file__).with_name("probe.txt"))
static, current = parse(Path(sys.argv[1]))
assert len(static) == 18 and static == {
    key: row for key, row in original.items() if key[0].startswith("native32/")
}
expected = {
    (case, local, speed, step)
    for case in ("parallel", "transverse", "archive")
    for local in ("false", "true")
    for speed in (0, 1)
    for step in (0, 1, 16, 32, 64, 96) if case != "archive" or step <= 32
}
assert current.keys() == control.keys() == expected
for key, row in current.items():
    case, local, speed, step = key
    assert int(row[-1]) == 0
    if local == "false" or step == 0:
        assert row == control[key], key
    else:
        assert 0 <= float(row[-2]) < 1e-10, key
print("Matched all 18 static readouts and all original wide controls.")
for case in ("parallel", "transverse", "archive"):
    peak = max(float(row[-2]) for key, row in current.items() if key[:2] == (case, "true"))
    print(case, "maximum material RMS field change", peak)
