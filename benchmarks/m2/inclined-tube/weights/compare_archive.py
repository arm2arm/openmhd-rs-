"""Compare the common reference to each uncorrected replay in the earlier archive."""
import argparse
import io
import json
import lzma
from pathlib import Path

from audit import HERE, frame_hashes, frozen, require, sha, stages


def compare(root, groups):
    archive = json.loads((HERE.parent/"frozen/report.json").read_bytes())
    checks = {}
    for key, group in groups.items():
        n, times = frozen.schedule(key)
        paths = {f: (root/key/f).read_bytes() for f in frozen.FILES}
        require({f: sha(blob) for f, blob in paths.items()} == archive[key]["files"],
                "different frozen archive")
        data, buf = (lzma.decompress(paths[f]) for f in frozen.FILES)
        initial, rows = frozen.frames(io.BytesIO(buf), n, times)
        old = stages(data, initial, rows, False)
        ref = group["reference"]
        hashes = frame_hashes(buf, n, times, False)
        checks[key] = dict(identical_reference_frames=hashes == ref["hashes"],
                           identical_reference_stages=old["reference_sha256"] == ref["stages"],
                           frames=len(hashes), stages=old["count"])
    return checks


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frozen", type=Path, help="directory with the three prior raw histories")
    result = json.loads((HERE/"report.json").read_bytes())
    print(json.dumps(compare(parser.parse_args().frozen, result["groups"]), indent=2, sort_keys=True))
