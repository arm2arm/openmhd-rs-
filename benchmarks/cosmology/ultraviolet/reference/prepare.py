"""Stage pinned Rust sources and the single-cell harness as a temporary example."""
import io
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT/"scripts"))
import prepare_linux_build as linux

SOLVER = "798447dc40f4033c042206c1ff606581ae4f1fc2"
HARNESS = "91d62f136e72bf4517e306c03fed4408bd3d2392"
EXAMPLE = "crates/galaxy-ism/examples/uv-zone.rs"
git = linux.git


def stage(dest):
    revision = git("rev-parse", HARNESS).decode().strip()
    program = git("show", revision+":"+(HERE/"zone.rs").relative_to(ROOT).as_posix())
    build = "reana/compile_linux.py"

    def source(command, *args):
        if command == "rev-parse" and args == ("HEAD",):
            return (SOLVER+"\n").encode()
        raw = git(command, *args)
        if command == "archive":
            # Use an uncompressed stream. The solver tree is unchanged.
            stream = io.BytesIO(raw)
            with tarfile.open(fileobj=stream, mode="a") as out:
                if EXAMPLE in out.getnames():
                    raise ValueError("solver already has a UV example")
                item = tarfile.TarInfo(EXAMPLE)
                item.size = len(program)
                out.addfile(item, io.BytesIO(program))
            return stream.getvalue()
        if command == "show" and args == (SOLVER+":"+build,):
            # Format only the new standalone example remotely. Then run all
            # three ordinary Linux build checks against this exact tree.
            marker = b'    run(["cargo", "fmt", "--all", "--", "--check"])'
            if raw.count(marker) != 1:
                raise ValueError("unexpected build driver")
            patch = f'''
    added = "{EXAMPLE}"
    report["example_revision"] = "{revision}"
    report["example_input_sha256"] = remote.sha(root/added)
    run(["rustfmt", "--edition", "2024", added])
    shutil.copyfile(root/added, "formatted.rs")
    report["example_formatted_sha256"] = remote.sha(root/added)
'''
            return raw.replace(marker, patch.encode()+marker)
        return raw

    linux.git = source
    linux.prepare(dest, False, "uv-zone", "galaxy-ism")
    path = dest/"reana.yaml"
    spec = json.loads(path.read_bytes())
    spec["outputs"]["files"].append("formatted.rs")
    path.write_text(json.dumps(spec, indent=2)+"\n")


if __name__ == "__main__":
    stage(Path(sys.argv[1]))
