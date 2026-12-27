"""Repository-specific architecture and execution paths. Edges are checked against Cargo."""
from collections import Counter

from drawing import BLUE, DARK, INK, LINE, ORANGE, PURPLE, SLATE, SOFT, TEAL, TEXT, TINT, WHITE, Plate


# The order also sets the row and column keys of the dependency matrix.
BLOCKS = {
    "field-loop": (BLUE, "Kinematic pilot", "Prescribed advection"),
    "openmhd": (BLUE, "Six command-line programs", "Planar, 2.5D and controls"),
    "openmhd-mpi": (BLUE, "MPI drivers and transport", "Separate Cargo workspace"),
    "mhd-vector-pot": (TEAL, "Vector potential", "2.5D, 3D and shear"),
    "mhd-planar": (TEAL, "Coupled planar MHD", "Heun and face fluxes"),
    "gravity": (PURPLE, "Isolated reference", "Plummer forces"),
    "cosmology": (PURPLE, "Comoving matter", "PM, TreePM and clocks"),
    "galaxy-sim": (PURPLE, "Galaxies and discs", "Own gas and mesh"),
    "mhd-core": (TEAL, "States and EOS", "Riemann fluxes"),
    "moving-mesh": (TEAL, "Voronoi geometry", "2D and 3D operators"),
    "mhd-io": (SLATE, "Checked bytes", "Atomic writes"),
    "mhd-parallel": (SLATE, "Rayon teams", "Halos and time bins"),
    "galaxy-types": (SLATE, "Persistent IDs", "Cells and particles"),
    "galaxy-ism": (PURPLE, "Cooling and stars", "Feedback and winds"),
}


def overview(pdf, repo, version):
    assert set(BLOCKS) == set(repo)
    examples = sum(t[0] == "example" for v in repo.values() for t in v["targets"])
    p = Plate(pdf, 1, "How OpenMHD-RS fits together",
              "Three application packages and eleven libraries. Blue-gray arrows trace selected imports from caller to provider.", version)
    p.section(54, 185, "01   Entry points")
    p.section(54, 374, "02   Physics")
    p.section(54, 573, "03   Foundations")
    p.section(54, 771, "04   Research workflow", ORANGE)
    nodes = {
        "field-loop": (54, 201, 328), "openmhd": (418, 201, 311),
        "openmhd-mpi": (765, 201, 360), "examples": (1161, 201, 385),
        "mhd-vector-pot": (54, 391, 318), "mhd-planar": (409, 391, 239),
        "gravity": (680, 391, 222), "cosmology": (934, 391, 270), "galaxy-sim": (1247, 391, 299),
        "mhd-core": (54, 590, 191), "moving-mesh": (272, 590, 257),
        "mhd-io": (556, 590, 184), "mhd-parallel": (767, 590, 241),
        "galaxy-types": (1035, 590, 238), "galaxy-ism": (1300, 590, 246)
    }
    # Port positions preserve non-overlapping labels and avoid crossed arrows.
    edges = [
        ("field-loop", "mhd-vector-pot", [(215, 312), (215, 388)]),
        ("openmhd", "mhd-vector-pot", [(481, 312), (481, 338), (321, 338), (321, 388)]),
        ("openmhd", "mhd-planar", [(561, 312), (561, 388)]),
        ("openmhd-mpi", "gravity", [(795, 312), (795, 388)]),
        ("galaxy-sim", "cosmology", [(1247, 447), (1208, 447)]),
        ("mhd-vector-pot", "mhd-core", [(229, 502), (229, 587)]),
        ("mhd-vector-pot", "moving-mesh", [(321, 502), (321, 587)]),
        ("mhd-planar", "moving-mesh", [(471, 502), (471, 587)]),
        ("gravity", "mhd-io", [(723, 502), (723, 537), (649, 537), (649, 587)]),
        ("gravity", "mhd-parallel", [(851, 502), (851, 587)]),
        ("cosmology", "galaxy-types", [(1122, 502), (1122, 587)]),
        ("galaxy-sim", "galaxy-ism", [(1421, 502), (1421, 587)]),
    ]
    for caller, provider, pts in edges:
        assert provider in repo[caller]["deps"], (caller, provider)
        p.line(pts, SLATE, 2.8, True)
    p.line([(1340, 312), (1340, 337), (1098, 337), (1098, 388)], ORANGE, 2.8, True)
    p.line([(1421, 312), (1421, 388)], ORANGE, 2.8, True)
    p.text(1134, 374, "examples live in packages", 16, ORANGE, "b", 252)
    for name, (x, y, w) in nodes.items():
        color, role, detail = BLOCKS.get(name, (ORANGE, "Case-specific Rust programs",
                                              "Across both workspaces"))
        label = f"{examples} examples" if name == "examples" else name
        p.start(name, f"{label} / {role}")
        p.rect(x, y, w, 111, WHITE, 10, LINE)
        p.rect(x, y+10, 5, 91, color, 2)
        p.text(x+19, y+33, label, 25, color, "c", w-34)
        p.text(x+19, y+65, role, 20, INK, "b", w-30)
        p.text(x+19, y+91, detail, 18, SOFT, "r", w-33)
        p.end()
    stages = [
        ("Define cases", "benchmarks/", "Inputs and gates"),
        ("Schedule", "reana/ + scripts/", "One workflow per case"),
        ("Run solvers", "apps/ + examples", "Serial, Rayon or MPI"),
        ("Check outputs", "tests/reference/", "Readers and receipts"),
        ("Publish evidence", "docs/ + paper/", "Plots and tables"),
    ]
    for i, (name, code, detail) in enumerate(stages):
        x = 54 + 304*i
        p.rect(x, 790, 276, 111, TINT[ORANGE], 10)
        p.text(x+17, 823, name, 22, ORANGE, "b")
        p.text(x+17, 855, code, 19, TEXT, "m", 245)
        p.text(x+17, 882, detail, 18, INK)
        if i < 4:
            p.line([(x+280, 844), (x+298, 844)], ORANGE, 2.6, True)
    p.rect(54, 934, 1492, 87, DARK, 10)
    p.text(75, 970, "Where the physics branches", 21, WHITE, "b")
    p.text(75, 1000, "The galaxy solver uses its own nonmagnetic gas and Voronoi code. Its isolated tree comes from cosmology. Magnetic coupling lives in other drivers.", 20, "#dceaf2", "r", 1443)
    return p.finish("Blue identifies applications, green MHD, violet gravity and galaxies. Orange shows example ownership and the research workflow.",
                    "ALL DIRECT LINKS ON PLATE 02")


