"""One REANA reduction of the real MPI control gate or the full matched histories."""
from hashlib import sha256
import json
from pathlib import Path
import sys

SERIAL = "9179229e3b0084734f834be88268d9aa16ed6e708a623e5df58744f220858bf2"
TABLE = "042cba67ab7251bfc25340e2e50f224fd92b9f18d0f3a924897d3558eced309f"
POLICY = "e3214675018ad866c22f5386e3e46c5e976454b2ce8e4685113655599120153b"
PHASES = [
    ["marker", "start-table", "start-policy", "start-owner"],
    ["read-table", "read-policy", "read-direct", "read-damage"],
    ["pristine-direct", "pristine-line"],
    [f"{state}-{run}" for state in ("cool", "heat") for run in ("line", "direct", "half")],
    ["read-live", "cool-resume", "heat-resume"],
]


def require(ok, label):
    if not ok:
        raise ValueError(label)


def digest(content):
    return sha256(content).hexdigest()


def parent(name):
    if name.startswith("read-"):
        return "cool-half" if name == "read-live" else "marker"
    if name.endswith("-resume"):
        return name.split("-")[0] + "-half"


def records(runs, full):
    build = runs["build"]
    require(build["status"] == "finished" and build["threads"] <= 4, "build")
    require(build["memory.max"] == str(16 << 30), "build memory")
    require(all(row["status"] == 0 for row in build["commands"]), "compile status")
    fmt, lint, compile_only, linked = [row["argv"] for row in build["commands"]]
    require(fmt == ["cargo", "fmt", "--all", "--", "--check"], "format")
    require(lint[1] == "clippy" and lint[-2:] == ["-D", "warnings"], "Clippy")
    require(compile_only[:3] == ["cargo", "build", "--release"] and
            compile_only[-2:] == ["--example", "cosmic-carbon-mpi"] and linked[0] == "ldd", "release")
    jobs = {k["action"]:k for k in runs["cases"]}
    phases = PHASES if full else PHASES[:3]
    require(len(jobs) == len(runs["cases"]) and set(jobs) == set(sum(phases, [])), "case inventory")
    prefix = "om26-ciimp-" + build["plan"][:10] + "-"
    result, costs, drivers = {}, {}, set()
    earliest = runs["end"]
    for phase in phases:
        require(min(jobs[name]["start"] for name in phase) >= earliest, "workflow barrier")
        earliest = max(jobs[name]["end"] for name in phase)
        for name in phase:
            job = jobs[name]
            size = 2 if name == "marker" or name.endswith("-half") else 4
            require(job["workflow"] == prefix + name + ".1" and job["status"] == "finished", name)
            lines = job["receipt"].splitlines()
            drivers.add(tuple(lines[:2]))
            require(digest(job["command"].encode()) + "  execute.sh" in lines, "script")
            require(build["packed"] + "  unit.xz" in lines and str(4 << 30) in lines, "resources")
            require(lines[-3:] == ["status 0", digest(job["progress"].encode()) + "  progress",
                                  digest(job["error"].encode()) + "  error"], "result digest")
            result[name] = report = json.loads(job["progress"])
            require(report["executable"] == build["executable"] and
                    report["mpich"] == build["wheels"]["mpich"][1], "MPI executable")
            require(report["case"] == name and report["ranks"] == job["ranks"] == size, "launch")
            require(report["rejected"] == name.startswith(("read-", "start-")), "vote")
            owners = report["owners"]
            require(len(owners) == len({row["pid"] for row in owners}) == size, "MPI PIDs")
            require(all(o["rank"] == k and o["gas"] == o["dark"] == 4096//size
                        for k, o in enumerate(owners)), "distributed rows")
            costs[name] = {key:max(o[key] for o in owners) for key in
                           ("peak_bytes", "model_s", "setup_s", "advance_s", "write_s")}
            costs[name].update(launcher_s=report["launcher_s"], ranks=size)
            prior = parent(name)
            previous = "none"
            if prior:
                previous = result[prior]["native"]["sha256"]
                require(report["input"] == previous, "checkpoint chain")
                require(digest(jobs[prior]["progress"].encode()) + "  parent.json" in lines and
                        result[prior]["packed"] + "  input.xz" in lines, "verified parent")
                require(report["model"] == result[prior]["model"] and
                        report["states"][0] == result[prior]["states"][-1], "layout at load")
            require(f"python3 -B worker.py {name} {size} {build['executable']} {previous}" in
                    job["command"], "worker arguments")
            if name.endswith("-direct") and name != "read-direct":
                require(report["model"] == "direct", "direct binding")
            else:
                model, rule, table, uv, identity, *limits = report["model"].split()
                generic = name in ("marker", "start-table", "start-policy") or (
                    name.startswith("read-") and name != "read-live")
                require(table == TABLE and uv == "0"*64, "raw line or UV identity")
                require(limits == ["no-extrapolation", "no-shielding", "ionized-zero-z0"], "policy")
                if generic:
                    old = b"C3tab001/opening-Z/no-extrapolation/no-shielding/ionized-zero-z0/"
                    require((model, rule) == ("C3tab001", "opening-Z") and
                            identity == digest(old + bytes(1) + bytes.fromhex(TABLE)), "generic")
                else:
                    require((model, rule, identity) ==
                            ("C3tab002", "pristine-direct-positive-Cplus-ordinary-only", POLICY),
                            "bounded carbon")
            if name == "read-damage":
                require(report["damage"] != previous, "damaged identity")
    require(len(drivers) == 1, "same MPI runtime and case script")
    return result, costs


