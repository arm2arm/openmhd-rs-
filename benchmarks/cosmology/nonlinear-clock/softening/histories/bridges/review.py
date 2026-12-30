"""Check REANA evidence, reconcile original group identities and export the link tables."""
import argparse
import gzip
from hashlib import sha256
import json
from math import sqrt
from pathlib import Path
import struct
import sys

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "matched-objects"
sys.path.insert(0, str(OLD))
from links import LENGTH, LINK, SEARCH, PAIRS, require
from kinematics import CAPS
from subset import plan_for, encode

CLOCKS = (*CAPS, "gadget-base", "gadget-time", "gadget-force")
ORDERED = json.loads((OLD/"spatial.json").read_bytes())
NATIVE = json.loads(gzip.decompress((HERE.parent/"full.json.gz").read_bytes()))["epochs"][-1]
IMAGE = ORDERED[CLOCKS[0]]["image_sha256"]


def digest(blob):
    return sha256(blob).hexdigest()


def read(name):
    return json.loads((HERE/name).read_bytes())


def check(job, args, inputs, memory):
    lines = job["receipt"].splitlines()
    out = digest(job["progress"].encode())
    require(job["args"] == args and job["inputs"] == inputs and job["image_sha256"] == IMAGE
            and all(h + "  " + f in lines for f, h in inputs.items())
            and job["threads"] == job["cpu"] == 1 and job["memory"] == memory
            and job["output_sha256"] == out and lines[-2:] == ["status 0", out + "  progress"],
            job["name"] + " receipt")


def files(*names):
    return {f: digest(((OLD if f == "spatial.py" else HERE)/f).read_bytes()) for f in names}


def controls(kind):
    if kind == "offset":
        path, method = "offset-controls.json", "test_offset.Offset.test_"
        keys = {"choices", "seam"}
        inputs = files("links.py", "spatial.py", "kinematics.py", "offset.py", "test_offset.py")
    elif kind == "velocity":
        path, method = "velocity-controls.json", "test_kinematics.Kinematics.test_"
        keys = {"constant", "transverse", "clipped", "chain"}
        inputs = files("links.py", "spatial.py", "kinematics.py", "test_kinematics.py")
    else:
        path, method = "controls.json", "test_links.Links.test_"
        keys = {"seam", "outsider", "redundant", "majority", "invalid"}
        inputs = files("links.py", "spatial.py", "test_links.py")
    jobs = read(path)
    require(set(jobs) == keys, path)
    for k, job in jobs.items():
        check(job, ["python3", "-B", "-m", "unittest", "-v", method + k], inputs, "1Gi")
        require(job["progress"].startswith("test_" + k + " ")
                and job["progress"].endswith("OK\n"), k)


def records():
    controls("links")
    jobs = read("catalogues.json")
    original = json.loads(gzip.decompress((OLD/"objects.json.gz").read_bytes()))
    require(set(jobs) == set(CLOCKS) and len({j["name"] for j in jobs.values()}) == 7, "catalogues")
    output = {}
    for key in CLOCKS:
        job = jobs[key]
        inputs = files("links.py", "spatial.py", "contributors.json")
        inputs["ordered.bin"] = ORDERED[key]["inputs"]["ordered.bin"]
        check(job, ["python3", "-B", "links.py", key], inputs, "2Gi")
        r = json.loads(job["progress"])
        require((r["name"], r["link"], r["search"]) == (key, LINK, SEARCH), key)
        output[key] = r["pairs"]
        for leader, _ in PAIRS:
            i = str(leader)
            ref = [original["groups"][i]["measurements"][key],
                   original["local_anchors"][key][i]["secondary"]]
            row = output[key][i]
            for a, b, field in zip(row["at_link"], ref, ("primary", "secondary"), strict=True):
                require((a["leader"], a["size"], a[field]) == (b["leader"], b["size"], b["shared"]),
                        key + " mismatch for " + i)
            require(row["joined"] == (ref[0]["leader"] == ref[1]["leader"]), key + " join")
    return output


def roles(rows):
    result = {}
    for key, pairs in rows.items():
        for leader, pair in pairs.items():
            for kind, edges in (("transition", [pair["transition"]]), ("cut", pair["cuts"])):
                for edge in edges:
                    if edge:
                        indices = tuple(edge["ids"])
                        meta = result.setdefault(indices, {"leader": leader, "transition": [], "cut": []})
                        require(leader == meta["leader"], "ambiguous pair")
                        meta[kind].append(key)
    return result


