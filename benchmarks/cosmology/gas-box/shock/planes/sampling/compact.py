"""Apply the unchanged cold limits to the compact control and report velocity ringing."""
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile

from compare import BASE, HERE, trajectories

sys.path.insert(0, str(BASE))
import cold

manifest = HERE / "compact-provenance.json"


def replay():
    with tempfile.TemporaryDirectory() as folder:
        for path in (HERE/"layers").glob("compact-*.txt.gz"):
            (Path(folder)/path.stem).write_bytes(gzip.decompress(path.read_bytes()))
        current = cold.compare(Path(folder), "compact", manifest)
    old = json.loads((BASE/"curvature.json").read_bytes())["curvature"]
    diagnostics = {}
    for law, series, folder in (("compact", current, HERE), ("curvature", old, BASE)):
        for case, info in series["cases"].items():
            n = int(case.split("-")[0])
            name = f"{law}-{case}"
            diagnostics[name] = dict(trajectories(folder/"layers"/(name+".txt.gz"), n, info,
                                                  variation=True))
    return dict(compact=current, diagnostics=diagnostics,
                reference_sha256=sha256(cold.REFERENCE.read_bytes()).hexdigest())


if __name__ == "__main__":
    print(json.dumps(replay(), indent=1, allow_nan=False))
