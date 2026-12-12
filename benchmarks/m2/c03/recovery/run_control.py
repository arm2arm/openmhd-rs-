"""One REANA C03 cross-profile control for a specified fixture and chart."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess


def sha(b):
    return hashlib.sha256(b).hexdigest()


spec = json.loads(Path("control.json").read_bytes())
data = gzip.decompress(Path("driver.gz").read_bytes())
assert sha(data) == spec["binary_sha256"]
exe = Path("driver").absolute()
exe.write_bytes(data)
exe.chmod(0o755)
lib = Path("math/libm.so.6").absolute()
lib.parent.mkdir()
lib.write_bytes(gzip.decompress(Path("runtime.gz").read_bytes()))
assert sha(lib.read_bytes()) == spec["libm"]
env = dict(os.environ, LD_LIBRARY_PATH=str(lib.parent))
mapping = subprocess.check_output(["ldd", exe], env=env, text=True)
assert str(lib) in mapping and "not found" not in mapping
targets = []
if spec["targets"] != "-":
    raw = gzip.decompress(Path("target.gz").read_bytes())
    assert sha(raw) == spec["targets"].split(":")[1]
    Path("targets.txt").write_bytes(raw)
    targets = ["--targets", "targets.txt"]
base = ["--projected-initial-v1"]
method = [spec["flag"]]
cold = method == ["--cartesian-cold-hlld-v1"]
resolved = method == ["--cartesian-resolved-hlld-v1"]
guide = method == ["--cartesian-guide-hlld-v1"]
slip = method == ["--cartesian-slip-hlld-v1"]
centered = method in (["--cartesian-centered-hlld-v1"], ["--cartesian-drift-hlld-v1"])
comparison = ["--cartesian-slip-hlld-v1" if centered else
              "--cartesian-guide-hlld-v1" if slip else
              "--cartesian-resolved-hlld-v1" if guide else
              "--cartesian-cold-hlld-v1" if resolved else
              "--cartesian-mass-frame-v1" if cold else "--cartesian-adaptive-hlld-v1"]
calls = []


def invoke(profile, action, tail=(), continuation=False, expect=True):
    args = base + profile + targets + [action, spec["fixture"], "8", "1" if continuation else "2", spec["motion"]]
    if action != "initial":
        args += [str(spec["end"]), "4"]
    args.extend(tail)
    p = subprocess.run([exe, *args], env=env, capture_output=True, timeout=320)
    calls.append(dict(args=args, status=p.returncode, stdout=sha(p.stdout), stderr=p.stderr.decode()))
    if expect and p.returncode:
        raise RuntimeError(p.stderr.decode())
    if not expect:
        assert p.returncode and b"checkpoint belongs to a different C03 evolution case" in p.stderr
        assert not Path("wrong.bin").exists()
    return p.stdout


try:
    initial = invoke([], "initial")
    original = invoke([], "evolve")
    control = invoke(comparison, "evolve")
    full = invoke(method, "evolve")
    first = invoke(method, "segment", ["1", "one.bin"])
    invoke(comparison, "resume", ["3", "one.bin", "wrong.bin"], True, False)
    last = invoke(method, "resume", ["3", "one.bin", "end.bin"], True)
    direct = invoke(method, "segment", ["4", "direct.bin"])
    assert full.count(b"\nSTAGE ") == 8 and full.count(b"\nCELL ") == 512
    assert full == first + last == direct
    assert Path("end.bin").read_bytes() == Path("direct.bin").read_bytes()
    spec["checkpoint_sha256"] = sha(Path("direct.bin").read_bytes())
    spec["initial_match"] = sha(initial) == spec["initial_sha256"]
    spec["baseline_match"] = sha(original) == spec["trace_sha256"]
    spec["same_solution"] = full.split(b" ", 1)[1] == control.split(b" ", 1)[1]
    if slip or centered:
        if spec["motion"] != "rigid-rest" and spec["targets"] == "-":
            assert spec["same_solution"]
    elif guide:
        assert spec["same_solution"] == (spec["fixture"] != "periodic-blast-v1")
    elif resolved:
        if spec["targets"] != "-":
            assert not spec["same_solution"]
    elif cold:
        if spec["targets"] != "-":
            assert spec["same_solution"]
        if spec["fixture"] == "periodic-blast-v1":
            assert not spec["same_solution"]
    else:
        assert spec["same_solution"] == (spec["targets"] == "-")
    spec["restart_passed"] = True
    Path("direct.gz").write_bytes(gzip.compress(full, mtime=0))
except Exception as error:
    spec["error"] = repr(error)
    spec["restart_passed"] = False
    Path("direct.gz").write_bytes(gzip.compress(b"", mtime=0))
spec["commands"] = calls
Path("control-result.json").write_text(json.dumps(spec, indent=2) + "\n")