def matrix(pdf, repo, version):
    keys = list(BLOCKS)
    index = {k: i+1 for i, k in enumerate(keys)}
    normal = sum(len(v["deps"]) for v in repo.values())
    dev = sum(len(v["dev"]) for v in repo.values())
    p = Plate(pdf, 2, "Direct dependencies",
              f"Read across a row to find the packages it imports. The numbered columns use the same order as the rows.", version)
    p.section(54, 190, "Package")
    p.section(365, 190, "Provider number")
    p.section(1113, 190, "Direct external crates")
    p.text(1113, 229, "? optional    [dev] development only", 17, SOFT)
    for i, name in enumerate(keys):
        color = BLOCKS[name][0]
        p.text(387+51*i, 231, f"{i+1:02d}", 18, color, "c", align="middle")
    for i, name in enumerate(keys):
        pack, y = repo[name], 248+49*i
        color = BLOCKS[name][0]
        p.start(name)
        p.rect(54, y, 1492, 47, WHITE if i % 2 == 0 else "#eaf0f3", 5)
        p.text(67, y+31, f"{i+1:02d}", 18, color, "c")
        p.text(111, y+31, name, 21, color, "c")
        for j, dep in enumerate(keys):
            x = 387+51*j
            if dep in pack["deps"] or dep in pack["dev"]:
                is_dev = dep in pack["dev"]
                p.rect(x-17, y+7, 34, 33, ORANGE if is_dev else TEAL, 6)
                p.text(x, y+30, "D" if is_dev else f"{index[dep]:02d}", 17, WHITE, "c", align="middle")
            else:
                p.text(x, y+30, "/" if i == j else "·", 21, "#9aabb7", "r", align="middle")
        p.text(1113, y+30, "   ".join(pack["external"]) or "None", 17, TEXT, "r", 423)
        p.end()
    for y in (394, 639):
        p.line([(54, y), (1546, y)], "#9bafbf", 2)
    p.rect(54, 961, 30, 30, TEAL, 5)
    p.text(97, 983, f"{normal} normal internal links", 20, INK, "b")
    p.rect(417, 961, 30, 30, ORANGE, 5)
    p.text(432, 982, "D", 17, WHITE, "c", align="middle")
    p.text(460, 983, f"{dev} development links for tests and examples", 20, INK, "b")
    p.text(1081, 983, "·   absent          /   same package", 20, SOFT)
    p.text(54, 1024, "The galaxy-sim row shows imports from cosmology, galaxy-types, mhd-parallel and galaxy-ism. The gravity package is separate.", 19, TEXT)
    return p.finish("The matrix uses both Cargo workspaces and omits transitive and standard-library imports.",
                    "CARGO METADATA   /   DIRECT LINKS")


