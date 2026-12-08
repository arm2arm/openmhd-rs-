"""Prepare the registered C02 motion catalogs and check full-period native selections."""
import argparse
import hashlib
import io
import json
import math
from pathlib import Path
import tempfile
from uuid import UUID


SIZES = (8, 16, 32, 64)
SHAPES = ("regular", "jitter")
MOTIONS = ("fixed", "rigid", "deforming")
WAVES = ("travelling", "standing")
CAPS_PER_AXIS = (16, 32)
LOW_DISSIPATION_POINT = "low-dissipation-point-v1"
QUADRATIC_CELL_AVERAGES = "quadratic-cell-averages-v1"
COMPACT_CELL_AVERAGES = "compact-cell-averages-v1"
BLENDED_CELL_AVERAGES = "blended-cell-averages-v1"
WIDE_CENTER_COMPACT_JUMP = "wide-center-compact-jump-v1"
COMPACT_RESIDUAL_CORRECTION = "compact-cell-averages-residual-correction-v1"
COMPACT_MESH_SCALED_RESIDUAL = "compact-cell-averages-mesh-scaled-residual-v1"
COMPACT_PROJECTED_INITIAL = "compact-cell-averages-projected-initial-v1"
RESIDUAL_SEGMENT_MODES = {
    COMPACT_RESIDUAL_CORRECTION: "residual-segment-v1",
    COMPACT_MESH_SCALED_RESIDUAL: "mesh-scaled-residual-segment-v1",
    COMPACT_PROJECTED_INITIAL: "projected-initial-segment-v1",
}
RESIDUAL_PROFILES = tuple(RESIDUAL_SEGMENT_MODES)
FACE_RECONSTRUCTIONS = frozenset((QUADRATIC_CELL_AVERAGES, COMPACT_CELL_AVERAGES,
                                 BLENDED_CELL_AVERAGES, WIDE_CENTER_COMPACT_JUMP,
                                 *RESIDUAL_PROFILES))
BOOSTS = {1: (2., -1., 0.5), 2: (10., 7., -3.)}
BOOST_MODE = "evolve-compact-cell-averages-boost-v1"
RIGID_VELOCITY = (2., -1., 0.5)
RIGID_REST_FRAME = "rigid-mesh-rest-v1"
RIGID_REST_OPTION = "--rigid-rest-frame"
RIGID_REST_PROFILES = (COMPACT_MESH_SCALED_RESIDUAL, COMPACT_PROJECTED_INITIAL)
SPLIT_BOOST_CHECKPOINT_MODE = "metric-event-split-boost-checkpoint"
SPLIT_BOOST_CHECKPOINT_PROFILE = "m2c-oblique-metric-split-boost-checkpoint-v1"
RESOLVED_FACE_CHECKPOINT_MODE = "metric-event-split-resolved-face-checkpoint"
RESOLVED_FACE_RESUME_MODE = "metric-event-split-resolved-face-resume"
RESOLVED_FACE_CHECKPOINT_PROFILE = "m2c-oblique-metric-split-resolved-face-checkpoint-v1"
RESOLVED_LIMITERS_CHECKPOINT_MODE = "metric-event-split-resolved-limiters-checkpoint"
RESOLVED_LIMITERS_RESUME_MODE = "metric-event-split-resolved-limiters-resume"
RESOLVED_LIMITERS_CHECKPOINT_PROFILE = "m2c-oblique-metric-split-resolved-limiters-checkpoint-v1"
RESOLVED_WINDOW_MODES = {
    RESOLVED_FACE_CHECKPOINT_MODE: RESOLVED_FACE_RESUME_MODE,
    RESOLVED_LIMITERS_CHECKPOINT_MODE: RESOLVED_LIMITERS_RESUME_MODE,
}
RESOLVED_RESUME_PARENTS = {resume: first for first, resume in RESOLVED_WINDOW_MODES.items()}
ROUNDED_CHART = "rounded-unit-v1"
ROUNDED_CHART_FIRST_WINDOW = 10
ROUNDED_CHART_MIGRATION = "m2c-b01-rounded-chart-parent-v1"
SPLIT_CHECKPOINT_PROFILES = {
    SPLIT_BOOST_CHECKPOINT_MODE: SPLIT_BOOST_CHECKPOINT_PROFILE,
    RESOLVED_FACE_CHECKPOINT_MODE: RESOLVED_FACE_CHECKPOINT_PROFILE,
    RESOLVED_FACE_RESUME_MODE: RESOLVED_FACE_CHECKPOINT_PROFILE,
    RESOLVED_LIMITERS_CHECKPOINT_MODE: RESOLVED_LIMITERS_CHECKPOINT_PROFILE,
    RESOLVED_LIMITERS_RESUME_MODE: RESOLVED_LIMITERS_CHECKPOINT_PROFILE,
}
DOMAIN = b"domain periodic 0 0 0 1 1 1\n"
ZERO_TAIL = b" 0 0 0 0\n"

