"""Extract the knowledge-graph and development-history dataset from git.

Usage: python3 extract.py REPO SNAPSHOT_SHA OUT.json
Read-only on REPO (a scratch clone).  Text files only; frozen evidence copies,
third-party license/dependency texts and the prompt log are excluded.
"""
import collections
import datetime as dt
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import catalog  # noqa: E402

REPO, SNAP, OUT = sys.argv[1:4]
TZ = dt.timezone(dt.timedelta(hours=1))  # Europe/Berlin in November and December (CET)


def git(*args):
    return subprocess.run(["git", "-C", REPO, *args], check=True, capture_output=True).stdout


TEXT_RE = re.compile(r"\.(md|rs|py|toml|yaml|yml)$|sources\.json$|^docs/provenance/.*\.json$")
# Frozen evidence copies, third-party licence texts, the prompt log and this
# graph's own files (which name every work) are not counted.
EXCL_RE = re.compile(r"/frozen_source/|/evidence/documents/|dependency_audit/|^prompt\.md$|^docs/KNOWLEDGE_GRAPH\.md$|"
                     r"^docs/images/knowledge_graph/|^docs/data/knowledge_graph/|^scripts/knowledge_graph/")
WEIGHT = {"rust": 3, "source": 2, "doc": 1, "python": 1, "config": 1}


def ftype(path):
    if path.endswith(".rs"):
        return "rust"
    if path.endswith(".py"):
        return "python"
    if path.endswith(".md"):
        return "doc"
    if path.endswith(".json"):
        return "source"
    return "config"


PROJ_RULES = [
    ("M0 specification", r"^(docs/(PAPER_IMPLEMENTATION_SPEC|M0_|NUMERICS)|benchmarks/m0/|scripts/check_m0)"),
    ("M4 local timesteps", r"local_steps|^benchmarks/m4/|^tests/reference/m4_"),
    ("M3 parallel", r"^(crates/mhd-parallel/|apps/openmhd-mpi/|docs/(M3_|PARALLEL_HPC|THREADING)|reana/m3/|benchmarks/m3/)"),
    ("Gravity & galaxies", r"^(crates/(gravity|galaxy-types|galaxy-ism|galaxy-sim|cosmology)/|benchmarks/(cosmology|galaxy|gravity)/|docs/C[123]_|docs/galaxy/(G1_|GRAVITY|SPHERICAL|EQUILIBRIUM|COMPOUND|AXISYMMETRIC|NBODY|RANDOM_SAMPLING|STATIC_GRAVITY|g1_|gravity|spherical|equilibrium|compound|axisymmetric|random_sampling)|docs/GALAXY_MERGER_PLAN|tools/galaxy)"),
    ("ISM physics", r"^docs/galaxy/(COOLING|ISM_|cooling|ism_)"),
    ("M2 3D mesh & MHD", r"^(crates/moving-mesh/(src/three_d|examples/(geometry3|kinetic|lloyd3|moving-voronoi3)|tests/.*3)|crates/mhd-vector-pot/(src/(moving3|auxiliary3|operators3)|examples/m2|tests/m2)|docs/galaxy/|benchmarks/m2/|tests/reference/m2|docs/MESH_MOTION_3D)"),
    ("Disc physics", r"^(benchmarks/discs/|docs/galaxy/M6_|crates/mhd-vector-pot/(src/shearing|examples/magnetic-disc)|apps/openmhd-mpi/examples/magnetic-disc)"),
    ("M1 2.5D MHD", r"^(crates/(mhd-core|mhd-planar|mhd-vector-pot|moving-mesh|mhd-io)/|apps/(openmhd|field-loop)/|docs/(M1_|CORE_FLUX|COUPLED_2D|VECTOR_POTENTIAL|KINEMATIC_2D|MESH_|CHECKPOINT|DEGENERATE)|tests/reference/m1|benchmarks/m1/)"),
    ("Project docs", r"^(README|HISTORY|AGENTS|CONTRIBUTING)\.md$|^docs/|^codex/"),
    ("Tooling & workflows", r"^(scripts|tools|reana|tests|examples)/|^reana\.yaml|^Cargo|^rust-toolchain"),
]
PROJ_RULES = [(n, re.compile(r)) for n, r in PROJ_RULES]