# The lanes are conceptual execution paths, not a second dependency graph.
def flows(pdf, repo, version):
    has_guide = any(t[1] == "expanding-guide" for t in repo["cosmology"]["targets"])
    guide = ("expanding-guide", "Expansion and kicks", "PeriodicMhd3 + DM drift") if has_guide else (
        "coupled-box", "Gas and dark matter", "Zero-field MHD driver")
    yield lanes(pdf, 3, version, "Magnetic solver paths",
        "Choose the driver by dimensionality and by how the magnetic field enters the update. Each row is an independent path.", [
        (BLUE, "Kinematic experiment", "field-loop   /   mhd-vector-pot",
         [("field-loop", "Cartesian initial field", "Prescribed velocity", "Loop or smooth profile"),
          ("mhd-vector-pot", "Grid and Simulation", "Store scalar potential", "Sample periodic cells"),
          ("mhd-vector-pot", "Transport", "Advect the potential", "No fluid back reaction"),
          ("mhd-vector-pot", "Diagnostics", "Recover the field", "Compare with transport")]),
        (TEAL, "Planar reference", "openmhd   /   mhd-planar",
         [("openmhd", "openmhd", "Select a planar case", "Build Simulation"),
          ("moving-mesh", "Voronoi cells", "Fixed or rigid motion", "Reconstruct face states"),
          ("mhd-core", "Flux and potential", "Shared Riemann flux", "Upwind scalar potential"),
          ("mhd-planar", "Heun update", "Enforce a CFL step", "Write diagnostics and CSV")]),
        (TEAL, "2.5D endpoint reference", "openmhd / vector-potential   /   mhd-vector-pot::general",
         [("openmhd", "vector-potential", "Separate binary", "Select gauge and solver"),
          ("mhd-vector-pot", "general::Simulation", "Cell integrals, reduced A", "Gauge and auxiliary origin"),
          ("mhd-vector-pot", "Endpoint stages", "Projection and cleaning", "Moving-face gas fluxes"),
          ("mhd-vector-pot", "Accepted step", "Diagnostics and restart", "Profile-specific checks")]),
        (TEAL, "Three-dimensional evolution", "mhd-vector-pot::moving3   /   PeriodicMhd3",
         [("moving-mesh", "Geometry", "Validate shared sweeps", "Generators and volumes"),
          ("mhd-vector-pot", "Predict and correct", "Paired face fluxes", "Evolve gas and potential"),
          ("mhd-vector-pot", "Recover B", "Mean plus discrete curl", "Screened rate correction"),
          ("mhd-vector-pot", "Close the step", "EOS and timestep checks", "Measure divergence")]),
    ], "The shearing solver carries residual A and a winding mean field. Local clocks and remaps are optional mechanisms.",
       "DISCRETE CURL   /   THREE DIVERGENCE CHECKS")
    yield lanes(pdf, 4, version, "Gravity, galaxies and discs",
        "The isolated galaxy, periodic box and shearing disc have different integrators. The gravity package provides a separate Plummer reference.", [
        (PURPLE, "Isolated galaxy", "galaxy-sim/examples/galaxy.rs   /   system::System",
         [("galaxy-sim", "Models or restart", "Gas, dark matter, stars", "Optional black holes"),
          ("galaxy-sim", "Kick and drift", "Subcycle moving gas", "Drift collisionless bodies"),
          ("galaxy-ism", "Optional sources", "Cooling, stars and winds", "Black hole accretion"),
          ("cosmology", "Recompute gravity", "Isolated tree pull", "Apply closing half-kick")]),
        (PURPLE, "Periodic collisionless matter", "cosmology   /   ComovingSystem",
         [("cosmology", "Background", "Flat Lambda-CDM", "Select scale-factor interval"),
          ("cosmology", "Comoving drift", "Time factors and clocks", "Advance particles"),
          ("cosmology", "Mesh force", "Deposit mass and FFT", "Optional short-range tree"),
          ("cosmology", "Second kick", "Update momenta", "Record snapshots")]),
        (PURPLE, "Nonmagnetic cosmic gas", "galaxy-sim/examples/cosmic-box.rs   /   cosmic::Universe",
         [("galaxy-sim", "Cosmic initial state", "Gas and particles", "Comoving momentum"),
          ("cosmology", "DistributedTreePm", "Assign mass to the grid", "Long and short forces"),
          ("galaxy-sim", "Moving gas cells", "Own hydro and Voronoi", "Expansion and sources"),
          ("galaxy-sim", "Synchronize", "Advance the universe", "Save diagnostics")]),
        (ORANGE, "Other independent paths", "Disc, magnetic shear, coupled gas and isolated gravity",
         [("galaxy-sim", "disc::DiscBox", "Gas and dust drag", "Layer self-gravity"),
          ("mhd-vector-pot", "shearing::ShearingBox", "Residual potential", "Magnetic shear and FFT"),
          ("cosmology", *guide),
          ("gravity", "gravity", "Common softening", "Isolated force comparison")], False),
    ], "The cosmology package links mhd-vector-pot only for development targets. Coupled experiments use that link.",
       "PM = PARTICLE MESH    /    DM = DARK MATTER")
    yield lanes(pdf, 5, version, "Execution and evidence",
        "REANA schedules independent cases. MPI ranks divide one calculation. Rayon workers share memory within a process.", [
        (BLUE, "Case orchestration", "benchmarks/   /   scripts/   /   reana/",
         [(None, "Freeze the case", "Methods and limits", "Source and inputs"),
          (None, "Prepare", "prepare_reana.py", "Build and preflight"),
          (None, "Fan out", "reana_cases.py", "One workflow per case"),
          (None, "Collect", "Logs and checkpoints", "Hashes and receipts")]),
        (BLUE, "Hybrid execution", "examples/slurm/hybrid.sbatch   /   apps/openmhd-mpi",
         [(None, "Slurm and srun", "Assign cores and ranks", "Bind worker threads"),
          ("openmhd-mpi", "MPI transport", "Funneled MPI calls", "Layout and packets"),
          ("mhd-parallel", "Rank team", "Explicit Rayon pool", "Ordered exchanges"),
          ("openmhd-mpi", "Numerical driver", "Mesh, field or gravity", "Compare rank layouts")]),
        (TEAL, "Verification", "benchmarks/   /   tests/reference/   /   tools/",
         [(None, "Reference data", "Athena++ tables", "GADGET-4 snapshots"),
          (None, "Independent readers", "Convert HDF5 as needed", "Recover common samples"),
          (None, "Check results", "Conservation and norms", "Compare scoped gates"),
          (None, "Archive evidence", "Selected rows and hashes", "Plots, docs and paper")]),
        (SLATE, "Supporting components", "Separate tools and build targets",
         [("mhd-io", "mhd-io", "Exact-bit encoding", "SHA-256 and atomic writes"),
          ("galaxy-sim", "galaxy-sim::restart", "Own serialization", "Driver-specific format"),
          (None, "Auxiliary Cargo roots", "M2 backend and M3 bench", "Geometry metadata audit"),
          (None, "Continuous integration", "ci.yml and mpi.yml", "Replay, lint and builds")], False),
    ], "Some magnetic paths replicate state and use global solves. The nonmagnetic drivers have different ownership models.",
       "ARCHITECTURE   /   SCOPE VARIES BY DRIVER")