def relative(x, y):
    return abs(x/y - 1)


def inspect(report, pristine=False):
    first = report["states"][0]
    m0, z0, e0, v0, dark0 = first["totals"]
    require(m0 > 0 and dark0 > 0 and e0 > 0 and v0 > 0, "inventory")
    if pristine:
        require(z0 == 0, "zero tracer")
    else:
        require(relative(z0 / m0, 0.002) <= 1e-10, "carbon fraction")
    max_mass = max_energy = 0.
    a0 = first["a"]
    require(first["step"] == 0 and first["total"] == [0]*18, "opening")
    for k, row in enumerate(report["states"]):
        require(row["step"] == k and row["a"] == a0 * (1 + 0.02*k/16), "requested boundary")
        m, z, e, volume, dark = row["totals"]
        require(volume > 0 and e > 0 and m > 0 and dark > 0, "physical state")
        max_mass = max(max_mass, relative(m, m0), relative(dark, dark0))
        if not pristine:
            max_mass = max(max_mass, relative(z, z0))
        else:
            require(z == 0, "zero metal inventory")
        for field in ("last", "total"):
            budget = row[field]
            require(budget[4:] == [0]*14 and min(budget[:3]) >= 0, "ordinary source")
        max_energy = max(max_energy, abs(e - e0 - row["total"][3])/e0)
    require(max_mass <= 1e-10 and max_energy <= 1e-8, "mass and energy bounds")
    return dict(mass_error=max_mass, thermal_error=max_energy)


def controls(all_runs):
    marker = all_runs["marker"]
    for name in PHASES[0] + PHASES[1]:
        case = all_runs[name]
        require(case["states"] == marker["states"], "same opening orbit")
        for key in ("gas", "dark"):
            require(case["native"][key] == marker["native"][key], "same opening rows")
    direct, line = (all_runs["pristine-" + path] for path in ("direct", "line"))
    require(len(direct["states"]) == 5 and direct["states"] == line["states"],
            "pristine equality at every step")
    require(all(direct["native"][k] == line["native"][k] for k in ("gas", "dark")),
            "pristine native rows")
    result = inspect(line, True)
    cooled = line["states"][-1]["total"][1]
    require(cooled > 0, "pristine direct loss")
    result.update(cooled=cooled, gas_rows=line["native"]["gas"], dark_rows=line["native"]["dark"])
    return result


