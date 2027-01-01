"""Reduce or replay the weak-field z=4 REANA controls in RADIATION.md."""
from hashlib import sha256
import io
import json
from pathlib import Path
import sys
import tarfile


def require(ok, label):
    if not ok:
        raise ValueError(label)


def sha(raw):
    return sha256(raw).hexdigest()


def emit(data):
    return (json.dumps(data, indent=2, sort_keys=True, allow_nan=False)+"\n").encode()


def fractional(x, ref):
    if x == ref:
        return 0.
    require(ref != 0., "nonzero numerator with zero reference")
    return (x-ref)/abs(ref)


def reduce_cases(manifest, read):
    names = ("transfer", "zerotransfer", "finetransfer", "zero", "direct", "gridfine", "prefix", "resume")
    require(set(names) == manifest.keys(), "volume set")
    volumes, reports = {}, {}
    for case in names:
        ref = manifest[case]
        payload = read(case+".json")
        require(sha(payload) == ref["result"] and ref["workflow"]["status"] == "finished", case+" receipt")
        result = json.loads(payload)
        plan = result["plan"]
        v = result["volume"]
        require(result["passed"] and sha(emit(plan)) == result["plan_sha256"] == ref["plan"]
                and plan["case"] == "low-"+case and plan["magnetic_seed"] == 1.e-14
                and plan["ranks"] == v["ranks"] == (4 if case == "resume" else 8), case+" plan")
        require(plan["parent.bin"]["sha256"] ==
                "af8461883330280c0d6a83cacc11d2906c5fdd6d6c19edf2608dab7f59af98bf", "parent")
        require(v["gas_cells"] == v["dark_particles"] == 32**3 and v["min_cell_thermal"] > 0.
                and v["baryon_error"] <= 1.e-9 and v["magnetic"]["energy"] > 0., case+" state")
        require(len(result["commands"]) == 1 and result["commands"][0]["status"] == 0,
                case+" successful MPICH invocation")
        if case.endswith("transfer"):
            require(v["steps"] == v["stars"] == 0 and v["max_volume_change"] <= 1.e-8
                    and v["magnetic"]["peak_potential"] == 0., "initial transfer")
        else:
            # The restart process reports its own updates only. Histories
            # and the decoded step counter include the prefix as well.
            prior = volumes["prefix"]["steps"] if case == "resume" else 0
            require(v["adaptive_updates"] == v["steps"] - prior > 0 and
                    v["rates"]["max_relative_baryon_error"] <= 1.e-9, case+" integrated budget")
        volumes[case] = v
        reports[case] = result
    common = reports["direct"]["plan"]
    for result in reports.values():
        for key in ("build", "revision", "binary", "magnetic_seed"):
            require(result["plan"][key] == common[key], "changed "+key)
    for k in ("finetransfer", "zerotransfer"):
        require(volumes[k]["rows"] == volumes["transfer"]["rows"], "initial rows")
    require(reports["resume"]["plan"]["state.zip"]["sha256"] == reports["prefix"]["state_zip"],
            "prefix identity")
    zero, direct, grid, resume = [volumes[k] for k in ("zero", "direct", "gridfine", "resume")]
    require(direct["radiation"] == grid["radiation"] == resume["radiation"] ==
            volumes["transfer"]["radiation"] == volumes["finetransfer"]["radiation"]
            and direct["radiation"] and not zero["radiation"] and not volumes["zerotransfer"]["radiation"]
            and grid["cooling"] and grid["cooling"] == volumes["finetransfer"]["cooling"]
            and not direct["cooling"], "radiation and grid identities")

    def traits(v):
        return dict(thermal=v["thermal"], **{k: v["sources"][k] for k in ("heated", "cooled", "expected")})

    comparison = {key: fractional(traits(grid)[key], value) for key, value in traits(direct).items()}
    report = {}
    for key, v in volumes.items():
        report[key] = {k: v[k] for k in ("gas_fraction", "stellar_fraction", "stars", "bh", "gas_metals",
                                        "thermal", "magnetic", "steps", "a", "ranks", "rows", "baryon_error")}
        if v["steps"]:
            report[key].update(duration_years=v["rates"]["duration_years"],
                               mean_rates=v["rates"]["mean_rates"],
                               median_thermal_j_kg=v["specific_thermal_j_kg"][2],
                               budget_error=v["rates"]["max_relative_baryon_error"],
                               source_residual=v["source_energy_residual"], **v["sources"])
    return dict(revision=common["revision"], binary=common["binary"]["raw"], cases=report,
                thermal_uv_change=fractional(direct["thermal"], zero["thermal"]),
                fine_relative=comparison, fine_pass=all(abs(d) < .05 for d in comparison.values()),
                restart_rows_exact=direct["rows"] == resume["rows"],
                restart_field_exact=direct["magnetic"] == resume["magnetic"],
                restart_sources_exact=direct["history"] == resume["history"])


def replay(manifest, bundle):
    with tarfile.open(bundle, "r:xz") as archive:
        members = archive.getmembers()
        require(len(members) == len(manifest) and all(m.isfile() and m.size <= 2**20 for m in members)
                and {m.name for m in members} == {k+".json" for k in manifest}, "archive")
        return emit(reduce_cases(manifest, lambda name: archive.extractfile(name).read()))


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    raw = (root/"radiation-cases.json").read_bytes()
    manifest = json.loads(raw)
    bundle = root/"radiation.tar.xz"
    output = root/"radiation.json"
    if len(sys.argv) == 1:
        require(replay(manifest, bundle) == output.read_bytes(), "changed comparison")
        print("Verified", sha(output.read_bytes()))
    else:
        require(sys.argv[1:] == [sha(raw), sha(Path(__file__).read_bytes())], "reduction inputs")
        result = emit(reduce_cases(manifest, lambda n: Path(n).read_bytes()))
        with tarfile.open(bundle, "w:xz", preset=4) as archive:
            for name in sorted(manifest):
                data = Path(name+".json").read_bytes()
                item = tarfile.TarInfo(name+".json")
                item.size = len(data)
                archive.addfile(item, io.BytesIO(data))
        require(replay(manifest, bundle) == result, "archive replay")
        output.write_bytes(result)
        print("BUNDLE", sha(bundle.read_bytes()))
        print("RESULT", sha(result))