def lanes(pdf, number, version, title, caption, rows, note, legend):
    p = Plate(pdf, number, title, caption, version)
    for i, (color, heading, path, steps, *mode) in enumerate(rows):
        y = 172+216*i
        p.text(54, y+20, heading, 25, color, "b", 540)
        p.text(1544, y+19, path, 18, SOFT, "m", 923, "end")
        for j, (key, name, first, second) in enumerate(steps):
            x = 54+382*j
            if key:
                p.start(key)
            p.rect(x, y+41, 346, 138, WHITE, 10, LINE)
            p.rect(x+16, y+57, 28, 27, TINT[color], 5)
            p.text(x+30, y+77, str(j+1) if not mode else chr(65+j), 17, color, "c", align="middle")
            p.text(x+55, y+78, name, 23, INK, "b", 273)
            p.text(x+19, y+119, first, 21, TEXT, "r", 308)
            p.text(x+19, y+150, second, 21, TEXT, "r", 308)
            if key:
                p.end()
            if j < 3 and not mode:
                p.line([(x+351, y+109), (x+376, y+109)], color, 3, True)
        if i < 3:
            p.line([(54, y+198), (1546, y+198)], LINE, 1)
    return p.finish(note, legend)


def _entries(repo, packages, kind):
    for name in packages:
        if kind == "src":
            items = [logical for logical, _, _, test in repo[name]["modules"] if not test]
        else:
            items = [target for k, target, _ in repo[name]["targets"] if k == kind]
        if items:
            yield name, items


