"""Summarise the same eight group pairs at both resolutions."""
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


def read(key):
    return json.loads(Path(key+".json").read_bytes())


def analyse(side, pairs):
    n, r = [read(f"ap-{code}-{side}") for code in ("native", "ref")]
    if (n["side"], r["side"], n["code"], r["code"]) != (side, side, "native", "ref"):
        raise ValueError("sample identity")
    results = {}
    for key in ("site-1", "centre-1", "site-2", "centre-2"):
        readings = []
        for pair in pairs:
            group = pair[str(side)]
            values = {}
            for code, report in (("native", n), ("ref", r)):
                original = group[code]
                row = report["cases"][key]["groups"][str(original["leader"])]
                values[code] = row["fraction_over_cosmic"]
                if key == "site-1" and values[code] != original["fraction_over_cosmic"]:
                    raise ValueError("primary fraction mismatch")
            readings.append(dict(values, native_id=group["native"]["leader"],
                                 ref_id=group["ref"]["leader"],
                                 difference=values["native"]-values["ref"]))
        delta = [v["difference"] for v in readings]
        results[key] = dict(pairs=readings, minimum=min(delta), median=median(delta),
                            maximum=max(delta), positive=sum(v > 0 for v in delta))
    return results


if __name__ == "__main__":
    pairs = read("gas-summary")["groups"]["64"]["nominal"]
    if len(pairs) != 8:
        raise ValueError("expected the original eight pairs")
    summary = {s: analyse(s, pairs) for s in (32, 64)}
    raw = (json.dumps(summary, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", sha256(raw).hexdigest())
