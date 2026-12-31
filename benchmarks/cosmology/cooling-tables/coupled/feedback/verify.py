"""Verify the frozen eight-case matrix and reproduce the compact result on REANA."""
import hashlib
import json
import math
from pathlib import Path
import re
import sys


def require(condition, label):
    if not condition:
        raise ValueError(label)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def summarize():
    raw = Path("controls.json").read_bytes()
    receipt = json.loads(raw)
    build, = receipt["builds"]
    require(build["workflow"]["status"] == "finished", "build status")
    require(all(c["status"] == c["warnings"] == 0 for c in build["commands"]), "build checks")
    names = {f"{regime}_z{z}_{metal}" for z in (1, 3) for regime in ("ordinary", "dense")
             for metal in ("pristine", "enriched")}
    checks = receipt["checks"]
    require(len(checks) == len(names) == len({r["workflow"]["name"] for r in checks}), "cases")
    require(len({c["executable"] for c in checks}) == 1, "test binary")
    cases, identities = {}, set()
    for c in checks:
        prefix, name = c["name"].rsplit("::", 1)
        require(prefix == "cooling_table::tests::feedback" and name in names, "test inventory")
        text = c["transcript"]
        require(sha(text.encode()) == c["log"] and "1 passed; 0 failed;" in text and
                f"test {c['name']} ... " in text, "transcript")
        require(c["workflow"]["status"] == "finished" and c["plan"][:10] in c["workflow"]["name"],
                "workflow receipt")
        identity, = re.findall(r"TABLE ([0-9a-f]{64})", text)
        identities.add(identity)
        rows = [line.split()[1:] for line in text.splitlines() if line.startswith("STEP ")]
        require([int(r[0]) for r in rows] == [1, 2, 4, 8], "refinements")
        states = [list(map(float, r[1:])) for r in rows]
        for formed, thermal, abundance, rates, residual in states:
            require(all(map(math.isfinite, (formed, thermal, abundance, rates, residual))), "finite")
            require(formed >= 0 and thermal > 0 and 0 <= abundance <= .02, "physical state")
            require(0 <= rates <= 1e-9 and 0 <= residual < 1e-10, "budgets")
        result = dict(max_channel_error=max(r[3] for r in states),
                      max_balance_error=max(r[4] for r in states))
        regime, epoch, mixture = name.split("_")
        z = int(epoch[1:])
        m = 1.5 if mixture == "enriched" else 0.
        if regime == "ordinary":
            # Use the integrated linear ODE, independent of the Rust diagnostic.
            u0 = 1.5e9
            decay = (z+2) * (1+m) * .002
            change = (1e9*(2+m/4)/(1+m) - u0) * -math.expm1(-decay)
            target = 1.5e5 * (u0+change)
            errors = [abs(e / target - 1.) for _, e, *_ in states]
            require(all(a >= 1.8*b for a, b in zip(errors, errors[1:])) and errors[-1] < 1e-4,
                    "time refinement")
            require(all(f == 0 and change*(e-1.5e5*u0) > 0 for f, e, *_ in states),
                    "ordinary source direction")
            result.update(errors=errors, exact_specific_energy=u0+change)
        else:
            require(all(f > 0 and metal > m/100 for f, _, metal, *_ in states), "enrichment")
            mass, thermal = [abs(states[-2][k]/states[-1][k]-1.) for k in (0, 1)]
            require(mass < .01 and thermal < .01, "dense refinement")
            result.update(change_formed=mass, change_thermal=thermal, formed_kg=states[-1][0],
                          thermal_j=states[-1][1], final_metal_fraction=states[-1][2])
        cases[name] = result
    require(set(cases) == names and len(identities) == 1, "coverage")
    return dict(cases=cases, source=build["source"], controls=sha(raw), table=identities.pop())


if __name__ == "__main__":
    data = (json.dumps(summarize(), indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    report = Path("summary.json")
    if sys.argv[1:] == ["--record"]:
        require(not report.exists(), "preserve existing results")
        report.write_bytes(data)
    require(report.read_bytes() == data, "summary changed")
    print("RESULT", sha(data))
