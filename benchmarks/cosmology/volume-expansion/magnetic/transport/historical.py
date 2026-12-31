"""Optional direct comparison with the original 27 December native stdout."""
from collections import Counter
import json
from pathlib import Path
import sys
import measure
from measure import HERE, m, v, require, sha


def numerical_digest(raw):
    skip = {b"STATE": {b"sha"}, b"RESTART": {b"middle", b"final"}, b"END": {b"seconds", b"rss_kib"}}
    keep = []
    for line in raw.splitlines():
        tag, *parts = line.split()
        ignore = skip.get(tag, set())
        keep.append(b" ".join([tag]+[p for p in parts if p.split(b"=")[0] not in ignore]))
    return sha(b"\n".join(keep)+b"\n")


def compare(directory):
    meta = json.loads((HERE.parent/"rows"/"provenance.json").read_bytes())
    original = json.loads((HERE.parent/"through-d.json").read_bytes())
    fresh = {case[:4]: raw for case, raw in measure.authenticate("reference") if not case[-1]}
    report = {}
    for group, case in m.cases("d"):
        key = v.name(case)
        row = meta["runs"][key]
        raw = m.receipt(directory, group, case, row, meta["binaries"]["volume-expansion"])
        archive = original["cases"][key]
        require(sha(raw) == archive["output_sha256"], "parent stdout")
        data, _ = m.read(raw, case)
        require(data["totals"] == archive["totals"], "parent totals "+key)
        differences = []
        derived = {"bc_max_departure_over_guide", "max_p", "max_rho", "max_a_star", "max_phi_star"}
        for new, old in zip(data["states"], archive["states"], strict=True):
            for name in old:
                if new[name] != old[name]:
                    require(name in derived, "changed native field "+name)
                    error = v.near(new[name], old[name], "derived "+name)
                    differences.append(dict(step=old["i"], key=name, error=error))
        result = dict(output_sha256=sha(raw), numerical_sha256=numerical_digest(raw),
                      case=key, revision=meta["revision"],
                      lines=len(raw.splitlines()), checked_digests=len(data["states"]),
                      derived_differences=differences)
        if case in fresh:
            other = fresh[case]
            require(numerical_digest(other) == result["numerical_sha256"],
                    "different physical records "+key)
            diff = Counter()
            for left, right in zip(raw.splitlines(), other.splitlines(), strict=True):
                for x, y in zip(left.split(), right.split(), strict=True):
                    if x != y:
                        diff[left.split()[0].decode()+"."+x.split(b"=")[0].decode()] += 1
            result.update(fresh_sha256=sha(other), changes=dict(diff))
        report[key] = result
    return report


if __name__ == "__main__":
    print(json.dumps(compare(Path(sys.argv[1])), indent=2, sort_keys=True))
