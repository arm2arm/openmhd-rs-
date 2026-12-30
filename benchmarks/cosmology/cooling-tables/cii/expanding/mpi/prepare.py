"""Reassemble and verify the earlier source and locked MPI inputs on REANA."""
import json
from pathlib import Path
import tempfile

from compile_linux import need, remote, unpack

BASE = "a71f282ea06f0a2dfa2e42c2b9db8020841053e241f7a69a97e3078f0c850ed5"


def inputs():
    manifest = Path("build-input.json")
    need(remote.sha(manifest) == BASE, "source plan")
    data = json.loads(manifest.read_bytes())
    for name, value in data["drivers"].items():
        need(remote.sha(Path(name)) == value, name)
    return data


if __name__ == "__main__":
    data = inputs()
    with tempfile.TemporaryDirectory(dir="/tmp") as work:
        unpack(data, "source.tar", Path(work) / "src")
    unpack(data, "registry.tar", Path("registry"))
    result = dict(base=BASE, revision=data["source_revision"],
                  archives={k: v["sha256"] for k, v in data["archives"].items()},
                  drivers=data["drivers"])
    output = Path("preparation.json")
    output.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n")
    print("Verified", remote.sha(output))
