"""Stage the three N=32 crossings without replacing the original fixed-only rows."""

import argparse
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
import tempfile

from full import HERE, require


# SHA-256 of the extended manifest used for the CPython 3.9.6 replay.
MANIFEST = "c1152c9b9c829d58a7d11458b94fa1acfd37ede6d24d6fbe214577e8709a05bb"


def assemble(downloads):
    target = downloads / "rows"
    require(not target.exists(), f"{target} already exists, use a fresh directory")
    launch = json.loads((HERE / "launch.json").read_bytes())
    original = HERE / "rows"
    manifest = json.loads((original / "provenance.json").read_bytes())
    jobs = manifest["runs"]
    require(launch["revision"] == manifest["revision"], "wrong launch revision")
    with tempfile.TemporaryDirectory(dir=downloads) as tmp:
        rows = shutil.copytree(original, Path(tmp) / "rows")
        for key in ("fixed-32", "comoving-32", "boost-32"):
            config = launch["runs"][key]
            receipt = (HERE / "receipts" / f"{key}.txt").read_bytes()
            lines = receipt.decode("ascii").splitlines()
            require(len(lines) == 9 and lines[7] == "status 0"
                    and lines[5].split() == [config["inputs"]["solver"], "solver"],
                    f"{key} solver or exit status")
            packed = rows / f"{key}.txt.gz"
            if key != "fixed-32":
                case = downloads / key
                require((case / "receipt").read_bytes() == receipt, f"{key} receipt changed")
                raw = (case / "progress").read_bytes()
                require(lines[8].split() == [sha256(raw).hexdigest(), "progress"], f"{key} native output")
                # Suppress the filename, timestamp and platform-specific OS header.
                with packed.open("xb") as out:
                    with gzip.GzipFile(filename="", mode="wb", fileobj=out, mtime=0, compresslevel=5) as z:
                        z.write(raw)
                del raw
            run = dict(config, group="fct27f", start=lines[0], end=lines[6], resources=lines[1:5],
                       return_code=0, output_sha256=lines[8].split()[0], compression="gzip",
                       trailing_lfs_removed=0, archived_sha256=sha256(packed.read_bytes()).hexdigest())
            if key == "fixed-32":
                require(run == jobs[key], "changed fixed-grid record")
            jobs[key] = run
        body = (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode()
        require(sha256(body).hexdigest() == MANIFEST, "changed manifest or gzip encoding")
        (rows / "provenance.json").write_bytes(body)
        rows.rename(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("downloads", type=Path, help="directory with {boost,comoving}-32/{progress,receipt}")
    try:
        assemble(parser.parse_args().downloads)
    except (OSError, ValueError, KeyError) as error:
        parser.exit(2, f"cannot stage N=32 inputs: {error}\n")