def exchange(row):
    m, _, e, _, _ = row["totals"]
    elapsed, cooled, heated, _ = row["total"][:4]
    return e*1e6/(m*row["a"]**2), (cooled - heated)*1e6/m, elapsed


def pair(data, label, reference):
    line, direct, half, resume = (data[label + "-" + key] for key in ("line", "direct", "half", "resume"))
    track = line["states"]
    require(track[0] == direct["states"][0], "paired opening")
    require(len(track) == len(direct["states"]) == 5, "step inventory")
    require(half["states"] == track[:3] and resume["states"] == track[2:], "continuation")
    require(resume["native"] == line["native"], "byte exact native checkpoint")
    if label == "cool":
        require(data["read-live"]["states"] == [track[2]], "live reader recovery")
    result = dict(line=inspect(line), direct=inspect(direct), checkpoint=line["native"])
    rows = next(j["progress"] for j in reference["tests"] if j["test"] == f"box_{label}_8_16")
    previous = [list(map(float, s.split()[1:])) for s in rows.splitlines() if s.startswith("BOX ")]
    length = 3.085677581491367e22 / 0.678
    kg = (1.3271244e30 / 6.67430e-11) / 0.678
    errors = [0.]*4
    u0 = exchange(track[0])[0]
    start = track[0]["totals"][2]
    sign = 1 if label == "cool" else -1
    for k in range(1, 5):
        row = track[k]
        m, _, _, volume, _ = row["totals"]
        u, q, t = exchange(row)
        _, passive, direct_time = exchange(direct["states"][k])
        require(t == direct_time and t > 0, "same physical clock")
        require(abs(passive) <= 1e-8*u0 and
                relative(direct["states"][k]["totals"][2], start) <= 1e-8, "passive comparator")
        require(sign*q > 0, "exchange direction")
        rho = m*kg/(volume*(length*row["a"])**3)
        old = previous[k-1]
        require(old[0] == k and old[1] == row["a"], "earlier step")
        errors = [max(err, relative(x, y)) for err, x, y in
                  zip(errors, (u, rho, t, q), (old[5], old[12], old[2], old[6]))]
    require(max(errors) <= 1e-8, "earlier 8-cubed history")
    delta = (direct["states"][-1]["totals"][2] - track[-1]["totals"][2])/start
    require(sign * delta > 1e-5, "effect of carbon")
    result.update(relative_8=dict(zip(("energy", "density", "seconds", "transfer"), errors)),
                  transfer_j_kg=q, direct_transfer_j_kg=passive, elapsed_s=t,
                  final_u_j_kg=u, signed_scaled_energy_effect=delta)
    return result


def main(action):
    full = action == "full"
    runs, serial = Path("runs.json").read_bytes(), Path("serial.json").read_bytes()
    require(digest(serial) == SERIAL, "original expanding reference")
    history = json.loads(runs)
    data, costs = records(history, full)
    result = dict(source=history["build"]["revision"], runs=digest(runs), serial=SERIAL,
                  cases=len(data), costs=costs, pristine=controls(data))
    result["launcher_rank_seconds"] = sum(row["ranks"] * row["launcher_s"] for row in costs.values())
    result["max_peak_bytes_per_rank"] = max(row["peak_bytes"] for row in costs.values())
    if full:
        for label in ("cool", "heat"):
            result[label] = pair(data, label, json.loads(serial))
            line, direct = (costs[label + "-" + key] for key in ("line", "direct"))
            result[label]["advance_ratio"] = line["advance_s"] / direct["advance_s"]
    print(json.dumps(result, indent=2, sort_keys=True, allow_nan=False))


if __name__ == "__main__":
    main(sys.argv[1])
