"""One fixed-ID work experiment at a single mass resolution."""
import json
from pathlib import Path
import sys

from cosmic_groups import require
from pair import digest, read
from profiles import delta, stats


def compare(side):
    before = read(f"budget-{side}.json")
    changed = read(f"suppressed-{side}.json")
    original, reference = [read(f"radial-{code}-{side}.json") for code in ("native", "ref")]
    result = read("profiles.json")[str(side)]
    control = result["profiles"]["common-centre"]
    build = read("build-work.json")
    require(before["passes"] and before["side"] == changed["side"] == original["side"]
            == reference["side"] == side and build["solver"]["raw"] == changed["binary"]
            and changed["radii"] == original["radii"] == reference["radii"]
            and before["frames"][-1]["state"] == original["state"], "bindings")
    tests = []
    for row in changed["early"]["frames"]+changed["final"]["frames"]:
        checks = row["energy"]["checks"]
        require(all(v for k, v in checks.items() if k not in
                    ("first_log_residual", "opening_residual")), "non-energy invariant")
        tests.append(dict(a=row["a"], passes=all(checks.values())))
    energies = []
    for a, b in zip(before["frames"], changed["final"]["frames"], strict=True):
        require(a["a"] == b["a"], "different epochs")
        entry = dict(a=a["a"], heat_ratio=b["sums"]["heat"]/a["sums"]["heat"])
        for name, row in (("normal", a), ("suppressed", b)):
            entry[name] = {k: row["energy"][k] for k in
                           ("signed_open_over_k", "judge_open_over_k", "signed_work_over_k")}
            entry[name].update(steps=row["steps"], heat=row["sums"]["heat"],
                               work=row["sums"]["work"], passes=row["energy"]["passes"])
        energies.append(entry)
    comparisons = []
    for j, radius in enumerate(changed["radii"]):
        normal, trial = [], []
        for n, t, r in zip(original["groups"], changed["groups"], reference["groups"], strict=True):
            require(all(n[k] == t[k] == r[k] for k in ("native", "ref", "id_sha256")), "fixed IDs")
            target = r["profiles"]["common-centre"][j]
            normal.append(delta(n["profiles"]["common-centre"][j], target))
            trial.append(delta(t["profile"][j], target))
        require(len(normal) == 8 and radius == control[j]["kpc_h"]
                and normal == control[j]["pairs"], "archived baseline")
        comparable = [(abs(a["difference"]), abs(b["difference"])) for a, b in
                      zip(normal, trial, strict=True) if None not in (a["difference"], b["difference"])]
        row = dict(kpc_h=radius, compared=len(comparable),
                   improved=sum(b < a for a, b in comparable),
                   unchanged=sum(a == b for a, b in comparable))
        for key, values in (("normal", normal), ("suppressed", trial)):
            metrics = {k: stats([p[k] for p in values]) for k in values[0]}
            metrics["absolute"] = stats([abs(p["difference"]) for p in values
                                         if p["difference"] is not None])
            row[key] = dict(metrics, high=values[result["high_index"]], pairs=values)
        comparisons.append(row)
    return dict(side=side, energy=energies, diagnostics=tests, comparisons=comparisons)


if __name__ == "__main__":
    result = compare(int(sys.argv[1]))
    raw = (json.dumps(result, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", digest(raw))
