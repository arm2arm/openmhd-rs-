"""Bind a recovery comparison to one solver release and the original physical rules."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[4]


RECORDS = {
    "--cartesian-resolved-hlld-v1": "selection.json",
    "--cartesian-guide-hlld-v1": "selection-guide.json",
    "--cartesian-slip-hlld-v1": "selection-slip.json",
    "--cartesian-centered-hlld-v1": "selection-centered.json",
    "--cartesian-drift-hlld-v1": "selection-drift.json",
}


def check(controls):
    if controls["flag"] not in RECORDS:
        raise ValueError("unregistered C03 comparison profile")
    selection = json.loads(Path(__file__).with_name(RECORDS[controls["flag"]]).read_bytes())
    if selection["schema"] != "openmhd-c03-recovery-selection-v1":
        raise ValueError("unrecognized selection version")
    if not controls["passed"] or any(selection[k] != controls[k] for k in (
        "build", "flag", "libm_sha256", "wave_sha256", "archive_sha256"
    )):
        raise ValueError("expected one selected REANA build and arithmetic environment")
    for path, pin in selection["pins"].items():
        if hashlib.sha256((ROOT / path).read_bytes()).hexdigest() != pin:
            raise ValueError(f"unrecognized C03 criteria or reader at {path}")
    return selection