def _columns(records, height):
    cols = [[]]
    for name, items in records:
        offset = 0
        while items:
            room = height-len(cols[-1])
            if room < 4 or (len(items)+1 > room and len(items)+1 <= height and room < 8):
                cols.append([])
                continue
            take = min(len(items), room-1)
            cols[-1].append((name, None, offset))
            cols[-1].extend((name, x, 0) for x in items[:take])
            items = items[take:]
            offset += take
    return cols


def trees(pdf, repo, version):
    groups = [
        ("Vector-potential modules", ["mhd-vector-pot"]),
        ("Mesh and geometry modules", ["moving-mesh"]),
        ("Gravity and galaxy modules", ["cosmology", "gravity", "galaxy-sim", "galaxy-ism"]),
        ("Applications and shared modules", ["field-loop", "openmhd", "openmhd-mpi",
           "mhd-planar", "mhd-core", "mhd-io", "mhd-parallel", "galaxy-types"]),
        ("Example programs", list(BLOCKS)),
        ("Integration test targets", list(BLOCKS)),
    ]
    assert Counter(n for _, keys in groups[:4] for n in keys) == Counter(list(repo))
    for page, (title, names) in enumerate(groups, 6):
        kind = "src" if page <= 9 else "example" if page == 10 else "test"
        records = list(_entries(repo, names, kind))
        count = sum(len(items) for _, items in records)
        caption = {
            "src": f"{count} roots and modules outside test-only code. Indentation follows Rust declarations. Follow each column down, then read the next.",
            "example": f"{count} Cargo example targets across the two product workspaces. Package labels identify the owning manifest.",
            "test": f"{count} Cargo test targets. Unit tests inside source modules are listed separately in the interactive explorer.",
        }
        p = Plate(pdf, page, title, caption[kind], version)
        # Use the narrowest balanced column length that retains the planned page count.
        ncols = min(4, len(_columns(records, 32)))
        cols = next(c for h in range(18, 40) if len(c := _columns(records, h)) <= ncols)
        width = 1512 / len(cols)
        rowh = min(32, 816 / max(map(len, cols)))
        for j, col in enumerate(cols):
            x = 54 + width*j
            if j:
                p.line([(x-11, 171), (x-11, 1026)], LINE, 1)
            first = col[1][1].split("::")
            carry = "::".join(first[:-1]) if col[0][2] and len(first) > 1 else ""
            for i, (package, name, offset) in enumerate(col):
                y = 193+i*rowh
                color = BLOCKS[package][0]
                if name is None:
                    p.rect(x, y-20, width-23, rowh-2, TINT[color], 4)
                    p.text(x+9, y-2, package + ("  /  cont." if offset else ""), 18, color, "c", width-36)
                    continue
                namesplit = name.split("::")
                depth = len(namesplit)-1
                dx = x+10+15*depth
                if depth:
                    p.line([(dx-11, y-17), (dx-11, y-6), (dx-3, y-6)], "#87a2b3", 1.5)
                face = "c" if depth == 0 and kind == "src" else "m"
                p.text(dx, y, namesplit[-1], 17.5, INK if face == "c" else TEXT,
                       face, width-29-(dx-x))
            if carry:
                p.text(x+5, 1025, "Starts in " + carry.replace("::", "/"), 14, SOFT, "r", width-32)
        note = ("Inline and file modules appear together. The HTML explorer includes every file path, inline declaration line and test-only module."
                if kind == "src" else "Cargo lists targets independently of whether a feature, a parallel runtime or an external data set is needed to run one.")
        p.finish(note, "SOURCE INDEX   /   " + kind.upper())