def candidates(rows):
    chosen = roles({k: rows[k] for k in CAPS})
    return (json.dumps(sorted(chosen)) + "\n").encode()


def packet(folder, key):
    blob = (folder/(key + ".bin")).read_bytes()
    require(digest(blob) == ORDERED[key]["inputs"]["ordered.bin"], key + " packet")
    return blob


def extract(native, key):
    """Export ordered terminal positions and velocities from the pinned native CSV."""
    data = (native/key/"particles-0003.csv").read_bytes()
    require(digest(data) == NATIVE["snapshot_sha256"][key], key + " native hash")
    header, *rows = data.splitlines()
    require(header == b"id,mass,x,y,z,vx,vy,vz,qx,qy,qz" and len(rows) == 64**3, key)
    positions, velocities = bytearray(), bytearray()
    last = -1
    for row in rows:
        number, _, *values = row.split(b",")
        i = int(number)
        x, y, z, vx, vy, vz, qx, qy, qz = map(float, values)
        require(i > last and (vx, vy, vz) == (qx, qy, qz), key + " ID or momentum")
        positions.extend(struct.pack("<Qddd", i, x, y, z))
        velocities.extend(struct.pack("<ddd", vx, vy, vz))
        last = i
    require(digest(positions) == ORDERED[key]["inputs"]["ordered.bin"], key + " coordinates")
    return positions, velocities


def stage(rows, native, target):
    target.mkdir(parents=True, exist_ok=False)
    (target/"candidates.json").write_bytes(candidates(rows))
    for k in CAPS:
        x, v = extract(native, k)
        (target/(k + ".bin")).write_bytes(x)
        (target/(k + "-v.bin")).write_bytes(v)


def select(rows, folder):
    """Retain the coordinates of the same endpoints everywhere, including distant pairs."""
    selected = {i for edge in roles(rows) for i in edge}
    points = {}
    for key in CLOCKS:
        values = struct.iter_unpack("<Qddd", packet(folder, key))
        points[key] = {str(i): xyz for i, *xyz in values if i in selected}
        require(len(points[key]) == len(selected), key + " selected IDs")
    return points


def links(rows, points):
    lengths = {}
    for (i, j), role in roles(rows).items():
        lengths[i, j] = {}
        for key in CLOCKS:
            p = points[key]
            # Match the REANA interpreter's left-to-right accumulation. Recent
            # Python versions compensate float sum(), changing some last bits.
            d2 = 0.
            for u, v in zip(p[str(i)], p[str(j)], strict=True):
                raw = abs(u - v)
                d2 += min(raw, LENGTH - raw)**2
            length = sqrt(d2)
            lengths[i, j][key] = length
            if key in role["transition"]:
                event = rows[key][role["leader"]]["transition"]
                require(event["distance"] == length and event["margin"] == length - LINK,
                        key + " transition distance")
            if key in role["cut"]:
                require(length <= LINK, key + " cut distance")
    return lengths


def verify_velocities(rows, lengths, native):
    controls("velocity")
    jobs = read("velocities.json")
    require(set(jobs) == set(CAPS) and len({j["name"] for j in jobs.values()}) == 4, "velocity jobs")
    for key, job in jobs.items():
        inputs = files("links.py", "spatial.py", "kinematics.py", "contributors.json")
        inputs["ordered.bin"] = ORDERED[key]["inputs"]["ordered.bin"]
        inputs["candidates.json"] = digest(candidates(rows))
        inputs["velocities.bin"] = (digest(extract(native, key)[1]) if native
                                    else job["inputs"]["velocities.bin"])
        check(job, ["python3", "-B", "kinematics.py", key], inputs, "2Gi")
        r = json.loads(job["progress"])
        require((r["name"], r["cap"]) == (key, CAPS[key])
                and r["radius"] >= LINK + 2 * r["maximum"], key + " shift")
        require([v[:2] for v in r["intervals"]] == json.loads(candidates(rows)), key + " candidates")
        for i, j, low, current, high in r["intervals"]:
            require(low <= current == lengths[i, j][key] <= high, key + " distances")
        for leader, obj in rows[key].items():
            record = r["pairs"][leader]
            require(record["now"] == dict(joined=obj["joined"], groups=obj["at_link"])
                    and record["possible"]["joined"] >= obj["joined"] >= record["persistent"]["joined"],
                    key + " graph mismatch")


