"""Check the frozen C02 catalog and receipt, then run the acquired native executable."""
import hashlib
import json
from pathlib import Path

def verify_catalog(case, catalog, receipt_bytes):
    origin = json.loads(receipt_bytes)
    if hashlib.sha256(receipt_bytes).hexdigest() != case["catalog_receipt_sha256"]:
        raise ValueError("C02 catalog receipt digest")
    if (
        hashlib.sha256(catalog).hexdigest() != case["catalog_sha256"]
        or origin["catalog_sha256"] != case["catalog_sha256"]
        or origin["catalog_bytes"] != len(catalog)
        or origin["schema"] != "m2c-fixed-wave-generators-v1"
        or origin["owners"] != case["n"]**3
        or (origin["n"], origin["mesh"]) != (case["n"], case["mesh"])
    ):
        raise ValueError("C02 input differs from the released mesh")
    if case["args"][:3] != ["initial", case["wave"], "catalog.txt"] or len(case["args"]) != 4:
        raise ValueError("C02 initial-only native arguments")


if __name__ == "__main__":
    from run import main as run_native  # The staged reana/m2c_spatial_case.py.

    plan = json.loads(Path("case.json").read_bytes())
    verify_catalog(plan, Path("catalog.txt").read_bytes(), Path("catalog.json").read_bytes())
    run_native()
