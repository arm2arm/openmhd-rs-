"""Audit common epochs of native32 and local32 in the archive directory."""
import hashlib
import json
from pathlib import Path

here = Path(__file__).resolve().parents[1]


def verify(folder, trace, history):
    root = Path(folder)
    assert (root / "history.tsv").read_bytes() == (here / history).read_bytes()
    archive = json.loads((here / trace).read_text())
    epochs = archive if isinstance(archive, list) else archive["epochs"]
    assert len(epochs) >= 9
    for entry in epochs[:9]:
        for name, digest in entry["sha256"].items():
            if name.endswith((".bin", ".field")):
                assert hashlib.sha256((root / name).read_bytes()).hexdigest() == digest
    lines = (root / "history.tsv").read_text().splitlines()
    rows = {line.split()[0]: list(map(float, line.split())) for line in lines}
    assert len(rows) == len(lines)
    return rows


wide = verify("native32", "baseline.json", "../rows/magnetic-32-history.tsv")
local = verify("local32", "local-trace.json", "history-32.tsv")
print("a step baseline_step peak_factor rms_factor pressure_factor fallbacks")
for a, trial in local.items():
    if a not in wide:
        print(a, int(trial[1]), "-", "-", "-", "-", int(trial[25]))
        continue
    base = wide[a]
    print(a, int(trial[1]), int(base[1]), f"{trial[16]/base[16]:.9g}",
          f"{(trial[13]/base[13])**0.5:.9g}", f"{trial[19]/base[19]:.9g}",
          int(trial[25]))