# Immutable published indices of the eight measured parent meshes, relative to
# tests/reference/m2c_oblique_wave. The grouped indices serve several catalogs.
N8_INDEX = ("1ef448a3a0/fixed-n8-catalogs.json",
            "725c3000184edba1935ff0c3f80cf1956ba61630c53d18a4d0067aa56ee1e7b3")
JITTER_INDEX = ("1ef448a3a0/fixed-jitter-catalogs.json",
                "90d34bd4623d810396a91392889c93b658a0cefd55a7710be8c4760c2c04d41c")
REGULAR_INDICES = {
    16: "4589d1360454cdbdc4d9f1049f56dd4a1f73d4b6673a1d3639bd3ce3f0ce5b6c",
    32: "419aa62982bcd432ee4791ca38169a735480e9c757d48d74fbcba84bf254cc66",
    64: "af0802a0e0f4d0ba049433d0def742fe2ed05b64580c745de63d97e81ddd2857",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def encode(value):
    return (json.dumps(value, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()


def index_for(n, mesh):
    require(type(n) is int and n in SIZES and mesh in SHAPES, "registered C02 mesh")
    if n == 8:
        return N8_INDEX
    if mesh == "jitter":
        return JITTER_INDEX
    return f"53556f97e7/initial-n{n}-regular.json", REGULAR_INDICES[n]


def parent(index_bytes, n, mesh):
    index_path, pin = index_for(n, mesh)
    require(sha(index_bytes) == pin, "published mesh index")
    index = json.loads(index_bytes)
    if n == 8:
        row = index["meshes"][mesh]
    elif mesh == "jitter":
        row, = (r for r in index["results"] if r["n"] == n)
    else:
        row = index["mesh"]
    return dict(workflow=str(UUID(row["workflow"])), catalog_sha256=row["catalog"],
                receipt_sha256=row["receipt"], index=index_path, index_sha256=pin)


def cyclic_sine(x):
    # Evaluate reflected regular planes at the same reduced argument. This is
    # sin(2*pi*x) for the stored binary64 x in [0, 1), including seam zeros.
    half = x if x < 0.5 else x - 0.5
    value = math.sin(math.tau * min(half, 0.5 - half))
    return value if x < 0.5 else -value


def velocity_words(motion, point):
    if motion == "fixed":
        return b"0 0 0"
    if motion == "rigid":
        return " ".join(format(v, ".17g") for v in RIGID_VELOCITY).encode("ascii")
    require(motion == "deforming", "registered generator motion")
    velocity = [0.05 * cyclic_sine(point[j]) for j in (1, 2, 0)]
    return " ".join(format(v, ".17g") if v else "0" for v in velocity).encode("ascii")


def catalog_rows(catalog, n):
    stream = io.BytesIO(catalog)
    require(stream.readline() == DOMAIN, "unit periodic domain")
    for i in range(n**3):
        row = stream.readline()
        require(row.endswith(b"\n"), "incomplete C02 owner inventory")
        words = row[:-1].split(b" ")
        require(len(words) == 12 and words[:2] == [b"cell", f"{73:016x}{i:016x}".encode()]
                and words[5:8] == [b"0"]*3 and words[11] == b"0", "owner, winding or sound speed")
        position = tuple(map(float, words[2:5]))
        require(all(0. <= x < 1. for x in position), "initial generator position")
        yield b" ".join(words[:8]), position, b" ".join(words[8:11])
    require(not stream.read(1), "extra C02 catalog records")


def receipt(catalog, n, mesh, motion, origin):
    return dict(schema="m2c-evolution-catalog-v1", n=n, mesh=mesh, motion=motion,
                owners=n**3, catalog_bytes=len(catalog), catalog_sha256=sha(catalog), parent=origin)


def prepare(fixed, fixed_receipt, index, n, mesh, motion):
    origin = parent(index, n, mesh)
    require(sha(fixed) == origin["catalog_sha256"] and sha(fixed_receipt) == origin["receipt_sha256"],
            "original measured catalog and receipt")
    meta = json.loads(fixed_receipt)
    require(meta["schema"] == "m2c-fixed-wave-generators-v1" and meta["n"] == n and meta["mesh"] == mesh
            and meta["owners"] == n**3 and meta["catalog_sha256"] == sha(fixed)
            and meta["catalog_bytes"] == len(fixed), "measured mesh metadata")
    out = io.BytesIO()
    out.write(DOMAIN)
    for prefix, pos, velocity in catalog_rows(fixed, n):
        require(velocity == b"0 0 0", "original fixed velocity")
        out.write(prefix + b" " + velocity_words(motion, pos) + b" 0\n")
    catalog = out.getvalue()
    require(motion != "fixed" or catalog == fixed, "fixed catalog byte identity")
    return catalog, receipt(catalog, n, mesh, motion, origin)


def selections(n, mesh, motion):
    index_for(n, mesh)
    require(motion in MOTIONS, "registered generator motion")
    cpu, mem, seconds = (8, "32Gi", 43200) if n == 64 else (4, "16Gi", 14400)
    return [dict(n=n, mesh=mesh, motion=motion, wave=wave, cap_count=n*k, threads=cpu,
                 memory=mem, seconds=seconds, args=["evolve", wave, "catalog.txt", str(cpu), str(n*k)])
            for wave in WAVES for k in CAPS_PER_AXIS]


def prepared_selections(witness):
    return [dict(selection, program="m2c-alfven", catalog_sha256=witness["catalog_sha256"],
                 catalog_receipt_sha256=sha(encode(witness)))
            for selection in selections(witness["n"], witness["mesh"], witness["motion"])]


def evolution_profile(case):
    if "face_reconstruction" in case:
        profile = case["face_reconstruction"]
        require("induction_transport" not in case
                and type(profile) is str and profile in FACE_RECONSTRUCTIONS,
                "unsupported or mixed face reconstruction profile")
        return profile
    if "induction_transport" in case:
        require(case["induction_transport"] == LOW_DISSIPATION_POINT, "unsupported induction transport profile")
        return LOW_DISSIPATION_POINT
    return None


def boost_velocity(case):
    if "frame" in case:
        require(case["frame"] == RIGID_REST_FRAME and case["motion"] == "rigid"
                and "boost" not in case, "registered rigid mesh rest frame")
        return tuple(-speed for speed in RIGID_VELOCITY)
    if "boost" not in case:
        return (0., 0., 0.)
    index = case["boost"]
    require(type(index) is int and index in BOOSTS, "registered B01 boost")
    return BOOSTS[index]


def split_checkpoint_translation(case):
    """Return the common translation for the registered split B01 window."""
    args = case.get("args")
    if not args or args[0] not in SPLIT_CHECKPOINT_PROFILES:
        return None
    index = case.get("boost")
    window = case["window"]
    require((case["n"], case["mesh"], case["motion"], case["event_level"],
             case["cap_count"], case["threads"]) == (8, "regular", "deforming", 8, 128, 4)
            and type(window) is int and (window > 1 if args[0] in RESOLVED_RESUME_PARENTS else window == 1)
            and type(index) is int and (index == 0 or index in BOOSTS), "registered split B01 window")
    return (0., 0., 0.) if index == 0 else BOOSTS[index]


def verify_selection(case, catalog, witness, index):
    n, mesh, motion = case["n"], case["mesh"], case["motion"]
    origin = parent(index, n, mesh)
    require(sha(witness) == case["catalog_receipt_sha256"] and sha(catalog) == case["catalog_sha256"]
            and witness == encode(receipt(catalog, n, mesh, motion, origin)), "motion catalog receipt")
    allowed = selections(n, mesh, motion)
    profile = evolution_profile(case)
    if "frame" in case:
        boost_velocity(case)
        require(profile in RIGID_REST_PROFILES, "mesh rest frame requires a mesh-scaled full period")
        for selection in allowed:
            selection["args"][0] = "evolve-" + profile
            selection["args"].insert(0, RIGID_REST_OPTION)
    elif "boost" in case:
        boost_velocity(case)
        require(profile == COMPACT_CELL_AVERAGES and motion in ("fixed", "rigid"),
                "B01 requires fixed or rigid compact wave input")
        for selection in allowed:
            selection["args"][0] = BOOST_MODE
            selection["args"].append(str(case["boost"]))
    elif profile is not None:
        for selection in allowed:
            selection["args"][0] = "evolve-" + profile
        if profile == COMPACT_MESH_SCALED_RESIDUAL and (n, mesh, motion) == (32, "regular", "fixed"):
            allowed += [dict(selection, seconds=28800) for selection in allowed
                        if selection["wave"] == "standing" and selection["cap_count"] == 16 * n]
    require(case["program"] == "m2c-alfven" and any(all(type(case.get(k)) is type(v) and case[k] == v
                for k, v in selection.items()) for selection in allowed), "full-period native selection or resources")
    fixed_hash = hashlib.sha256(DOMAIN)
    for prefix, pos, actual_velocity in catalog_rows(catalog, n):
        require(actual_velocity == velocity_words(motion, pos), "prescribed velocity words")
        fixed_hash.update(prefix + ZERO_TAIL)
    require(fixed_hash.hexdigest() == origin["catalog_sha256"], "original owner and coordinate words")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="operation", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("n", type=int, choices=SIZES)
    p.add_argument("mesh", choices=SHAPES)
    p.add_argument("motion", choices=MOTIONS)
    p.add_argument("fixed_catalog", type=Path)
    p.add_argument("fixed_receipt", type=Path)
    p.add_argument("published_index", type=Path)
    p.add_argument("destination", type=Path)
    sub.add_parser("run")
    args = parser.parse_args()
    if args.operation == "run":
        verify_selection(json.loads(Path("case.json").read_bytes()), Path("catalog.txt").read_bytes(),
                         Path("catalog.json").read_bytes(), Path("mesh-index.json").read_bytes())
        from run import main as launch  # Staged reana/m2c_spatial_case.py.
        launch()
        return
    index = args.published_index.read_bytes()
    catalog, witness = prepare(args.fixed_catalog.read_bytes(), args.fixed_receipt.read_bytes(),
                               index, args.n, args.mesh, args.motion)
    require(not args.destination.exists(), "destination already exists")
    args.destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=args.destination.parent) as tmp:
        work = Path(tmp) / "prepared"
        work.mkdir()
        (work / "catalog.txt").write_bytes(catalog)
        (work / "catalog.json").write_bytes(encode(witness))
        (work / "mesh-index.json").write_bytes(index)
        (work / "selections.json").write_bytes(encode(prepared_selections(witness)))
        work.rename(args.destination)


if __name__ == "__main__":
    main()
