"""Check every printed physical byte across builds and all bytes within a build."""
import hashlib
import json
import lzma
from pathlib import Path
import re
import subprocess
import sys


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def require(ok, label):
    if not ok:
        raise ValueError(label)


def split(raw):
    body, separator, last = raw.rpartition(b"\n")
    require(separator and not last and body.count(b"\nMATCH ") == 1, "terminal marker")
    prefix, _, code = body.rpartition(b"MATCH ")
    require(prefix.endswith(b"\n") and re.fullmatch(b"[0-9a-f]{64}", code), "native digest")
    return prefix, code.decode("ascii")


def compare_builds(prior, repeat, current):
    require(current == repeat, "same-build bytes")
    first, a = split(prior)
    second, b = split(current)
    require(a != b, "expected distinct build identities")
    require(first == second, "physical trace changed")
    return dict(prior=digest(prior), prior_native=a, current=digest(current),
                current_native=b, physical=digest(first), repeat=digest(repeat))


def main(driver, plan, output):
    from execute import run
    from sample import CASES, SOURCE
    info = json.loads(plan.read_bytes())
    cfg = info["settings"]
    case, n = cfg["case"], cfg["level"]
    require(case in CASES and "d16" not in case and n in (1, 2), "control case")
    require(cfg["source"] == SOURCE and digest(driver.read_bytes()) == cfg["binary"], "release")
    prior = lzma.decompress((plan.parent/"prior.xz").read_bytes())
    require(info["prior"] == digest(prior), "old release output")
    require(prior.startswith(f"WAVE {case} {n} ".encode()), "prior identity")
    if n == 1:
        reference = lzma.decompress((plan.parent/"rejected.xz").read_bytes())
        require(digest(reference) == info["rejected"], "rejected control")
    else:
        require(info["rejected"] is None, "unexpected failed H/2 run")
        p = subprocess.run([str(driver.resolve()), "smooth", case, "2", "4"],
                           capture_output=True, timeout=1200, check=True)
        require(not p.stderr, "unexpected repeat stderr")
        reference = p.stdout
    # The driver still enforces the full SHA-256 over this build's trace.
    cfg["control"] = digest(reference)
    settings = plan.parent/"repeat-settings.json"
    with settings.open("x") as f:
        print(json.dumps(cfg, sort_keys=True, indent=2, allow_nan=False), file=f)
    run(driver, settings, output)
    current = lzma.decompress((output/"trace.xz").read_bytes())
    comparison = compare_builds(prior, reference, current)
    with (output/"comparison.json").open("x") as f:
        print(json.dumps(comparison, sort_keys=True, allow_nan=False), file=f)


if __name__ == "__main__":
    main(*(Path(arg) for arg in sys.argv[1:]))