def proj_area(path):
    for name, rx in PROJ_RULES:
        if rx.search(path):
            return name
    return "Other"


THREE_D = re.compile(r"shearing|magnetic-disc|three_d|3[._/-]|3\.rs$|m2[abc]?[-_]|moving3|operators3|auxiliary3|kinetic|lloyd|motion_gates|event_|harmonic|helix")
CODE_CATS = ["2.5D MHD solver", "2D Voronoi mesh", "3D mesh & MHD", "Gravity & galaxies", "MPI & parallel", "I/O"]


def code_cat(path):
    if not (path.startswith("crates/") or path.startswith("apps/")):
        return None
    if re.match(r"crates/(gravity|galaxy-types|galaxy-ism|galaxy-sim|cosmology)/|apps/openmhd-mpi/examples/(isolated-merger|merger/)", path):
        return "Gravity & galaxies"
    if re.match(r"crates/mhd-parallel/|apps/openmhd-mpi/", path):
        return "MPI & parallel"
    if path.startswith("crates/mhd-io/"):
        return "I/O"
    if re.match(r"crates/(moving-mesh|mhd-vector-pot)/", path) and THREE_D.search(path.split("/", 2)[2]):
        return "3D mesh & MHD"
    if path.startswith("crates/moving-mesh/"):
        return "2D Voronoi mesh"
    return "2.5D MHD solver"


WORKS = catalog.W
def ws_tolerant(pattern):
    """Let literal spaces outside character classes match any whitespace (citations wrap across lines)."""
    out, depth, esc = [], 0, False
    for ch in pattern:
        if esc:
            out.append(ch)
            esc = False
            continue
        if ch == "\\":
            out.append(ch)
            esc = True
            continue
        if ch == "[":
            depth += 1
        elif ch == "]" and depth:
            depth -= 1
        out.append(r"\s+" if ch == " " and depth == 0 else ch)
    return "".join(out).replace(r"\s+?", r"\s*")


PATS = [(w["id"], [re.compile(ws_tolerant(p)) for p in w["patterns"]]) for w in WORKS]


def scan_text(text):
    found = {}
    for wid, pats in PATS:
        n = 0
        for p in pats:
            n += len(p.findall(text))
        if n:
            found[wid] = n
    return found


