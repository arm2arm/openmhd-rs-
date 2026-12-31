"""Recheck the subsequent last-interval accounting controls without new runs."""
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
from verify import control_set


if __name__ == "__main__":
    count = control_set(HERE, "wg30", {"e4e7b91f": [
        ("credits", "tests/cosmic_source_restart/winds.rs", "winds::", 4),
        ("ledger", "tests/cosmic_source_restart/winds/ledger.rs", "winds::ledger::", 1),
    ]})
    print(f"Verified {count} wind restart controls")