def verify_offsets(rows, staged):
    controls("offset")
    jobs = read("offsets.json")
    needed = set()
    for key, raw in read("velocities.json").items():
        bounds = json.loads(raw["progress"])
        for pair in PAIRS:
            plan = plan_for(key, pair, bounds, rows)
            r = plan["bounds"]
            if r["possible"]["joined"] == r["persistent"]["joined"]:
                continue
            name = key + "-" + str(pair[0])
            needed.add(name)
            job = jobs[name]
            inputs = files("links.py", "spatial.py", "kinematics.py", "contributors.json", "offset.py")
            inputs["plan.json"] = digest(encode(plan))
            inputs["subset.bin"] = (digest((staged/name/"subset.bin").read_bytes()) if staged
                                    else job["inputs"]["subset.bin"])
            check(job, ["python3", "-B", "offset.py"], inputs, "1Gi")
            result = json.loads(job["progress"])
            target = next(x for x in bounds["intervals"] if x[:2] == plan["ids"])
            extreme = target[4] if r["now"]["joined"] else target[2]
            # Computing shifted positions before subtracting adds coordinate roundoff.
            require(abs(result["offset"]) <= CAPS[key]
                    and abs(extreme - result["separation"]) <= 1.e-13, name + " offset")
    require(set(jobs) == needed and len({j["name"] for j in jobs.values()}) == len(needed),
            "offset inventory")


def timing(rows):
    jobs = read("offsets.json")
    print("primary", "clock", "persistent", "now", "possible", "critical_min", "critical_max",
          "offset", "shifted_distance", "shifted_join", "primary_size", sep="\t")
    for pair in PAIRS:
        i = str(pair[0])
        for key in CAPS:
            r = json.loads(read("velocities.json")[key]["progress"])
            flags = [int(r["pairs"][i][k]["joined"]) for k in ("persistent", "now", "possible")]
            ids = rows[key][i]["transition"]["ids"]
            edge = next(x for x in r["intervals"] if x[:2] == ids)
            extra = ["-"] * 4
            if flags[0] != flags[2]:
                test = json.loads(jobs[key + "-" + i]["progress"])
                extra = [test["offset"], test["separation"], int(test["joined"]), test["groups"][0]["size"]]
            print(i, key, *flags, edge[2], edge[4], *extra, sep="\t")


def table(rows, lengths):
    print("primary", "id1", "id2", "transition", "cut", *CLOCKS, sep="\t")
    for (i, j), role in sorted(roles(rows).items(), key=lambda item: (int(item[1]["leader"]), item[0])):
        margins = [f"{lengths[i, j][key] - LINK:.9f}" for key in CLOCKS]
        print(role["leader"], i, j, ",".join(role["transition"]) or "-",
              ",".join(role["cut"]) or "-", *margins, sep="\t")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--native", type=Path, help="directory with the original Rust trajectories")
    cli.add_argument("--ordered", type=Path, help="ordered snapshots from the earlier study")
    cli.add_argument("--subsets", type=Path, help="directory containing staged common-offset subsets")
    modes = cli.add_mutually_exclusive_group()
    modes.add_argument("--timing", action="store_true", help="emit endpoint timing bounds")
    modes.add_argument("--stage", type=Path, help="prepare velocity packets from --native")
    modes.add_argument("--points", action="store_true", help="emit selected coordinates from --ordered")
    args = cli.parse_args()
    measured = records()
    if args.stage:
        require(args.native is not None, "supply --native")
        stage(measured, args.native, args.stage)
    elif args.points:
        require(args.ordered is not None, "supply --ordered")
        print(json.dumps(select(measured, args.ordered), sort_keys=True))
    else:
        saved = read("points.json")
        if args.ordered:
            require(select(measured, args.ordered) == saved, "retained coordinates")
        distances = links(measured, saved)
        verify_velocities(measured, distances, args.native)
        verify_offsets(measured, args.subsets)
        if args.timing:
            timing(measured)
        else:
            table(measured, distances)