class BlobReader:
    def __init__(self):
        self.p = subprocess.Popen(["git", "-C", REPO, "cat-file", "--batch"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        self.cache = {}

    def text(self, sha):
        self.p.stdin.write((sha + "\n").encode())
        self.p.stdin.flush()
        header = self.p.stdout.readline().decode().split()
        if len(header) != 3 or header[:2] != [sha, "blob"]:
            raise ValueError(f"unexpected blob response for {sha}")
        size = int(header[2])
        data = self.p.stdout.read(size)
        self.p.stdout.read(1)
        return data.decode("utf-8", errors="replace")

    def info(self, sha):
        if sha in self.cache:
            return self.cache[sha]
        text = self.text(sha)
        lines = text.count("\n") + (1 if text and not text.endswith("\n") else 0)
        res = (lines, scan_text(text))
        self.cache[sha] = res
        return res


def tree_entries(commit):
    out = []
    for line in git("ls-tree", "-r", "-z", commit).split(b"\0"):
        if not line:
            continue
        meta, path = line.split(b"\t", 1)
        mode, typ, sha = meta.split()
        path = path.decode()
        if typ != b"blob" or not TEXT_RE.search(path) or EXCL_RE.search(path):
            continue
        out.append((path, sha.decode()))
    return out


reader = BlobReader()

# ---------------------------------------------------------------- final snapshot
final = {w["id"]: dict(files=[], by_type=collections.Counter(), by_area=collections.Counter(), mentions=0) for w in WORKS}
final_loc = collections.Counter()
entries = tree_entries(SNAP)
for path, sha in entries:
    lines, found = reader.info(sha)
    cat = code_cat(path) if path.endswith(".rs") else None
    if cat:
        final_loc[cat] += lines
    for wid, n in found.items():
        f = final[wid]
        f["files"].append([path, n])
        f["by_type"][ftype(path)] += 1
        f["by_area"][proj_area(path)] += 1
        f["mentions"] += n
for wid, f in final.items():
    f["files"].sort(key=lambda x: (-x[1], x[0]))
    f["strength"] = sum(WEIGHT[t] * c for t, c in f["by_type"].items())
    f["n_files"] = len(f["files"])
    f["by_type"] = dict(f["by_type"])
    f["by_area"] = dict(f["by_area"])

# ---------------------------------------------------------------- reconstructed project state over time
# Replay each reachable commit in topological order, using author times for
# the six-hour cuts. A merge may keep a first-parent file over a conflicting
# edit. Replay its resolution against *each* parent so those choices also win.
raw = git("log", SNAP, "--diff-merges=separate", "--no-renames", "--topo-order", "--reverse", "--raw", "--no-abbrev",
          "--format=@@%H%x09%at").decode("utf-8", "replace")
changes = []  # in topological (parent-before-child) order: (author_time, [(status, path, newsha)])
cur = None
for line in raw.split("\n"):
    if line.startswith("@@"):
        h, at = line[2:].split("\t")
        cur = (int(at), [])
        changes.append(cur)
    elif line.startswith(":") and cur is not None:
        meta, path = line.split("\t", 1)
        parts = meta.split()
        newsha, status = parts[3], parts[4]
        if TEXT_RE.search(path) and not EXCL_RE.search(path):
            cur[1].append((status, path, newsha))
t0 = dt.datetime.fromtimestamp(min(at for at, _ in changes), TZ).replace(hour=0, minute=0, second=0)
snap_ct = int(git("log", "-1", "--format=%ct", SNAP).decode().strip())
grid = []
t = t0 + dt.timedelta(hours=6)
while t.timestamp() < snap_ct:
    grid.append(t)
    t += dt.timedelta(hours=6)

series = []


def aggregate(items):
    loc = collections.Counter()
    py_loc = doc_loc = 0
    nfiles = collections.Counter()
    strength = collections.Counter()
    for path, sha in items:
        lines, found = reader.info(sha)
        if path.endswith(".rs"):
            cat = code_cat(path)
            if cat:
                loc[cat] += lines
        elif path.endswith(".py"):
            py_loc += lines
        elif path.endswith(".md"):
            doc_loc += lines
        for wid in found:
            nfiles[wid] += 1
            strength[wid] += WEIGHT[ftype(path)]
    return dict(loc=dict(loc), py_loc=py_loc, doc_loc=doc_loc, nfiles=dict(nfiles), strength=dict(strength))


def state_at(limit):
    # Every commit authored by `limit` (each merge diff against a parent
    # carries conflict resolutions and ports done in the merge itself), applied
    # in topological order so later rebased edits win as in the merged history.
    st = {}
    for at, ch in changes:
        if at <= limit:
            for status, path, newsha in ch:
                if status == "D":
                    st.pop(path, None)
                else:
                    st[path] = newsha
    return st


for g in grid:
    state = state_at(g.timestamp())
    agg = aggregate(state.items())
    series.append(dict(t=g.isoformat(), **agg))
    if os.environ.get("KG_VERBOSE"):
        print(g.isoformat(), sum(agg["loc"].values()), len(agg["nfiles"]), len(state), file=sys.stderr)
state = state_at(float("inf"))

# Final point: the actual snapshot tree (includes merge resolutions).
final_agg = aggregate(entries)
series.append(dict(t=dt.datetime.fromtimestamp(snap_ct, TZ).isoformat(), actual_snapshot=True, **final_agg))
recon = dict(state)
actual = dict(entries)
same = sum(1 for p, s in actual.items() if recon.get(p) == s)
print(f"reconstruction check: {same}/{len(actual)} snapshot text files identical; {len(set(recon) - set(actual))} extra paths",
      file=sys.stderr)
recon_check = dict(identical=same, total=len(actual), extra=len(set(recon) - set(actual)),
                   recon_loc=sum(aggregate(recon.items())["loc"].values()), actual_loc=sum(final_agg["loc"].values()))

first_seen = {}
for s in series:
    for wid in s["nfiles"]:
        first_seen.setdefault(wid, s["t"])

# ---------------------------------------------------------------- commits & components
COMPONENTS = [
    ("M0", "Paper-to-code specification", r"^docs/(PAPER_IMPLEMENTATION_SPEC|M0_|NUMERICS)|^benchmarks/m0/|^scripts/check_m0", "accepted", "M0"),
    ("M1", "Periodic 2D Voronoi mesh & LS gradients", r"^crates/moving-mesh/(src/(lib|quadratic|rank|cache)\.rs|tests/geometry\.rs)|^docs/MESH_(VALIDATION|AI_REVIEW)", "accepted", "M1"),
    ("M1", "Finite volumes, HLLD/HLL Riemann solvers", r"^crates/mhd-core/|^docs/(CORE_FLUX|COUPLED_2D\.md)", "accepted", "M1"),
    ("M1", "Planar coupled MHD pilot", r"^crates/mhd-planar/|^docs/(KINEMATIC_2D|COUPLED_2D_RESULTS)", "implemented", None),
    ("M1", "Vector potential, gauge, cleaning, mean field", r"^crates/mhd-vector-pot/src/(lib|general|gauge|auxiliary|operators|transport|passive|diagnostics)\.rs|^docs/VECTOR_POTENTIAL", "accepted", "M1"),
    ("M1", "Heun stages & quadratic jet fit", r"quadratic_jet|tests/heun\.rs|^docs/M1_HEUN", "accepted", "M1"),
    ("M1", "Smooth-extrema potential limiter", r"potential_limiter|^docs/M1_STANDING_WAVE|m1_standing_limiter", "accepted", "M1"),
    ("M1", "Pressure blend & shock sensor", r"(^|/)shock(_sensor)?\.rs|pressure_blend|^docs/M1_(SHOCK|PRESSURE_BLEND)|m1_column_boost", "accepted", "M1"),
    ("M1", "Projection solve & positive Laplacian", r"positive_laplacian|moving-mesh/src/projection\.rs|projected_rate|^docs/M1_PROJECTED", "accepted", "M1"),
    ("M1", "Constrained-transport comparator", r"src/ct\.rs|tests/ct\.rs|ct-comparator|^docs/M1_CT_", "implemented", None),
    ("M1", "Checkpoint & restart", r"(?<!moving3/)checkpoint\.rs|restart|^docs/CHECKPOINT", "implemented", None),
    ("M1", "M1 validation campaigns", r"^tests/reference/m1_|^docs/M1_(FULL|FINAL|COMPLETION|WAVE|PHYSICS|FRESH)", "accepted", "M1"),
    ("Infra", "REANA workflows & provenance", r"^reana/|^reana\.yaml|^docs/REANA|^scripts/reana|^tools/", "implemented", None),
    ("Infra", "M5 scientific release & table replays", r"^benchmarks/(m5/|replay_)|^docs/M5_|^THIRD_PARTY", "implemented", None),
    ("M2", "Static 3D Voronoi geometry", r"three_d/(clip|exact|oracle|moments|types|oriented|mod)|geometry3|^docs/galaxy/(M2A_|MESH_3D|STATIC_GEOMETRY)|^tests/reference/m2a", "accepted", "M2a"),
    ("M2", "3D least-squares fits & curl", r"three_d/fit/|operator_mesh|operators3|auxiliary3|m2b|^docs/galaxy/M2B_", "accepted", "M2b"),
    ("M2", "Prescribed 3D motion & re-tessellation", r"three_d/(motion|advance|sweeps|polygon_motion|persistent_vertex)|dynamic_tessellation3|moving-voronoi3|DYNAMIC_TESSELLATION|MESH_MOTION_3D|centroid_rates3|M2C_CENTROID", "implemented", None),
    ("M2", "Certified kinetic face events", r"three_d/kinetic|kinetic-|CERTIFIED_LINEAR|^benchmarks/m2/events", "in progress", None),
    ("M2", "Lloyd mesh regularisation", r"(?i)lloyd", "implemented", None),
    ("M2", "Moving 3D MHD", r"moving3|m2c|M2C_(?!CENTROID)|oblique3|^benchmarks/m2/(alfven|deforming-ladder|flow-mesh|shared-solve|gauge-moving)", "implemented", None),
    ("M2", "Periodic Drift blast, sphere & vortex", r"cartesian|^benchmarks/m2/c03|^tests/reference/m2_c03|C03_", "implemented", None),
    ("M2", "Bounded-domain MHD", r"BOUNDARY_MHD|WALL_RIEMANN|boundary_mhd|wall_riemann", "specification", None),
    ("M3", "MPI reference on 1, 2 and 4 ranks", r"^tests/reference/m3_parallel|^docs/M3_PARALLEL|^reana/m3/", "implemented", None),
    ("M3", "Weighted Peano–Hilbert ownership", r"mhd-parallel/src/(partition|layout|time_bins)|m3_peano_hilbert|M3_CURVE|mpi_matrix", "implemented", None),
    ("M3", "Halo exchange & rank migration", r"mhd-parallel/src/(halo|peers)|^benchmarks/m3/(own-fits|node-scaling)|halo_contract|m3_sparse_halo|M3_SPARSE|openmhd-mpi/src/transport|owners/halo/", "implemented", None),
    ("M3", "MPI 3D face sweeps & restart", r"drift-mpi|^benchmarks/m4/drift-steps/slurm|^tests/reference/m4_drift/.*/face-", "implemented", None),
    ("M3", "Distributed moving geometry", r"three_d/oracle/certified|moving3/local_steps/metric|moving-bins/owners/geometry|^tests/reference/m3_(incident|paired|drift|site|clip|plane|flux_moments)", "in progress", None),
    ("M3", "Owner-local fields and restart", r"moving3/local_steps/moving/(owned|opening)|moving-owners-mpi|moving-face-faults|^tests/reference/m3_(owner_|flux_delivery|stencil_open)", "implemented", None),
    ("M4", "Dyadic MHD clocks & flux registers", r"moving3/local_steps|^benchmarks/m4/(drift-steps|moving-bins|mhd_local_steps)/|mhd-parallel/src/time_bins|^tests/reference/m4_drift", "implemented", None),
    ("M4", "3D splitting and merging", r"moving3/.+adapt|three_d/.+refin|^benchmarks/m4/adaptation/|^tests/reference/m4_adapt", "implemented", None),
    ("M4", "Local clocks across face events", r"topology[_-]clocks|moving3/local_steps/.+topology|m4_topology", "implemented", None),
    ("M4", "Self-gravity on a refining mesh", r"jeans[-_](wave|refinement)|^benchmarks/m4/(wave-clocks|magnetic-collapse)/", "implemented", None),
    ("M4", "Magnetic waves in orbital shear", r"orbital[-_]wave", "implemented", None),
    ("M4", "Moving gas and particle gravity", r"^benchmarks/m4/adaptation/volume/work/|moving3/.*gravity|^benchmarks/gravity/gas-blob", "implemented", None),
    ("G", "Direct gravity & KDK integration", r"^crates/gravity/|^docs/galaxy/(G1_|GRAVITY_|STATIC_GRAVITY)", "implemented", None),
    ("G", "Persistent particle identities", r"^crates/galaxy-types/", "implemented", None),
    ("G", "Equilibrium galaxy models", r"^docs/galaxy/(SPHERICAL|EQUILIBRIUM|COMPOUND|AXISYMMETRIC|RANDOM_SAMPLING)|spherical_equilibrium|equilibrium_sampling|compound_disk|axisymmetric_jeans|random_sampling|^crates/galaxy-sim/(src|tests)/models", "implemented", None),
    ("G", "Collisionless 100 + 100 merger", r"(?i)nbody", "implemented", None),
    ("G", "Isolated disk pair with live halos", r"isolated-merger|examples/merger/|tree/isolated", "in progress", None),
    ("G", "ISM cooling & star formation", r"^docs/galaxy/(COOLING|ISM_)|cooling_rates|/ism_|^crates/galaxy-ism/|^benchmarks/g3/", "implemented", None),
    ("G", "3D galaxies with gas, stars & feedback", r"^crates/galaxy-sim/(?!.*(?:cosmic|disc|dust|layer|holes))|^benchmarks/galaxy/merger-3d/", "implemented", None),
    ("G", "Black hole accretion & feedback", r"^docs/galaxy/BLACK_HOLES|^crates/galaxy-sim/.*/holes|^benchmarks/galaxy/black-holes/", "implemented", None),
    ("G", "Stellar bars & orbit families", r"^benchmarks/galaxy/bar/|^crates/galaxy-sim/.*/models\.rs", "implemented", None),
    ("C", "Periodic expansion & particle mesh", r"cosmology/src/(background|mesh)|cosmology-box|C1_PERIODIC|matched_box", "implemented", None),
    ("C", "Mutual TreePM & particle time bins", r"cosmology/src/(block|split)|treepm|C1_TREEPM", "implemented", None),
    ("C", "Rank-owned TreePM & 128³ dark matter box", r"^benchmarks/cosmology/treepm/(distributed|owner-map|box128)/|treepm-box-mpi", "implemented", None),
    ("C", "Planar gas, dark matter & refinement", r"planar[-_]gas|cosmology/planar/", "implemented", None),
    ("C", "Gas & dark matter on a moving 3D mesh", r"^crates/galaxy-sim/.*cosmic|^benchmarks/cosmology/gas-box/", "implemented", None),
    ("C", "3D expanding gas and dark matter", r"coupled[-_]box|cosmological-galaxy-formation|^tests/reference/c2_coupled_box|cosmology/src/coupled", "in progress", None),
    ("M6", "Cooling, sheared gas & self-gravity", r"^docs/.*(SHEARING|M6_DISC_METHODS)|^benchmarks/(m6/|discs/(shearing-box|gravitoturbulence|node-scaling)/)|^crates/galaxy-sim/.*/(disc|layer)\.rs", "implemented", None),
    ("M6", "Dust drag, settling & layer thickness", r"^benchmarks/discs/dust|^crates/galaxy-sim/.*/dust\.rs", "implemented", None),
    ("M6", "Gas and dust vertical equilibrium", r"^benchmarks/discs/vertical-equilibrium/", "in progress", None),
    ("M6", "Magnetic shear & radial boundaries", r"^benchmarks/discs/magnetic-shear/|^crates/mhd-vector-pot/src/shearing", "implemented", None),
    ("M6", "Coupled magnetic disc & 3D MRI", r"^benchmarks/discs/magnetic-disc/|/examples/magnetic-disc|/src/shearing/(gravity|disc)", "in progress", None),
]
comp_rx = [re.compile(c[2]) for c in COMPONENTS]

log = git("log", SNAP, "--no-merges", "--format=@@%H%x09%at%x09%ct%x09%s", "--name-only").decode("utf-8", "replace")
commits = []
cur = None
for line in log.split("\n"):
    if line.startswith("@@"):
        h, at, ct, subj = line[2:].split("\t", 3)
        cur = dict(h=h, at=int(at), ct=int(ct), s=subj, files=[])
        commits.append(cur)
    elif line.strip() and cur is not None:
        cur["files"].append(line.strip())
merges = []
for line in git("log", SNAP, "--merges", "--format=%at%x09%s").decode("utf-8", "replace").split("\n"):
    if line.strip():
        at, s = line.split("\t", 1)
        merges.append(dict(at=int(at), s=s))

comp_activity = []
for (grp, name, rx, status, milestone), crx in zip(COMPONENTS, comp_rx):
    times = sorted(c["at"] for c in commits if any(crx.search(f) for f in c["files"]))
    cited = collections.Counter()
    for path, sha in entries:
        if crx.search(path):
            _, found = reader.info(sha)
            for wid, n in found.items():
                cited[wid] += 1
    comp_activity.append(dict(group=grp, name=name, status=status, milestone=milestone, regex=rx, n_commits=len(times),
                              first=times[0] if times else None, last=times[-1] if times else None, times=times,
                              cited=cited.most_common(12)))

# ---------------------------------------------------------------- identifiers not in the catalogue
# arXiv ids, DOIs and ADS bibcodes with no catalogue pattern within 240 characters
# are reported so a refresh can extend catalog.py.
ID_RE = re.compile(r"(?:arXiv[: ]?|arxiv\.org/(?:abs|pdf|html)/)(\d{4}\.\d{4,5}|[a-z-]+/\d{7})|"
                   r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+[A-Za-z0-9])|"
                   r"\b((?:18|19|20)\d\d[A-Za-z&]{2,6}\.{0,4}\d{0,4}\.{0,4}[A-Z.]?\d{1,4}[A-Z])\b")
all_pats = [p for _, pats in PATS for p in pats]
uncatalogued = collections.defaultdict(set)
for path, sha in entries:
    text_ = reader.text(sha)
    for m in ID_RE.finditer(text_):
        ident = next(g for g in m.groups() if g)
        window = text_[max(0, m.start() - 240): m.end() + 240]
        if not any(p.search(window) for p in all_pats):
            uncatalogued[ident].add(path)
for ident, paths in sorted(uncatalogued.items()):
    print(f"uncatalogued identifier {ident}: {', '.join(sorted(paths)[:3])}", file=sys.stderr)

# Only link files that are byte-identical on the specified public revision.
# The list of citations and the science counts always use the requested snapshot.
public = git("rev-parse", "--verify", os.environ.get("KG_PUBLIC_REF", SNAP) + "^{commit}").decode().strip()
public_blobs = dict(tree_entries(public))
unlinked = sorted({path for f in final.values() for path, _ in f["files"] if public_blobs.get(path) != actual[path]})
# Count only checklist entries from the same commit as the code and citations.
roadmap = {}
stage = None
for line in git("show", SNAP + ":docs/ROADMAP.md").decode().splitlines():
    heading = re.match(r"^#{2,3} (M[0-5]|M6[ab]|C[1-3]) — ", line)
    if heading:
        stage = heading[1]
        roadmap[stage] = dict(done=0, total=0)
    entry = re.match(r"^- \[([ xX])\] ", line)
    if entry and stage:
        roadmap[stage]["total"] += 1
        roadmap[stage]["done"] += int(entry[1].lower() == "x")

data = dict(
    roadmap=roadmap,
    public=public, unlinked=unlinked,
    snapshot=SNAP, snapshot_time=dt.datetime.fromtimestamp(snap_ct, TZ).isoformat(), recon_check=recon_check,
    n_commits_main=len(git("rev-list", SNAP).split()), n_nonmerge=len(commits), n_merges=len(merges),
    areas=catalog.AREAS, works=WORKS, final=final, final_loc=dict(final_loc), first_seen=first_seen,
    series=series, components=comp_activity,
    commits=[dict(at=c["at"], s=c["s"][:140], n=len(c["files"]),
                  cats=sorted({code_cat(f) for f in c["files"] if f.endswith(".rs") and code_cat(f)})) for c in commits],
    merges=merges, weights=WEIGHT,
    uncatalogued={k: sorted(v) for k, v in sorted(uncatalogued.items())},
)
with open(OUT, "w") as fh:
    json.dump(data, fh, ensure_ascii=False)
print("wrote", OUT, len(reader.cache), "unique blobs", file=sys.stderr)
