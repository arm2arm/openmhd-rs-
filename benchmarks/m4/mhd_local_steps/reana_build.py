"""Build and export the exact tested local MHD release on REANA."""

import gzip
import json
import subprocess

from remote import OUTPUT, SOURCE, WORK, environment, prepare, sha, verify_source


def main():
    prepare()
    snapshot = json.loads((WORK / "snapshot.json").read_bytes())
    programs = ("m2c-c03-initial", "m2c-alfven")
    commands = [
        ["cargo", "fmt", "--check"],
        ["cargo", "clippy", "--all-targets", "--all-features", "--locked", "--", "-D", "warnings"],
        ["cargo", "test", "--release", "--locked", "-p", "mhd-vector-pot", "--lib",
         "moving3::local_steps::tests"],
        ["cargo", "build", "--release", "--locked", "-p", "mhd-vector-pot",
         *[arg for program in programs for arg in ("--example", program)]],
    ]
    report = dict(source=snapshot["source_revision"], commands=[], programs={}, passed=False)
    report_path = OUTPUT / "build.json"
    with (OUTPUT / "build.log").open("wb") as log:
        for argv in commands:
            log.write((" ".join(argv) + "\n").encode())
            log.flush()
            status = subprocess.run(argv, cwd=SOURCE, env=environment(),
                                    stdout=log, stderr=subprocess.STDOUT).returncode
            report["commands"].append(dict(argv=argv, status=status))
            report_path.write_text(json.dumps(report, indent=2) + "\n")
            if status:
                raise SystemExit(status)
    for program in programs:
        path = SOURCE / "target/release/examples" / program
        stripped = OUTPUT / program
        subprocess.run(["strip", "-o", stripped, path], check=True)
        packed = OUTPUT / (program + ".gz")
        packed.write_bytes(gzip.compress(stripped.read_bytes(), mtime=0))
        report["programs"][program] = dict(sha256=sha(stripped), packed_sha256=sha(packed))
        stripped.unlink()
    verify_source(snapshot)
    report["passed"] = True
    report_path.write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
