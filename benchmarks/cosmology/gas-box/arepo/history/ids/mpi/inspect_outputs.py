"""Print checked native and sidecar hashes for the archived MPI outputs."""
from hashlib import sha256
import gzip
import json
from pathlib import Path
import sys
import tempfile

base = Path(__file__).resolve().parent
sys.path.insert(0, str(base.parent))
import numpy as np
from reader import audit
from track import require


def inspect(case, inventory, root):
    control = inventory["controls"][case]
    snapshot = next(k for k in control["outputs"] if k.startswith("a-") and k.endswith(".bin"))
    for name in (snapshot, snapshot + ".ids"):
        record = inventory["archives"][case + "/" + name]
        packed = (base / record["file"]).read_bytes()
        require(sha256(packed).hexdigest() == record["gzip_sha256"], "packed hash")
        data = gzip.decompress(packed)
        require(sha256(data).hexdigest() == control["outputs"][name], "native or companion hash")
        (root / name).write_bytes(data)
    row = audit(root / snapshot)
    require(row == inventory["reader"][case], "reader result")
    return dict(case=case, step=row["steps"], changed_rows=row["changed_rows"],
                native=control["outputs"][snapshot], companion=control["outputs"][snapshot+".ids"])


def sites(raw):
    """Align the manufactured lattice by the original cubic cell, never by file row."""
    g = np.frombuffer(raw, "<f8", count=4096*16, offset=48).reshape(-1, 16)
    p = g[:, :3]
    index = np.rint(p / (50/16) - 0.25).astype(int) % 16
    i = index @ [1, 16, 256]
    require(np.array_equal(np.sort(i), np.arange(4096)), "not one site per original cell")
    return p[np.argsort(i)]


def steering(regular, initial, angle, collapse):
    shift = np.where(np.arange(4096) % 2, -1, 1) * (5/16 * 50/16)
    ref = sites(regular).copy()
    ref[:, 0] += shift
    expected = (np.arange(4096) % 16 + 0.25) * 50/16
    require(np.array_equal(sites(initial)[:, 0], expected + shift), "initial offset")
    a, c = sites(angle), sites(collapse)
    def summary(sites):
        inward = (ref[:, 0] - sites[:, 0]) * np.sign(shift)
        return dict(inward=int((inward > 0).sum()), mean=float(inward.mean()),
                    minimum=float(inward.min()), maximum=float(inward.max()))
    return dict(angle=summary(a), collapse=summary(c),
                sites_differing=int((a != c).any(axis=1).sum()),
                max_x_difference=float(abs(a[:, 0]-c[:, 0]).max()))


if __name__ == "__main__":
    inventory = json.loads((base / "workflows.json").read_text())
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        origin = base.parent / "evidence" / "a-0.0156.bin.gz"
        (root / origin.stem).write_bytes(gzip.decompress(origin.read_bytes()))
        for case in ("directon", "angleon", "direct2", "angle2"):
            print(json.dumps(inspect(case, inventory, root)))
        regular = (root / "a-0.0157.bin").read_bytes()
        for name in ("a-0.0156.bin", "a-0.0156.bin.ids", "restart.bin", "restart.bin.ids"):
            data = gzip.decompress((base / "wide" / "make" / (name + ".gz")).read_bytes())
            source = inventory["controls"]["wide-make"]["outputs"]
            require(sha256(data).hexdigest() == source["wide-"+name], "wide input hash")
            (root / name).write_bytes(data)
        for name in ("a-0.0156.bin", "restart.bin"):
            require(audit(root / name) == inventory["reader"]["wide-"+name], "wide input")
        states = []
        for case in ("wide-angle", "wide-collapse"):
            print(json.dumps(inspect(case, inventory, root)))
            states.append((root / "a-0.0157.bin").read_bytes())
        metrics = steering(regular, (root / "a-0.0156.bin").read_bytes(), *states)
        print(json.dumps(metrics))