def connections(pdf, repo, version):
    """Use one end of each direct edge per side, with separately selectable fan-outs."""
    left = ["field-loop", "openmhd", "mhd-planar", "mhd-vector-pot", "openmhd-mpi",
            "cosmology", "moving-mesh", "gravity", "galaxy-sim", "mhd-parallel", "galaxy-ism"]
    right = ["mhd-planar", "mhd-vector-pot", "mhd-core", "moving-mesh", "mhd-io",
             "gravity", "cosmology", "mhd-parallel", "galaxy-types", "galaxy-sim", "galaxy-ism"]
    links = {(k, v): kind for k, pkg in repo.items() for kind in ("deps", "dev") for v in pkg[kind]}
    assert set(left) == {s for s, _ in links} and set(right) == {d for _, d in links}
    p = Plate(pdf, 12, "All internal package links",
              "Read left to right. Each package appears on the sides where it has a role. Numbers count direct links on that side.", version)
    p.section(54, 194, "Calling package")
    p.section(1172, 194, "Provider package")
    p.line([(509, 188), (561, 188)], TEAL, 3, True)
    p.text(576, 195, "Normal", 20, TEXT, "b")
    p.line([(761, 188), (813, 188)], ORANGE, 3, True)
    p.text(828, 195, "Development only", 20, TEXT, "b")
    ports = {}
    for side, keys in enumerate((left, right)):
        x = 1172 if side else 54
        other = left if side else right
        for i, key in enumerate(keys):
            y = 250+74*i
            color = BLOCKS[key][0]
            attached = sorted([pair for pair in links if pair[side] == key],
                              key=lambda pair: other.index(pair[1-side]))
            p.svg.append(f'<g data-side="{side}" data-pkg="{key}">')
            p.start(key)
            p.rect(x, y-30, 374, 60, WHITE, 9, LINE)
            p.rect(x+12, y-18, 45, 36, TINT[color], 5)
            p.text(x+34, y+7, len(attached), 20, color, "c", align="middle")
            p.text(x+75, y+8, key, 25, color, "c")
            p.end()
            p.svg.append("</g>")
            for j, pair in enumerate(attached):
                ports[side, pair] = y + (j-(len(attached)-1)/2)*min(15, 52/len(attached))
    from reportlab.lib.colors import HexColor
    for pair, kind in sorted(links.items()):
        y0, y1 = ports[0, pair], ports[1, pair]
        color = ORANGE if kind == "dev" else TEAL
        width = 3.8 if kind == "dev" else 2.2
        p.svg.append(f'<g data-source="{pair[0]}" data-dest="{pair[1]}">'
                     f'<title>{pair[0]} uses {pair[1]}</title>')
        for stroke, size in ((WHITE, width+3), (color, width)):
            p.svg.append(f'<path d="M429 {y0} C685 {y0} 915 {y1} 1158 {y1}" '
                         f'fill="none" stroke="{stroke}" stroke-width="{size}"/>')
            pdf.setStrokeColor(HexColor(stroke))
            pdf.setLineWidth(size)
            pdf.bezier(429, 1100-y0, 685, 1100-y0, 915, 1100-y1, 1158, 1100-y1)
        p.line([(1158, y1), (1168, y1)], color, 2.3, True)
        p.svg.append("</g>")
    return p.finish("The matrix on plate 02 identifies every pair. In the HTML view, point to a package or use keyboard focus to isolate its links.",
                    "CARGO METADATA   /   TWO WORKSPACES")
