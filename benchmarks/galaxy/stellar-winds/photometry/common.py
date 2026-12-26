"""Input provenance shared by the opt-in stellar photometry reductions."""
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import platform
import sys

HERE = Path(__file__).resolve().parent
WIND = HERE.parent
sys.path.insert(0, str(WIND))
try:
    import light
    import dust
    import sightlines
    import starlight
finally:
    sys.path.pop(0)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify(path, expected):
    if digest(path) != expected:
        raise ValueError(f"{path.name} differs from the reference, expected {expected}")
    return path


def provenance(inputs, scripts, packages=()):
    parents = [WIND / f"{m}.py" for m in
               ("dust", "light", "measure", "sightlines", "starlight", "drawing")]
    parents.append(WIND.parent / "bar/orbits.py")
    files = [*parents, Path(__file__), *(HERE / s for s in scripts)]
    return dict(python=platform.python_version(), machine=platform.machine(),
                versions={p: version(p) for p in ("numpy", "scipy", "matplotlib", "pillow", *packages)},
                source_sha256={str(p.relative_to(WIND.parent)): digest(p) for p in files},
                input_sha256={name: digest(path) for name, path in inputs.items()})


def write_json(path, report):
    path.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
