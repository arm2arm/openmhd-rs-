"""Collect numerical records only, after validating repeats and restart links."""
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZIP_LZMA, ZipFile, ZipInfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from verify_owners import require

MODES = ("pair1", "single1", "pair3", "single3")


def case(i):
    return MODES[i % 4], "mixed" if i < 4 else "fine"


def digest(data):
    return sha256(data).hexdigest()


def save(root, archive):
    files, attempts = {}, {}

    def record(label, law, clock, stage, threads, ranks=1):
        p = root/label
        hashes = dict(line.split()[::-1] for line in (p/"output.sha256").read_text().splitlines())
        require(set(hashes) == {"trace", "records", "start", "stop", "job", "err", "result"},
                "unexpected run outputs")
        data = {k: (p/k).read_bytes() for k in hashes}
        require(not data["err"] and hashes == {k: digest(v) for k, v in data.items()},
                "job output changed")
        job, *args = data["job"].decode().split()
        require(job.isdigit() and int(job) not in [r["job"] for r in attempts.values()]
                and args == [law, clock, stage, str(threads), str(ranks), str(ranks)], "run identity")
        attempts[label] = dict(job=int(job), threads=threads, ranks=ranks,
                               trace=hashes["trace"], restart=hashes["result"])
        return data["trace"], data["result"]

    reports = []
    for i in range(8):
        law, clock = case(i)
        for stage, threads, size in (("pilot", 1, 1), ("full", 4, 16)):
            key = f"{stage}-{i}"
            trace, native = record(key, law, clock, stage, threads)
            files[key+".restart"] = native
            if stage == "full":
                files[key+".txt"] = trace
                require(trace.startswith(pilot), "inconsistent opening record")
            else:
                pilot = trace
            for index in range(size):
                name = f"{stage}-audit-{size*i+index}"
                src = (root/(name+".json")).read_bytes()
                require((root/(name+".sha256")).read_text().split() ==
                        [digest(src), name+".json"], "comparison changed")
                row = json.loads(src)
                require((row["trace"], row["restart"], row["index"], row["clock"], row["law"],
                         row["stop"]) == (digest(trace), digest(native), index, clock, law,
                                         "one" if stage == "pilot" else "end"), "audit identity")
                reports.append(row)

    base = files["full-0.txt"]
    split = base.index(b"FRAME 1 ")
    for key, stage, threads, ranks, actual, endpoint in [
        ("repeat-0", "repeat", 4, 1, base[:split], "pilot"),
        ("serial-0", "full", 1, 1, base, "full"),
        ("mpi-0", "mpi", 1, 2, base[:split], "pilot"),
        ("direct-0", "direct", 2, 2, base, "full"),
        ("resume-0", "resume", 4, 1, base[split:], "full"),
    ]:
        trace, native = record(key, "pair1", "mixed", stage, threads, ranks)
        if ranks > 1:
            files[key+".txt"] = trace
            trace = b"".join(v for v in trace.splitlines(keepends=True)
                             if not v.startswith(b"OWNER "))
            actual = b"".join(v for v in actual.splitlines(keepends=True)
                              if v.startswith((b"FIT ", b"DENSITY ")))
        require(trace == actual and native == files[endpoint+"-0.restart"], "restart or field drift")

    for i, n in enumerate((4, 8, 16, 8)):
        a, b = [record(f"legacy-{i}-{t}", f"bands{n}", "mixed", "legacy", t) for t in (1, 4)]
        require(a == b, "single-grid repeat")
        for t, (trace, _) in zip((1, 4), (a, b), strict=True):
            lines = trace.splitlines(keepends=True)
            for name, flag in (("ordinary", False), ("bands", True)):
                section = b"".join(row for row in lines if row.startswith((b"BAND ", b"MODE ")) == flag)
                attempts[f"legacy-{i}-{t}"][name] = digest(section)
        files[f"legacy-{i}.restart"] = a[1]
    require(len(attempts) == 29 and len(reports) == 136, "case inventory")
    for t in (1, 4):
        files[f"time-{t}.txt"] = (root/f"time-{t}.txt").read_bytes()
    for name in ("single1-mixed", "pair3-mixed", "pair1-fine"):
        message = b"wrong gravity control" if name.endswith("fine") else b"wrong gravity assignment or PM grid"
        require(message in (root/f"bad-{name}.log").read_bytes()
                and not (root/f"bad-{name}").exists(), "restart accepted a changed method")
    for name, value in (("runs", attempts), ("audit", reports)):
        files[name+".json"] = json.dumps(value, allow_nan=False, sort_keys=True,
                                          separators=(",", ":")).encode()+b"\n"
    with ZipFile(archive, "x") as z:
        for name, data in sorted(files.items()):
            require(not re.search(rb"(/Users/|/home/|https?://|PRIVATE KEY|password|access_token)", data, re.I),
                    "private metadata")
            if name.endswith(".txt"):
                require(all(s.split()[0] in (b"TIME", b"FIT", b"DENSITY", b"OWNER", b"FRAME",
                                             b"GAS", b"DM", b"LAW", b"WEIGHT", b"ACC", b"POT",
                                             b"PHI", b"END") for s in data.splitlines()), "unexpected text")
            z.writestr(ZipInfo(name), data, compress_type=ZIP_LZMA)
    print(digest(archive.read_bytes()), archive.stat().st_size)


if __name__ == "__main__":
    save(Path(sys.argv[1]), Path(sys.argv[2]))
