"""Pack the paired synchronized row comparison with portable numeric rank records."""
from importlib import import_module
from pathlib import Path
import sys

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    records = import_module("accepted-rings.pack")
    records.RECORDS += (b"OPCELLS ", b"OPENCELLS ", b"CLOSEGAS ", b"CLOSEFIELD ",
                        b"WRITERRATES ", b"CELLBLOCKS ", b"CELLFAULTS ")
    records.main(*map(Path, sys.argv[1:]))
