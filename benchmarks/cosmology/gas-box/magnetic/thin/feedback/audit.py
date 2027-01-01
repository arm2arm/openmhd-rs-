"""Replay a material trial from small records. Requires the thin/ readers."""
import json
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from decide import compare
from trace import ROWS, digest


def read(path):
    return json.loads(path.read_text())


def audit(root):
    original = read(HERE.parent / "baseline.json")
    stopped = read(HERE.parent / "local-trace.json")["epochs"]
    trace = read(root / "trace.json")
    history = np.loadtxt(root / "history.tsv")
    assert history.shape[1] == 26 and np.isfinite(history).all()
    assert history[0, 0] == 1/64 and history[0, 1] == 0
    assert np.all(np.diff(history[:, :2], axis=0) > 0)
    epochs = trace if isinstance(trace, list) else trace["epochs"]
    assert 1 <= len(epochs) <= 13
    for new, old in zip(epochs, original[:len(epochs)], strict=True):
        assert new["a"] == old["a"] and new["reference_a"] == old["reference_a"]
        np.testing.assert_allclose(new["mean"], [0, 0, 1], rtol=1e-12)
        for key in old["sha256"]:
            if key.endswith(".hdf5"):
                assert new["sha256"][key] == old["sha256"][key]
        for x, y in zip(new["bins"], old["bins"], strict=True):
            assert x["n"][1:] == y["n"][1:]
            for key in ("arepo", "frozen"):
                assert x.get(key) == y.get(key)
        printed, = history[history[:, 1] == new["step"]]
        assert abs(printed[0] - new["a"]) < 5.1e-7
        np.testing.assert_allclose(printed[[14, 15, 16]] / 1e-14,
                                   [new[k] for k in ("volume_mean", "mass_mean", "peak")], rtol=1e-8)
    initial = read(root / "initial.json")
    name = "a-0.0156.bin"
    assert initial["sha256"] == [x[0]["sha256"][name] for x in (original, epochs)]
    print("Initial gas state matches 8168", initial["sha256"][1] == stopped[0]["sha256"][name])
    print("Verified epochs, references and printed field summaries", len(epochs))
    result = root / "result.json"
    if len(epochs) < 13:
        assert not trace["complete"] and not trace["admission"] and not result.exists()
        assert history[-1, 0] < 1
        assert "stronger than what its damping was tested with" in (root / "stop.txt").read_text()
        print("Incomplete, no admission", history[-1, [0, 1, 19]])
        return
    saved = read(result)
    current = json.loads(json.dumps(compare(32, saved["field"], history), allow_nan=False))
    assert all(value == saved[key] for key, value in current.items())
    for name, value in saved["sha256"].items():
        if name == "history.tsv":
            assert value == digest(root / name)
        elif name.endswith(".json"):
            assert value == digest(ROWS / name)
        else:
            assert value == (epochs[0] if "0.0156" in name else epochs[-1])["sha256"][name]
    print("Verified endpoint, internal checks and all comparisons", saved["passed"])


if __name__ == "__main__":
    audit(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE)
