"""Join common-shell power and gas inventories to closed dark group matches."""
from hashlib import sha256
import json
from pathlib import Path

from cosmic_groups import require

SIDES = (32, 64)


def read(name):
    return json.loads(Path(name+".json").read_bytes())


def change(left, right):
    return left/right-1 if right else None


def compare(rows):
    a, b = rows
    return {key: [change(x, y) for x, y in zip(a[key], b[key], strict=True)]
            for key in ("gas", "dark", "all")}


def summary():
    joint = read("joint")
    maps, spectra, epochs = {}, {}, {}
    wave = None
    for code in ("native", "ref"):
        minimum = joint["cross_resolution"][code]["64"]["nominal"]
        for i, side in enumerate(SIDES):
            key = f"{code}-{side}"
            report, trajectory = read("gas-"+key), read(key)
            state = (trajectory["frames"][-1]["state"] if code == "native" else
                     trajectory["plan"]["inputs"]["state.hdf5"])
            require(report["state"] == state and report["code"] == code and
                    report["side"] == side and report["a"] == trajectory["end"]["a"]
                    and report["mapping"] == trajectory["end"]["mapping"]["values_sha256"],
                    "wrong snapshot")
            inventory = report["inventory"]
            maps[code, side] = {g["leader"]: g for g in inventory["groups"]}
            require(inventory["cut"] == minimum["cuts"][i] and
                    len(maps[code, side]) == len(inventory["groups"]) == minimum["eligible"][i],
                    "eligible groups")
            spectra[code, side] = report["spectra"]
            epochs[key] = report["a"]
            k = report["spectra"]["k"]
            require(wave is None or wave == k, "different shells")
            wave = k
    paired = {}
    for cut, selections in joint["cross_code"].items():
        paired[cut] = {}
        for rule, selected in selections.items():
            pairs = []
            for path in selected["paths"]:
                if not path["closed"]:
                    continue
                groups = {}
                for i, side in enumerate(SIDES):
                    n = maps["native", side][path["native"][i]]
                    r = maps["ref", side][path["reference"][i]]
                    groups[side] = dict(native=n, ref=r, relative={
                        name: change(n[name], r[name]) for name in ("total", "fraction_over_cosmic")})
                pairs.append(groups)
            require(len(pairs) == selected["recovered"], "lost pair")
            paired[cut][rule] = pairs
    return dict(a=epochs, k=wave, groups=paired,
                native_over_ref_minus_one={s: compare([spectra[c, s] for c in ("native", "ref")])
                                           for s in SIDES},
                fine_over_coarse_minus_one={c: compare([spectra[c, s] for s in (64, 32)])
                                             for c in ("native", "ref")})


if __name__ == "__main__":
    raw = (json.dumps(summary(), indent=2, sort_keys=True, allow_nan=False)+"\n").encode()
    Path("result.json").write_bytes(raw)
    print("Verified", sha256(raw).hexdigest())
