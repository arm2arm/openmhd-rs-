"""Package the sixteen existing job receipts, then submit one dependent analysis."""
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from collect import collect, digest, read


def bundle(base, folder, low_only=False):
    reports = {"mpi": collect(base, "mpi")}
    for label, seeds in (("", (17, 18, 19)), ("low-", (17,))):
        if low_only and not label:
            continue
        for seed in seeds:
            for n in (27, 54):
                for mode in ("zero", "fine"):
                    name = f"pair-{label}{mode}-{n}-{seed}"
                    data = collect(base, name)
                    # Preserve the digest of the original receipt. Worker scratch
                    # paths, already checked commands and redundant unit conversions
                    # are not needed to compare the accepted source histories.
                    commands = data.pop("commands")
                    assert len(commands) == n
                    for cmd, a in zip(commands, data["plan"]["pair"]["epochs"], strict=True):
                        assert cmd["status"] == 0 and not cmd["rejection"]
                        args = cmd["args"]
                        start = args.index("--mpi-profile-single-pass")+1
                        assert float(args[start+3]) == a and int(args[start+8]) == seed
                        assert args[start] == ("stars-zero-uv" if mode == "zero" else "stars-test-uv")
                    data["volume"]["rates"].pop("history")
                    reports[name] = data
    folder.mkdir()
    (folder/"cases.json").write_text(json.dumps(reports, sort_keys=True, allow_nan=False,
                                                separators=(",", ":"))+"\n")


def stage(base, low_only=False):
    folder = base/("reduce-lower-paired" if low_only else "reduce-paired")
    bundle(base, folder, low_only)
    shutil.copyfile(HERE.parent/"evidence/cases.json", folder/"reference.json")
    shutil.copyfile(HERE/"compare.py", folder/"compare.py")
    files = ("cases.json", "reference.json", "compare.py")
    hashes = " ".join(digest(folder/f) for f in files)
    action = f"timeout 300 python3 -Bu compare.py {hashes}"
    if low_only:
        action += " lower"
    step = dict(name="paired-uv", environment=read(base/"mpi/build-input.json")["image"],
                compute_backend="kubernetes", kubernetes_cpu_request="1",
                kubernetes_cpu_limit="1", kubernetes_memory_limit="2Gi", commands=[action])
    spec = dict(version="0.9.0", inputs=dict(files=files),
                workflow=dict(type="serial", specification=dict(steps=[step])),
                outputs=dict(files=["summary.json", "pairs.csv", "evolution.csv"]))
    (folder/"reana.yaml").write_text(json.dumps(spec, indent=2)+"\n")
    identity = sha256(action.encode()).hexdigest()
    (folder/"intent").write_text(f"om26-uv-{identity[:10]}-paired-analysis\n")
    print(folder)


if __name__ == "__main__":
    if sys.argv[2:] not in ([], ["lower"]):
        raise SystemExit("use ROOT [lower]")
    stage(Path(sys.argv[1]), bool(sys.argv[2:]))
