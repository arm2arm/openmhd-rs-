"""Extend the accepted-rings numeric record allowlist with the two cell inventories."""
from importlib import import_module
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    records = import_module("accepted-rings.pack")
    records.RECORDS += (b"OPCELLS ", b"OPENCELLS ")
    records.main(*map(Path, sys.argv[1:]))
