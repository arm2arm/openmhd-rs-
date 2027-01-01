"""Log the unrounded stream into per-process files and reconstruct the two budgets."""
from fractions import Fraction
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import struct
import sys


def instrument(root):
    path = root/"crates/galaxy-sim/src/cosmic/stars.rs"
    src = path.read_text()
    start = "        let mut columns = self.divided.is_some().then(sum::Columns::new);"
    add = "                budget.cooled += t.cooled / energy;"
    if src.count(start) != 1 or src.count(add) != 1:
        raise ValueError("unexpected source")
    src = src.replace(start, start+'''
        use std::io::Write;
        let rank = current().map_or(0, |p| p.rank());
        let mut trace = std::fs::OpenOptions::new()
            .create_new(true)
            .write(true)
            .open(format!("loss-{rank}-{}", a.to_bits()))
            .unwrap();''')
    src = src.replace(add, '''                trace.write_all(&(name as u64).to_le_bytes()).unwrap();
                trace.write_all(&(t.cooled / energy).to_le_bytes()).unwrap();
'''+add)
    path.write_text(src)


def recover(ranks):
    from case import digest, need, run

    plan_path = Path("plan.json")
    need(digest(plan_path) == sys.argv[1], "plan")
    plan = json.loads(plan_path.read_bytes())
    need(all(digest(Path(f)) == h for f, h in plan["inputs"].items()), "staging")
    need((plan["mode"], plan["steps"], plan["side"], plan["ranks"]) ==
         ("carbon", 4, 16, ranks) and ranks in (1, 3), "configuration")
    refs = {i: json.loads(Path(f"ref-{i}.json").read_bytes())["values"] for i in (1, 3)}
    report = run(plan)
    need(report["values"] == refs[ranks] and report["audit"]["passed"], "original run")
    sums = {"sequential": [0., 0.], "exact": [0., 0.]}
    steps = []
    ordered = sha256()
    need(len(list(Path(".").glob("loss-*-*"))) == ranks*4, "file coverage")
    for step in range(1, 5):
        a = .25+(.252-.25)*step/4
        epoch = struct.unpack("<Q", struct.pack("<d", a))[0]
        rows = []
        for rank in range(ranks):
            records = Path(f"loss-{rank}-{epoch}").read_bytes()
            rows.extend(struct.iter_unpack("<Qd", records))
        rows.sort()
        need([i for i, _ in rows] == list(range(4096)), "cell coverage")
        left, exact = 0., Fraction()
        ordered.update(struct.pack("<d", a))
        for index, value in rows:
            need(isfinite(value) and value > 0, "positive")
            ordered.update(struct.pack("<Qd", index, value))
            left += value
            exact += Fraction.from_float(value)
        losses = dict(sequential=left, exact=float(exact))
        steps.append(dict(a=a, n=len(rows), **losses))
        for method, loss in losses.items():
            sums[method][0] += loss
            sums[method][1] += a*a*(-loss)
    predicted = {key: sums[key] == [refs[i]["CHANNELS"][k] for k in (1, 3)]
                 for key, i in [("sequential", 1), ("exact", 3)]}
    report.update(steps=steps, ordered=ordered.hexdigest(), sums=sums, predicted=predicted)
    out = Path("result.json")
    out.write_text(json.dumps(report, sort_keys=True, indent=2, allow_nan=False)+"\n")
    print("Verified", digest(out))


if __name__ == "__main__":
    if sys.argv[1] == "instrument":
        instrument(Path(sys.argv[2]))
    else:
        recover(json.loads(Path("plan.json").read_bytes())["ranks"])
