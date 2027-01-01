"""Cross-check the 64³ weak-field runs and compare both z=4 parents."""
import io
import json
from pathlib import Path
import sys
import tarfile

from radiation import emit, fractional, require, sha


def compare(manifest, read, coarse, ranks=16):
    require(ranks in (8, 16), "registered rank count")
    runs = ("zero", "direct", "gridfine")
    require(set(manifest) == {*runs, "transfer", "zerotransfer", "finetransfer"}, "64³ inventory")
    require(coarse["fine_pass"] and coarse["restart_rows_exact"] and
            coarse["restart_field_exact"] and coarse["restart_sources_exact"], "coarse controls")
    volumes = {}
    for case, evidence in manifest.items():
        raw = read(case+".json")
        result = json.loads(raw)
        plan = result["plan"]
        v = result["volume"]
        require(result["passed"] and evidence["workflow"]["status"] == "finished"
                and sha(raw) == evidence["result"] and
                sha(emit(plan)) == result["plan_sha256"] == evidence["plan"], case+" binding")
        require(plan["case"] == case and plan["revision"] == coarse["revision"] and
                plan["binary"]["raw"] == coarse["binary"] and
                plan["parent.bin"]["sha256"] ==
                "ad00da80139ff88a8ec16dd4b2630e0c45b5b96e21e17953e176166f99f173f8" and
                plan["magnetic_seed"] == 1.e-14 and plan["memory"] == "32Gi" and
                plan["ranks"] == v["ranks"] == ranks, case+" controls")
        require(v["gas_cells"] == v["dark_particles"] == 64**3 and v["min_cell_thermal"] > 0.
                and v["baryon_error"] <= 1.e-9 and v["magnetic"]["energy"] > 0.,
                case+" endpoint")
        if case in runs:
            require(v["a"] == .205 and v["adaptive_updates"] == v["steps"] > 0 and
                    v["rates"]["max_relative_baryon_error"] <= 1.e-9, case+" history")
        else:
            require(v["a"] == .2 and v["steps"] == v["stars"] == 0 and
                    v["max_volume_change"] <= 1.e-8 and v["magnetic"]["peak_potential"] == 0.,
                    case+" transfer")
        volumes[case] = v
    for case in ("zerotransfer", "finetransfer"):
        for key in ("rows", "magnetic"):
            require(volumes[case][key] == volumes["transfer"][key], key+" at transfer")
    zero, direct, grid = [volumes[k] for k in runs]
    require(direct["radiation"] == grid["radiation"] == volumes["transfer"]["radiation"] ==
            volumes["finetransfer"]["radiation"] and direct["radiation"] and not zero["radiation"]
            and not volumes["zerotransfer"]["radiation"] and not direct["cooling"] and
            grid["cooling"] == volumes["finetransfer"]["cooling"] and grid["cooling"], "identities")

    def traits(v):
        return dict(thermal=v["thermal"], **{k: v["sources"][k] for k in ("heated", "cooled", "expected")})

    errors = {key: fractional(traits(grid)[key], value) for key, value in traits(direct).items()}
    report = {}
    changes = {}
    for key, v in volumes.items():
        report[key] = {k: v[k] for k in ("gas_fraction", "stellar_fraction", "stars", "bh", "gas_metals",
                                        "thermal", "magnetic", "steps", "a", "ranks", "rows", "baryon_error")}
        if key in runs:
            report[key].update(duration_years=v["rates"]["duration_years"],
                               mean_rates=v["rates"]["mean_rates"],
                               median_thermal_j_kg=v["specific_thermal_j_kg"][2],
                               budget_error=v["rates"]["max_relative_baryon_error"],
                               source_residual=v["source_energy_residual"], **v["sources"])
            low = coarse["cases"][key]
            changes[key] = dict(thermal_relative=fractional(v["thermal"], low["thermal"]),
                                mean_field_relative=fractional(v["magnetic"]["magnitude"],
                                                               low["magnetic"]["magnitude"]),
                                star_difference=v["stars"]-low["stars"],
                                dense_cells=v["dense_cells"], stellar_mass=v["stellar"])
    return dict(revision=coarse["revision"], binary=coarse["binary"], cases=report,
                change_from_coarse=changes, thermal_uv_change=fractional(direct["thermal"], zero["thermal"]),
                fine_relative=errors, fine_pass=all(abs(d) < .05 for d in errors.values()))


def replay(manifest, bundle, coarse, ranks=16):
    with tarfile.open(bundle, "r:xz") as archive:
        members = archive.getmembers()
        require(len(members) == len(manifest) and all(m.isfile() and m.size <= 2**20 for m in members)
                and {m.name for m in members} == {k+".json" for k in manifest}, "64³ archive")
        return emit(compare(manifest, lambda name: archive.extractfile(name).read(), coarse, ranks))


if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    raw = (root/"resolution-cases.json").read_bytes()
    manifest = json.loads(raw)
    low = (root/"radiation.json").read_bytes()
    coarse = json.loads(low)
    bundle = root/"resolution.tar.xz"
    output = root/"resolution.json"
    ranks = 8 if sys.argv[-1] == "--eight" else 16
    args = sys.argv[1:-1] if ranks == 8 else sys.argv[1:]
    if not args:
        require(replay(manifest, bundle, coarse, ranks) == output.read_bytes(), "changed comparison")
        print("Verified", sha(output.read_bytes()))
    else:
        require(args == [sha(raw), sha(Path(__file__).read_bytes()), sha(low),
                         sha((root/"radiation.py").read_bytes())], "reduction inputs")
        result = emit(compare(manifest, lambda n: Path(n).read_bytes(), coarse, ranks))
        with tarfile.open(bundle, "w:xz", preset=4) as archive:
            for name in sorted(manifest):
                data = Path(name+".json").read_bytes()
                item = tarfile.TarInfo(name+".json")
                item.size = len(data)
                archive.addfile(item, io.BytesIO(data))
        require(replay(manifest, bundle, coarse, ranks) == result, "archive replay")
        output.write_bytes(result)
        print("BUNDLE", sha(bundle.read_bytes()))
        print("RESULT", sha(result))
