#!/usr/bin/env python3
"""Check the 17 one-face wall cases from their raw byte witnesses.

usage: wall_face_report.py                 read the committed archive
       wall_face_report.py --pack ROOT     build it from the two workflow folders

The states are decoded here from the layout in WALL_FACE_TRIAL.md and compared
with the frozen packet. Nothing is taken from the Rust assertions.
"""
from fractions import Fraction as F
import hashlib
import json
import lzma
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE / "records/wall-face.json.xz"
REV = "9fa1d9a21b8e9abc9db258b9777255cafe384ed6"
SOLVER = "6c484e8f3bae57d62f48f339c1e851b45b97207f0f3d3026de5287e605740281"
CASES = "8939fb706e922b79a37d5620c3177b669cbadcc99c0991b4a2dd280b01bc9c8e"
NAMES = {  # packet wording against the typed Rust outcome
    "accepted": "Ok(())",
    "GeometryError3::EpochMismatch": "Err(Geometry(EpochMismatch))",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(ok, what):
    if not ok:
        raise SystemExit(f"mismatch: {what}")


def pack(root):
    rows = {}
    for d in [root / f"wfpre{REV[:7]}/build", *sorted((root / f"wface{REV[:7]}").iterdir())]:
        rows[d.name] = {
            "workflow": (d / "intent").read_text().strip() + ".1",
            "script": (d / "run.sh").read_text(),
            "receipt": (d / "out/receipt").read_text(),
            "progress": (d / "out/progress").read_text(),
        }
    text = json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()
    ARCHIVE.write_bytes(lzma.compress(text, preset=9))


class Reader:
    def __init__(self, data):
        self.data, self.at = data, 0

    def take(self, n):
        out = self.data[self.at:self.at + n]
        check(len(out) == n, "short witness")
        self.at += n
        return out

    def u64(self):
        return int.from_bytes(self.take(8), "little")

    def floats(self, n):
        return [F(x) for x in struct.unpack(f"<{n}d", self.take(8 * n))]

    def pair(self):
        both = []
        for _ in range(2):
            v = self.floats(7)
            both.append({"impulse": v[:3], "torque": v[3:6], "work": v[6]})
        return both

    def identity(self):
        return self.take(17), tuple(self.u64() for _ in range(3)), self.u64()


def state(data):
    r = Reader(data)
    trusted, seal = r.take(555), r.take(32)
    check(hashlib.sha256(trusted).digest() == seal, "trusted digest")
    s = {"integrals": r.floats(5), "tracers": r.floats(2), "journal": []}
    for _ in range(r.u64()):
        entry = {"id": r.identity(), "pair": r.pair(), "seal": r.take(32)}
        entry["receipt"] = r.take(r.u64())
        s["journal"].append(entry)
    s["patches"] = [r.pair() for _ in range(6)]
    s["global"] = r.pair()
    s["applied"] = [r.identity() for _ in range(r.u64())]
    check(r.at == len(data), "trailing bytes")
    return s


def exact(ledger):
    return {k: [F(x) for x in v] if isinstance(v, list) else F(v) for k, v in ledger.items()}


def budget(s, name, packet, oracle):
    """Compare every total with the packet and with the sum of the journal."""
    done = name == "after_one"
    want = oracle["after_one"] if done else packet["opening"]
    check(s["integrals"] == [F(x) for x in want["integrals"]], "integrals")
    check(s["tracers"] == [F(want["cold_mass"]), F(want["metal_mass"])], "tracers")
    seed = packet["opening"]["history"][0]
    entries = [[exact(seed["gas"]), exact(seed["support"])]]
    if done:
        x = oracle["exchange"]
        entries.append([exact(x["gas"]), exact(x["support"])])
        check(s["global"] == [exact(want["gas_total"]), exact(want["support_total"])], "totals")
    check([e["pair"] for e in s["journal"]] == entries, "journal")
    check(sorted(e["id"] for e in s["journal"]) == sorted(s["applied"]), "applied")
    check(len(set(s["applied"])) == len(entries), "repeated exchange")
    for side in (0, 1):
        for word in ("impulse", "torque"):
            total = [sum(e[side][word][k] for e in entries) for k in range(3)]
            check(s["global"][side][word] == total, word)
        check(s["global"][side]["work"] == sum(e[side]["work"] for e in entries), "work")
    check(s["patches"][0] == s["global"], "patch 0")
    check(not any(x for p in s["patches"][1:] for led in p
                  for x in [*led["impulse"], *led["torque"], led["work"]]), "other patches")


def main():
    if sys.argv[1:2] == ["--pack"]:
        pack(Path(sys.argv[2]))
    rows = json.loads(lzma.decompress(ARCHIVE.read_bytes()))
    raw = {k: (HERE / "wall-face" / f"{k}.json").read_bytes() for k in ("cases", "input", "oracle")}
    check(sha(raw["cases"]) == CASES, "packet")
    plan, packet, oracle = (json.loads(raw[k]) for k in ("cases", "input", "oracle"))
    check(plan["input_sha256"] == sha(raw["input"]), "input")
    check(plan["oracle_sha256"] == sha(raw["oracle"]), "oracle")
    pilot = rows.pop("build")
    check(set(rows) == {c[0].replace("_", "-") for c in plan["cases"]}, "case names")
    for name, row in [("build", pilot), *rows.items()]:
        lines = row["receipt"].splitlines()
        for want in (f"{SOLVER}  solver", f"{CASES}  cases.json",
                     sha(row["script"].encode()) + "  run.sh",
                     sha(row["progress"].encode()) + "  progress"):
            check(want in lines, f"{name}: {want}")
        check(lines[-1] == "status 0", name)
    check(REV in pilot["receipt"].splitlines(), "revision")

    states = 0
    for case, _, expected, solves, stages, publishes, final in plan["cases"]:
        row = rows[case.replace("_", "-")]
        check(sha(pilot["receipt"].encode()) + "  pilot" in row["receipt"].splitlines(), case)
        check(f"--exact {case} " in row["script"], case)
        check("test result: ok. 1 passed; 0 failed; 0 ignored" in row["progress"], case)
        if expected.startswith("trial."):
            want = f'Err(Trial("{expected[6:]}"))'
        elif expected.startswith("wall::Error::"):
            want = f"Err(Wall({expected[13:]}))"
        else:
            want = NAMES[expected]
        counts = f"COUNTS [{solves}, {stages}, {publishes}]"
        check(f"OUTCOME {want} {counts}" in row["progress"].splitlines(), case)
        seen = []
        for line in row["progress"].splitlines():
            if "WITNESS " in line:
                label, digest, data = line[line.index("WITNESS "):].split()[1:]
                data = bytes.fromhex(data)
                check(sha(data) == digest, f"{case} {label}")
                size = 555 if label in ("trusted", "offered", "request", "returned") else 3032
                check(len(data) in ((1693, 3032) if label in ("before", "after", "final")
                                    else (1693,) if label == "opening" else (size,)), f"{case} {label} size")
                seen.append((label, data))
        opening = seen[0][1]
        budget(state(opening), "opening", packet, oracle)
        published = None
        for label, data in seen:
            if label in ("before", "after", "final"):
                states += 1
                if data != opening:
                    published = published or data
                    check(publishes == 1 and data == published, f"{case} {label} moved")
            if label == "stage":
                budget(state(data), "after_one", packet, oracle)
        check((published is not None) == (final == "after_one"), case)
        budget(state(seen[-1][1]), final, packet, oracle)
        if case == "late_work":
            staged, altered = (dict(seen)[k] for k in ("stage", "altered"))
            changed = [i for i, (a, b) in enumerate(zip(staged, altered)) if a != b]
            check(changed == [1012] and staged[changed[0]] ^ altered[changed[0]] == 0x80, case)
    good = sum(c[2] == "accepted" for c in plan["cases"])
    print(f"All 17 cases gave their registered outcomes: {good} accepted and {17 - good} refused.")
    print(f"The {states} committed states match the opening budget or the one published exchange byte for byte.")


main()
