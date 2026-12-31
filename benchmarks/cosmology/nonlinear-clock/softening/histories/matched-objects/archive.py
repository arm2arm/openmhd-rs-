"""Re-read the verified C1 archives and save a disposable cache for both comparisons."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from haloes import require

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import full
from adaptive_comparison import archive, common, catalogue, MODES
from review_matched_box import particles_for_epoch

GADGET = ("gadget-force", "gadget-time", "gadget-base")
RUST = tuple(full.response.key(tag, clock)
             for tag in ("eps005", "eps010", "eps020") for clock in full.response.CLOCKS)
CASES = RUST + GADGET
CONTROLS = ("aperture", "balance", "ids", "periodic", "reverse", "ties")
digest = full.short.digest


def control_receipts():
    path = HERE/"controls.json"
    runs = json.loads(path.read_bytes())
    inputs = {k: digest(HERE/k) for k in ("haloes.py", "test_objects.py", "spatial.py")}
    require(set(runs) == set(CONTROLS), "synthetic jobs missing")
    for k, r in runs.items():
        cmd = ["python3", "-B", "-m", "unittest", "-v", "test_objects.Objects.test_"+k]
        require(r["cpu"] == r["threads"] == 1 and r["memory"] == "1Gi"
                and r["args"] == cmd and r["inputs"] == inputs and r["progress"].endswith("OK\n")
                and sha256(r["progress"].encode()).hexdigest() == r["output_sha256"]
                and r["receipt"].splitlines()[-2:] == ["status 0", r["output_sha256"]+"  progress"]
                and all(h+"  "+k in r["receipt"].splitlines() for k, h in inputs.items()),
                k+" synthetic checks")
    return digest(path)


def load_rust(path, record, index, plan):
    file = path / f"particles-{index:04}.csv"
    require(digest(file) == record["files"][file.name], "changed endpoint "+str(file))
    window = dict(particles=plan["particles"], length_mpc_over_h=plan["box_length_mpc_over_h"])
    return full.short.old.read_particles(file, window, plan["scale_factors"][index-1])


def load_reference(folder, key, index, plan, report, expected):
    for suffix in (".gz", ".json"):
        name = key+suffix
        require(digest(folder/name) == report["input"]["inputs"][name], name+" digest")
    x, receipt = particles_for_epoch(folder, key, plan, index, expected)
    require(receipt == report["receipts"][key], key+" matched receipt")
    return x


def extract(native, matched, cache):
    control_receipts()
    permit, jobs = full.release.launch()
    require(tuple(permit) == full.response.OUTER, "unexpected clock release")
    plan, reports, source = archive()
    require(source["protocol"]["sha256"] == full.PROTOCOL, "protocol identity")
    cache.mkdir(parents=True, exist_ok=False)
    print("Replaying native Rust receipts, clocks and snapshots", file=sys.stderr, flush=True)
    records, folders = full.check_records(native, native/"middle", jobs)
    require(set(records) == set(RUST), "history inventory")
    groups = full.independent_modes(plan["power"]["mode_edges"])
    require(tuple(map(len, groups)) == MODES, "unexpected modes")
    modes = np.concatenate(groups)
    box = plan["box_length_mpc_over_h"]
    ledger = {}
    # Start with the final epoch so aperture checks can run during the other reductions.
    for index in (3, 1, 2):
        report = reports[index-1]
        folder = matched/str(index)
        expected = common(folder, index, plan, report)
        ids, masses = expected

        def read(key):
            if key in GADGET:
                x = load_reference(folder, key, index, plan, report, expected)
                h = report["receipts"][key]["raw"]["sha256"]
            else:
                p = load_rust(folders[key], records[key], index, plan)
                require(np.array_equal(ids, p["id"]) and np.array_equal(masses, p["mass"]),
                        key+" ID or mass mismatch")
                x = np.column_stack([p[k] for k in "xyz"])
                h = records[key]["files"][f"particles-{index:04}.csv"]
            labels = full.fof_labels(x, masses, ids, box, plan["haloes"]["linking_length_over_spacing"])
            if key in GADGET:
                catalogue(labels, ids, masses, plan, report["haloes"][key])
            spectrum = full.fourier(x, masses, box, modes)
            require(np.isfinite(spectrum).all(), "nonfinite mode")
            path = cache/f"{index}-{key}.npz"
            with path.open("xb") as stream:
                np.savez(stream, raw=h, labels=labels, spectrum=spectrum, positions=x)
            print("Measured", index, key, file=sys.stderr, flush=True)
            return key, digest(path)

        with ThreadPoolExecutor(5) as pool:
            ledger[index] = dict(pool.map(read, CASES))
        (cache/f"{index}.json").write_text(json.dumps(ledger[index], sort_keys=True))
    (cache/"inventory.json").write_text(json.dumps(ledger, sort_keys=True))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("native", "matched", "cache"):
        cli.add_argument(key, type=Path)
    opt = cli.parse_args()
    extract(opt.native, opt.matched, opt.cache)
