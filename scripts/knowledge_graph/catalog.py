"""Curated catalogue of works used by OpenMHD-RS.

Every entry with kind != "named" is cited somewhere in the repository
(identifier, author-year citation or link).  "named" entries are eponymous
methods/benchmarks that the code and docs name without citing a reference;
their canonical origin is listed for context and drawn differently.

Patterns are Python regular expressions matched against repository text.
They use a work's identifiers, author-name citations, short source IDs used in
the specifications, and a method/code name that exists only because of that
work (HLLD -> Miyoshi & Kusano, Athena++ -> Stone et al., GalIC -> Yurin &
Springel).
"""

AREAS = [
    ("primary", "Primary method"),
    ("movmesh", "Moving-mesh methods"),
    ("fv", "Finite-volume numerics"),
    ("bench", "Benchmarks & reference codes"),
    ("geom", "3D geometry, kinetics & boundaries"),
    ("grav", "Gravity & galaxy models"),
    ("ism", "ISM cooling & star formation"),
    ("std", "Units, standards & reproducibility"),
]

W = []


def work(id, kind, area, label, authors, year, title, venue, url, patterns, role):
    W.append(dict(id=id, kind=kind, area=area, label=label, authors=authors, year=year,
                  title=title, venue=venue, url=url, patterns=patterns, role=role))


A = "https://arxiv.org/abs/"

# --- primary -----------------------------------------------------------------
work("P26", "paper", "primary", "Springel, Mayer & Pakmor 2026", "V. Springel, A. C. Mayer, R. Pakmor", 2026,
     "Divergence-free magnetohydrodynamics on a moving mesh", "arXiv:2609.35989", A + "2609.35989",
     [r"2609\.35989", r"Springel,? (?:A\. ?C\. )?(?:&|and )?Mayer", r"Springel[–\-]Mayer", r"Springel et al\.? \(?2026",
      r"Springel \(2026\)", r"\bP26\b",
      r"paper[-_](?:global|state|hessian|shock|source|dissipation|pattern|coupling|audit|geometry|algorithm|formalism|profile|to-code|equivalence|specific|level|based)"],
     "The method being implemented: cell-centred vector potential, gauge, cleaning, mean field and the two-stage update; every operator is traced to its equations in the M0 specification.")

# --- moving-mesh methods -------------------------------------------------------
work("S10", "paper", "movmesh", "Springel 2010", "V. Springel", 2010,
     "E pur si muove: Galilean-invariant cosmological hydrodynamical simulations on a moving mesh",
     "MNRAS 401, 791 (arXiv:0901.4107)", A + "0901.4107",
     [r"0901\.4107", r"E pur si muove", r"Springel \(?20(?:09|10)\b", r"\bP09\b", r"\bS09\b", r"2009\.15715"],
     "Moving Voronoi mesh hydrodynamics: face velocities and volume rates (Sec. 3.3, Eqs. 31–34) for 3D mesh motion, and the hydrodynamic/geometry reference for the galaxy plan.")
work("PBS11", "paper", "movmesh", "Pakmor, Bauer & Springel 2011", "R. Pakmor, A. Bauer, V. Springel", 2011,
     "Magnetohydrodynamics on an unstructured moving grid", "MNRAS 418, 1392 (arXiv:1108.1792)", A + "1108.1792",
     [r"1108\.1792", r"Pakmor,? Bauer"],
     "Earlier moving-mesh MHD literature listed in docs/REFERENCES.md.")
work("PS13", "paper", "movmesh", "Pakmor & Springel 2013", "R. Pakmor, V. Springel", 2013,
     "Simulations of magnetic fields in isolated disk galaxies", "MNRAS 432, 176 (arXiv:1212.1452)", A + "1212.1452",
     [r"1212\.1452", r"Pakmor (?:&|and) Springel"],
     "Read in the 9 November 2026 M1 literature review of AREPO's MHD treatment.")
work("MVH14", "paper", "movmesh", "Mocz, Vogelsberger & Hernquist 2014", "P. Mocz, M. Vogelsberger, L. Hernquist", 2014,
     "A constrained transport scheme for MHD on unstructured static and moving meshes", "MNRAS 442, 43 (arXiv:1402.5963)",
     A + "1402.5963",
     [r"1402\.5963", r"Mocz,? Vogelsberger (?:&|and) Hernquist", r"Mocz et al\.? \(?2014"],
     "Equations 25–32 underlie the separately named fixed/rigid Voronoi constrained-transport comparator (ct.rs).")
work("M15", "paper", "movmesh", "Mocz et al. 2015", "P. Mocz, M. Vogelsberger, R. Pakmor, S. Genel, V. Springel, L. Hernquist", 2015,
     "Reducing noise in moving-grid codes with strongly-centroidal Lloyd mesh regularization", "MNRAS 452, 3853 (arXiv:1503.07868)",
     A + "1503.07868",
     [r"1503\.07868", r"Mocz et al\.? \(?2015", r"strongly-centroidal"],
     "Predictive Lloyd mesh motion with prescribed cell fluid velocities (three_d/lloyd.rs).")
work("M16", "paper", "movmesh", "Mocz et al. 2016", "P. Mocz, R. Pakmor, V. Springel, M. Vogelsberger, F. Marinacci, L. Hernquist", 2016,
     "A moving mesh unstaggered constrained transport scheme for magnetohydrodynamics", "MNRAS 463, 477 (arXiv:1606.02310)",
     A + "1606.02310",
     [r"1606\.02310", r"Mocz,? P\. et al\.", r"Mocz et al\.? \(?2016", r"unstaggered constrained transport"],
     "Moving-mesh CT literature; the docs state it is not assumed equivalent to the 2026 gauge.")
work("VOR08", "named", "movmesh", "Voronoi 1908", "G. Voronoi", 1908,
     "Nouvelles applications des paramètres continus à la théorie des formes quadratiques (deuxième mémoire)",
     "J. reine angew. Math. 134, 198", "",
     [r"(?i)voronoi"],
     "The mesh itself: periodic 2D and 3D Voronoi tessellations (named, not cited).")

# --- finite-volume numerics -------------------------------------------------
work("MK05", "paper", "fv", "Miyoshi & Kusano 2005", "T. Miyoshi, K. Kusano", 2005,
     "A multi-state HLL approximate Riemann solver for ideal magnetohydrodynamics", "J. Comput. Phys. 208, 315",
     "https://doi.org/10.1016/j.jcp.2005.02.017",
     [r"Miyoshi (?:&|and) Kusano", r"Miyoshi[–\-]Kusano", r"j\.jcp\.2005\.02\.017", r"(?<![A-Za-z])(?:HLLD|hlld|Hlld)"],
     "The HLLD Riemann solver with moving faces: four intermediate states and jump-condition fluxes.")
work("CANS", "notes", "fv", "CANS+ documentation", "T. Miyoshi, T. Minoshima, Y. Matsumoto", None,
     "CANS+ numerical-method documentation: Riemann solvers", "online documentation",
     "https://www.astro.phys.s.chiba-u.ac.jp/cans/doc/riemann.html",
     [r"CANS\+?", r"chiba-u\.ac\.jp/cans"],
     "Primary equation reference for the HLLD implementation (Eqs. 18 and 45–74).")
work("MM21", "paper", "fv", "Minoshima & Miyoshi 2021", "T. Minoshima, T. Miyoshi", 2021,
     "A low-dissipation HLLD approximate Riemann solver for a very wide range of Mach numbers", "J. Comput. Phys. (arXiv:2108.04991)",
     A + "2108.04991",
     [r"2108\.04991", r"Minoshima"],
     "Shock-only HLLD contact-speed correction, Eqs. (9)–(13) (mhd-core shock.rs, shock sensor).")
work("SM18", "paper", "fv", "Simon & Mandal 2018", "S. Simon, J. C. Mandal", 2018,
     "A cure for numerical shock instability in HLLC Riemann solver using antidiffusion control", "arXiv:1803.04954",
     A + "1803.04954",
     [r"1803\.04954", r"Simon (?:&|and) Mandal", r"Simon[–\-]Mandal"],
     "Pressure-ratio sensor exponent behind the hlld-pressure flux blend (pressure_blend.rs); used as an MHD extension, not HLLC-ADC.")
work("SH97", "paper", "fv", "Suresh & Huynh 1997", "A. Suresh, H. T. Huynh", 1997,
     "Accurate monotonicity-preserving schemes with Runge–Kutta time stepping", "J. Comput. Phys. 136, 83", "",
     [r"Suresh (?:&|and) Huynh"],
     "Curvature measure of accuracy-preserving monotonicity constraints behind the smooth-extrema limiter (issue #26).")
work("CS08", "paper", "fv", "Colella & Sekora 2008", "P. Colella, M. D. Sekora", 2008,
     "A limiter for PPM that preserves accuracy at smooth extrema", "J. Comput. Phys. 227, 7069", "",
     [r"Colella (?:&|and) Sekora"],
     "Compared with the smooth-extrema limiter design in the standing-wave plan.")
work("WS19", "paper", "fv", "Wu & Shu 2019", "K. Wu, C.-W. Shu", 2019,
     "Provably positive high-order schemes for ideal magnetohydrodynamics: analysis on general meshes",
     "Numer. Math. 142, 995 (arXiv:1807.11467)", A + "1807.11467",
     [r"1807\.11467", r"Wu (?:&|and) Shu", r"Wu[–\-]Shu"],
     "Why positivity needs the coupled magnetic/fluid update (CT positivity and shock investigations).")
work("PW24", "paper", "fv", "Pang & Wu 2024", "D. Pang, K. Wu", 2024,
     "Provably positivity-preserving constrained transport (PPCT) second-order scheme for ideal magnetohydrodynamics",
     "arXiv:2410.05173", A + "2410.05173",
     [r"2410\.05173", r"Pang (?:&|and) Wu"],
     "Positivity-preserving CT reference; its theorem is explicitly not inherited by the comparator.")
work("SEI08", "paper", "fv", "Seibold 2008", "B. Seibold", 2008,
     "Minimal positive stencils in meshfree finite difference methods for the Poisson equation",
     "Comput. Methods Appl. Mech. Engrg. 198, 592 (arXiv:0802.2674)", A + "0802.2674",
     [r"0802\.2674", r"Seibold"],
     "Positive quadratic-consistent Laplace stencils on cell centroids (moving-mesh positive_laplacian.rs).")
work("HEUN", "named", "fv", "Heun 1900", "K. Heun", 1900,
     "Neue Methoden zur approximativen Integration der Differentialgleichungen einer unabhängigen Veränderlichen",
     "Z. Math. Phys. 45, 23", "",
     [r"(?i)heun"],
     "Two-stage Heun time integration of the accepted bulk-frame-heun-quadratic-v1 profile (named, not cited).")
work("HLL83", "named", "fv", "Harten, Lax & van Leer 1983", "A. Harten, P. D. Lax, B. van Leer", 1983,
     "On upstream differencing and Godunov-type schemes for hyperbolic conservation laws", "SIAM Rev. 25, 35", "",
     [r"(?<![A-Za-z])(?:HLL|hll|Hll)(?![A-Za-z])"],
     "HLL fallback for degenerate HLLD states and the bulk-frame-hll profiles (named, not cited).")
work("RUS61", "named", "fv", "Rusanov 1961", "V. V. Rusanov", 1961,
     "The calculation of the interaction of non-stationary shock waves with obstacles", "USSR Comput. Math. Math. Phys. 1, 267", "",
     [r"(?i)rusanov"],
     "Local Lax–Friedrichs (Rusanov) comparator flux used by the CT audit (named, not cited).")

# --- benchmarks & reference codes --------------------------------------------
work("ATH20", "paper", "bench", "Stone et al. 2020 (Athena++)", "J. M. Stone, K. Tomida, C. J. White, K. G. Felker", 2020,
     "The Athena++ adaptive mesh refinement framework: design and magnetohydrodynamic solvers", "ApJS 249, 4 (arXiv:2005.06651)",
     "https://doi.org/10.3847/1538-4365/ab929b",
     [r"Athena\+\+", r"\b[Aa]thena\b", r"\bATHENA\b", r"2005\.06651", r"ab929b", r"Stone et al\.? \(?2020"],
     "Pinned Athena++ runs provide the Brio–Wu and Orszag–Tang reference solutions; its source was read for comparison, not imported.")
work("AREPO", "software", "bench", "AREPO public code & user guide", "AREPO developers", None,
     "AREPO public source code and user guide", "software (read, not imported)", "https://arepo-code.org/",
     [r"arepo-code\.org", r"vrs/arepo", r"arepo_public"],
     "Public source and parameter documentation read to compare HLLD/Powell handling and ISM parameters; no code imported.")
work("BW88", "named", "bench", "Brio & Wu 1988", "M. Brio, C. C. Wu", 1988,
     "An upwind differencing scheme for the equations of ideal magnetohydrodynamics", "J. Comput. Phys. 75, 400", "",
     [r"Brio"],
     "Brio–Wu MHD shock tube, a registered M0/M1 benchmark (named, not cited).")
work("OT79", "named", "bench", "Orszag & Tang 1979", "S. A. Orszag, C.-M. Tang", 1979,
     "Small-scale structure of two-dimensional magnetohydrodynamic turbulence", "J. Fluid Mech. 90, 129", "",
     [r"Orszag"],
     "Orszag–Tang vortex, a registered 2D benchmark and the mesh-refinement movie (named, not cited).")

# --- 3D geometry, kinetics & boundaries --------------------------------------
work("KDS", "paper", "geom", "Basch, Guibas & Hershberger", "J. Basch, L. J. Guibas, J. Hershberger", None,
     "Kinetic data structures (author-hosted manuscript)", "author manuscript",
     "https://graphics.stanford.edu/courses/cs268-11-spring/notes/kinetic.pdf",
     [r"Basch", r"kinetic\.pdf", r"\bKDS\b"],
     "Kinetic-data-structure distinction between certificate failures and fixed-rate sampling, for moving face events.")
work("SMH16", "paper", "geom", "Sagraloff & Mehlhorn 2016", "M. Sagraloff, K. Mehlhorn", 2016,
     "Computing real roots of real polynomials", "J. Symbolic Comput. (arXiv:1308.4088)", A + "1308.4088",
     [r"1308\.4088", r"Sagraloff"],
     "Square-free real-root isolation for certified face birth/death times on linear generator paths.")
work("CGAL", "software", "geom", "CGAL algebraic kernel docs", "CGAL project", None,
     "CGAL 6.1.1 Algebraic_kernel_d documentation", "software documentation",
     "https://doc.cgal.org/6.1.1/Algebraic_kernel_d/index.html",
     [r"\bCGAL\b"],
     "Algebraic-kernel concepts consulted for certified root isolation; not adopted as a dependency.")
work("MLV", "software", "geom", "meshless_voronoi crate", "meshless_voronoi developers (algorithm: Ray, Sokolov, Lefebvre & Lévy 2018)", None,
     "meshless_voronoi 0.7.2 Rust crate (Meshless Voronoi on the GPU, ACM TOG 37(6), 2018)", "software",
     "https://crates.io/crates/meshless_voronoi",
     [r"meshless_voronoi", r"meshless_voro\b", r"meshless-voronoi"],
     "Benchmarked as a 3D geometry backend; the project kept its own builder after tolerance failures.")
work("ABDG98", "paper", "geom", "Amrouche et al. 1998", "C. Amrouche, C. Bernardi, M. Dauge, V. Girault", 1998,
     "Vector potentials in three-dimensional non-smooth domains", "Math. Methods Appl. Sci. 21, 823",
     "https://dauge.pages.math.cnrs.fr/publis/ABDG_VPot.pdf",
     [r"Amrouche", r"\bABDG\b", r"ABDG_VPot"],
     "Existence and gauge of vector potentials in bounded 3D domains (Theorem 3.17) for the conducting-box boundary specification.")
work("SEC24", "paper", "geom", "Secchi 2024", "P. Secchi", 2024,
     "A note on ideal magneto-hydrodynamics with perfectly conducting boundary conditions in the quarter space", "arXiv:2411.09352",
     A + "2411.09352",
     [r"2411\.09352", r"Secchi"],
     "Slip versus threaded perfectly conducting walls and their compatibility limits (boundary MHD specification).")
work("DC23", "notes", "geom", "Datta & Crews 2023", "I. Datta, D. Crews", 2023,
     "MHD BC (technical note)", "technical note", "https://faculty.washington.edu/shumlak/WARPX/html/mhd_bc.pdf",
     [r"Datta", r"mhd_bc\.pdf", r"\bDC23\b"],
     "Ideal-conductor MHD boundary conditions for the bounded-domain specification.")
work("TY13", "paper", "geom", "Takahashi & Yamada 2013", "K. Takahashi, S. Yamada", 2013,
     "Exact Riemann solver for ideal magnetohydrodynamics that can handle all types of intermediate shocks and switch-on/off waves",
     "J. Plasma Phys. 80, 255 (arXiv:1310.2330)", A + "1310.2330",
     [r"1310\.2330", r"Takahashi[–\-]Yamada", r"Takahashi (?:&|and) Yamada", r"\bTY13\b"],
     "Exact MHD Riemann relations for the reflecting-wall Riemann specification.")
work("LLOYD", "named", "geom", "Lloyd 1982", "S. P. Lloyd", 1982,
     "Least squares quantization in PCM", "IEEE Trans. Inf. Theory 28, 129", "",
     [r"(?i)lloyd"],
     "Centroidal (Lloyd) relaxation inside the predictive mesh motion (named, not cited).")

# --- gravity & galaxy models -------------------------------------------------
work("D00", "paper", "grav", "Dehnen 2000", "W. Dehnen", 2000,
     "A very fast and momentum-conserving tree code", "ApJ 536, L39 (astro-ph/0003209)", A + "astro-ph/0003209",
     [r"astro-ph/0003209", r"\bD00\b", r"(?i)very fast and momentum-conserving"],
     "Reciprocal tree interactions in the periodic and isolated gravity pilots.")
work("D01", "paper", "grav", "Dehnen 2001", "W. Dehnen", 2001,
     "Towards optimal softening in 3D N-body codes: I. Minimizing the force error", "MNRAS 324, 273 (astro-ph/0011568)",
     A + "astro-ph/0011568",
     [r"astro-ph/0011568", r"\bD01\b", r"2001\.04237", r"(?i)optimal softening"],
     "Force-error analysis for the fixed Plummer softening of the direct-gravity reference (G1).")
work("B12", "paper", "grav", "Barnes 2012", "J. E. Barnes", 2012,
     "Gravitational softening as a smoothing operation", "MNRAS 425, 1104 (arXiv:1205.2729)", A + "1205.2729",
     [r"1205\.2729", r"Barnes \(?2012", r'"B12"', r"barnes/research/smoothing"],
     "Softening as smoothing: isolated potential of softened equilibrium models.")
work("PM07", "paper", "grav", "Price & Monaghan 2007", "D. J. Price, J. J. Monaghan", 2007,
     "An energy-conserving formalism for adaptive gravitational force softening in SPH and N-body codes",
     "MNRAS 374, 1347 (astro-ph/0610872)", A + "astro-ph/0610872",
     [r"astro-ph/0610872", r"Price (?:&|and) Monaghan"],
     "Plummer-sphere sampling background for the 100 + 100 collisionless merger.")
work("HAI10", "notes", "grav", "Hairer 2010 (lecture notes)", "E. Hairer", 2010,
     "Geometric numerical integration, lecture 2", "lecture notes", "https://www.unige.ch/~hairer/poly_geoint/week2.pdf",
     [r"Hairer"],
     "Separable-Hamiltonian Verlet construction behind the kick-drift-kick integrator.")
work("Y14", "paper", "grav", "Yurin & Springel 2014", "D. Yurin, V. Springel", 2014,
     "An iterative method for the construction of N-body galaxy models in collisionless equilibrium", "MNRAS 444, 62 (arXiv:1402.1623)",
     A + "1402.1623",
     [r"1402\.1623", r"Yurin", r"\bGal[Ii][Cc]\b", r"\bGALIC\b", r"\bY14\b"],
     "GalIC-style equilibrium galaxy models for the disk/halo initial conditions (G4 specification).")
work("E16", "paper", "grav", "Eddington 1916", "A. S. Eddington", 1916,
     "The distribution of stars in globular clusters", "MNRAS 76, 572",
     "https://articles.adsabs.harvard.edu/pdf/1916MNRAS..76..572E",
     [r"Eddington", r"1916MNRAS"],
     "Abel (Eddington) inversion for spherical equilibrium distribution functions.")
work("S79", "paper", "grav", "Schwarzschild 1979", "M. Schwarzschild", 1979,
     "A numerical model for a triaxial stellar system in dynamical equilibrium", "ApJ 232, 236",
     "https://articles.adsabs.harvard.edu/pdf/1979ApJ...232..236S",
     [r"Schwarzschild", r"1979ApJ\.\.\.232", r"\bS79\b"],
     "Nonnegative orbit-superposition feasibility for compound-disk equilibria.")
work("PLUM", "named", "grav", "Plummer 1911", "H. C. Plummer", 1911,
     "On the problem of distribution in globular star clusters", "MNRAS 71, 460", "",
     [r"Plummer"],
     "Plummer softening kernel and Plummer-sphere initial conditions (named, not cited).")

# --- ISM cooling & star formation --------------------------------------------
work("SH03", "paper", "ism", "Springel & Hernquist 2003", "V. Springel, L. Hernquist", 2003,
     "Cosmological smoothed particle hydrodynamics simulations: a hybrid multiphase model for star formation",
     "MNRAS 339, 289 (astro-ph/0206393)", A + "astro-ph/0206393",
     [r"astro-ph/0206393", r"Springel (?:&|and) Hernquist", r"Springel[–\-]Hernquist", r"2003MNRAS\.339", r"2003\.06206", r"\bSH03\b"],
     "The two-phase star-formation and feedback model targeted by the G3 ISM stage (specification).")
work("V13", "paper", "ism", "Vogelsberger et al. 2013", "M. Vogelsberger, S. Genel, D. Sijacki, P. Torrey, V. Springel, L. Hernquist", 2013,
     "A model for cosmological simulations of galaxy formation physics", "MNRAS 436, 3031 (arXiv:1305.2913)", A + "1305.2913",
     [r"1305\.2913", r"Vogelsberger et al\.? \(?2013"],
     "Star formation threshold of 0.13 hydrogen nuclei per cm^3 used as a check of the two-phase model.")
work("L19", "paper", "grav", "Ludlow et al. 2019", "A. D. Ludlow, J. Schaye, R. Bower", 2019,
     "Numerical convergence of simulations of galaxy formation: the abundance and internal structure of cold dark matter haloes",
     "MNRAS 488, 3663 (arXiv:1812.05777)", A + "1812.05777",
     [r"1812\.05777", r"Ludlow et al"],
     "Softening, two-body relaxation and time steps in dark matter haloes.")
work("KWH96", "paper", "ism", "Katz, Weinberg & Hernquist 1996", "N. Katz, D. H. Weinberg, L. Hernquist", 1996,
     "Cosmological simulations with TreeSPH", "ApJS 105, 19 (astro-ph/9509107)", A + "astro-ph/9509107",
     [r"astro-ph/9509107", r"Katz,? Weinberg", r"\bKWH(?:96)?\b", r"1996ApJS\.\.105"],
     "Primordial cooling network: ten cooling channels and seven rate coefficients (cooling specification).")
work("CEN92", "paper", "ism", "Cen 1992", "R. Cen", 1992,
     "A hydrodynamic approach to cosmology: methodology", "ApJS 78, 341",
     "https://articles.adsabs.harvard.edu/pdf/1992ApJS...78..341C",
     [r"\bCen \(?1992", r"1992ApJS\.\.\.78", r"\bCen92", r"10\.1086/191630", r"19920039690"],
     "Signed Compton exchange with the CMB, Eq. (17).")
work("BLA81", "paper", "ism", "Black 1981", "J. H. Black", 1981,
     "The physical state of primordial intergalactic clouds", "MNRAS 197, 553",
     "https://articles.adsabs.harvard.edu/pdf/1981MNRAS.197..553B",
     [r"Black \(?1981", r"1981MNRAS\.197", r"\bBlack81"],
     "Primary source behind KWH rates; Table 3 settles the dielectronic-cooling exponent.")
work("HM96", "paper", "ism", "Haardt & Madau 1996", "F. Haardt, P. Madau", 1996,
     "Radiative transfer in a clumpy universe. II. The ultraviolet extragalactic background", "ApJ 461, 20 (astro-ph/9509093)",
     A + "astro-ph/9509093",
     [r"astro-ph/9509093", r"Haardt", r"\bHM96"],
     "UV background history: the modified HM96 background assumed by SH03.")
work("DAV99", "paper", "ism", "Davé et al. 1999", "R. Davé, L. Hernquist, N. Katz, D. H. Weinberg", 1999,
     "The low-redshift Lyman alpha forest in cold dark matter cosmologies", "ApJ 511, 521 (astro-ph/9807177)",
     A + "astro-ph/9807177",
     [r"astro-ph/9807177", r"Dav[eé]'? et al", r"\bDave99", r"10\.1086/306722"],
     "UV-background normalization details referred to by SH03.")
work("FG20", "paper", "ism", "Faucher-Giguère 2020", "C.-A. Faucher-Giguère", 2020,
     "A cosmic UV/X-ray background model update", "MNRAS 493, 1614 (arXiv:1903.08657)", A + "1903.08657",
     [r"1903\.08657", r"Faucher", r"\bFG20", r"uvb-fg20", r"fg20_"],
     "Modern UV/X-ray background rate tables for photoionization and photoheating.")
work("FIX09", "paper", "ism", "Fixsen 2009", "D. J. Fixsen", 2009,
     "The temperature of the cosmic microwave background", "ApJ 707, 916 (arXiv:0911.1955)", A + "0911.1955",
     [r"0911\.1955", r"Fixsen"],
     "CMB temperature T0 = 2.72548 K for the Compton term.")

# --- units, standards & reproducibility --------------------------------------
work("CODATA", "standard", "std", "CODATA 2022", "NIST / CODATA", 2022,
     "Fundamental physical constants, 2022 CODATA adjustment", "NIST reference data",
     "https://physics.nist.gov/cuu/Constants/Table/allascii.txt",
     [r"CODATA"],
     "Measured constants (for example mu0) for the SI/cgs unit system.")
work("IAU15", "paper", "std", "Mamajek et al. 2015 (IAU B3)", "E. E. Mamajek, A. Prša, G. Torres et al.", 2015,
     "IAU 2015 Resolution B3 on recommended nominal conversion constants for selected solar and planetary properties",
     "arXiv:1510.07674", A + "1510.07674",
     [r"1510\.07674", r"IAU 2015", r"Resolution B3", r"IAU B3", r"\bI15\b"],
     "Nominal solar GM for the gravity unit system.")
work("PRSA16", "paper", "std", "Prša et al. 2016", "A. Prša, P. Harmanec, G. Torres et al.", 2016,
     "Nominal values for selected solar and planetary quantities: IAU 2015 Resolution B3", "AJ 152, 41 (arXiv:1605.09788)",
     A + "1605.09788",
     [r"1605\.09788", r"Pr[šs]a\b"],
     "Nominal GM table and exact au/parsec conversions.")
work("FIPS", "standard", "std", "NIST FIPS 180-4", "NIST", 2015,
     "Secure Hash Standard (SHS)", "FIPS PUB 180-4", "https://nvlpubs.nist.gov/nistpubs/FIPS/NIST.FIPS.180-4.pdf",
     [r"FIPS[ .\-]?180"],
     "SHA-256 for seeded deterministic sampling and evidence hashes.")
work("MORT66", "named", "std", "Morton 1966", "G. M. Morton", 1966,
     "A computer oriented geodetic data base and a new technique in file sequencing", "IBM technical report", "",
     [r"\bMorton\b"],
     "Weighted Morton (Z-order) ownership of cells across MPI ranks (named, not cited).")
work("NEU74", "named", "std", "Neumaier 1974", "A. Neumaier", 1974,
     "Rundungsfehleranalyse einiger Verfahren zur Summation endlicher Summen", "Z. Angew. Math. Mech. 54, 39", "",
     [r"Neumaier"],
     "Compensated summation for deterministic, layout-independent reductions (named, not cited).")

# --- moving gas, gravity, validation and future disc experiments ---------------
def article(id, area, label, authors, year, title, aid, role, doi=None):
    """Use one work for a preprint and its journal DOI."""
    import re
    patterns = [re.escape(aid)]
    if doi:
        patterns.append(re.escape(doi))
    work(id, "paper", area, label, authors, year, title, "arXiv:" + aid, A + aid, patterns, role)


work("LPP19", "paper", "geom", "Li et al. 2019", "W. Li, G. O. Passmore, L. C. Paulson", 2019,
     "Deciding Univariate Polynomial Problems Using Untrusted Certificates in Isabelle/HOL",
     "J. Autom. Reasoning 62, 69–91", "https://doi.org/10.1007/s10817-017-9424-6",
     [r"10\.1007/s10817-017-9424-6"],
     "Sturm–Tarski background for certifying the timing of mesh topology changes.")
article("GS08", "bench", "Gardiner & Stone 2008", "T. A. Gardiner, J. M. Stone", 2008,
        "An Unsplit Godunov Method for Ideal MHD via Constrained Transport in Three Dimensions",
        "0712.2634", "Reference for the three-dimensional magnetic benchmark.")
article("G2", "bench", "Springel 2005", "V. Springel", 2005,
        "The cosmological simulation code GADGET-2", "astro-ph/0505010",
        "Evrard collapse initial conditions and radial profile comparison.")
article("G4", "grav", "Springel et al. 2021", "V. Springel, R. Pakmor, O. Zier, M. Reinecke", 2021,
        "Simulating cosmic structure formation with the GADGET-4 code", "2010.03567",
        "Reference for the Gaussian separation of mesh and short-range tree forces.")
article("BEP97", "grav", "Bagla et al. 1997", "J. S. Bagla, S. Engineer, T. Padmanabhan", 1997,
        "Scaling Relations for Gravitational Collapse in Two Dimensions", "astro-ph/9707330",
        "Physical interpretation of a planar, translation-invariant cosmological box.")
article("MS98", "grav", "Martel & Shapiro 1998", "H. Martel, P. R. Shapiro", 1998,
        "A Convenient Set of Comoving Cosmological Variables and Their Application", "astro-ph/9710119",
        "Supercomoving gas and particle variables of the expanding boxes, in the plane and in three dimensions.")
W[-1]["patterns"].append(r"Martel (?:&|and) Shapiro")
article("NFW97", "grav", "Navarro et al. 1997", "J. F. Navarro, C. S. Frenk, S. D. M. White", 1997,
        "A Universal Density Profile from Hierarchical Clustering", "astro-ph/9611107",
        "Initial radial density profile of the truncated live dark halos.", "10.1086/304888")
article("VM12", "grav", "van der Marel et al. 2012", "R. P. van der Marel et al.", 2012,
        "The M31 Velocity Vector. II. Radial Orbit Towards the Milky Way and Implied Local Group Mass",
        "1205.6864", "Distance and orbital velocity scales for an idealized isolated pair.")
article("SAW24", "grav", "Sawala et al. 2024", "T. Sawala et al.", 2024,
        "Apocalypse When? No Certainty of a Milky Way – Andromeda Collision", "2408.00064",
        "Uncertainties in the future orbit of the actual Local Group.")
article("HS10", "movmesh", "Heß & Springel 2010", "S. Heß, V. Springel", 2010,
        "Particle hydrodynamics with tessellation techniques", "0912.0629",
        "Voronoi pressure force used as the starting point for the isolated disk pilot.")
article("RL16", "grav", "Riols & Latter 2016", "A. Riols, H. Latter", 2016,
        "Gravitoturbulence in magnetised protostellar discs", "1605.01873",
        "Sheet gravity in the coupled magnetic box and the M6a comparison.")
article("RLP17", "grav", "Riols et al. 2017", "A. Riols, H. Latter, S.-J. Paardekooper", 2017,
        "Gravito-turbulence and the excitation of small-scale parametric instability in astrophysical discs",
        "1706.06537", "Future disc stability comparison.", "10.1093/mnras/stx1548")
article("RRLL20", "grav", "Riols et al. 2020", "A. Riols, B. Roux, H. Latter, G. Lesur", 2020,
        "Dust dynamics and vertical settling in gravitoturbulent protoplanetary discs", "2003.01167",
        "Future tests of vertical dust settling.", "10.1093/mnras/staa567")
article("RZVG25", "grav", "Rendon Restrepo et al. 2025a", "S. Rendon Restrepo, U. Ziegler, M. Villenave, O. Gressel", 2025,
        "Gravito-turbulent bi-fluid protoplanetary discs I. An analytical perspective to stratification",
        "2503.13136", "Vertical equilibrium of gas and dust, including the independent Figure 4 comparison.", "10.1051/0004-6361/202453434")
article("RG26", "grav", "Rendon Restrepo & Gressel 2026", "S. Rendon Restrepo, O. Gressel", 2026,
        "An efficient spectral Poisson solver for the nirvana-III code: the shearing-box case with vertical vacuum boundary conditions",
        "2510.10070", "Vertical vacuum gravity for the gas and dust box. The magnetic box uses a different vertical boundary.")
# Related disc literature, separate from the M6 benchmark targets.
article("GTNM15", "grav", "Gressel et al. 2015", "Oliver Gressel, Neal J. Turner, Richard P. Nelson, Colin P. McNally", 2015,
        "Global simulations of protoplanetary disks with ohmic resistivity and ambipolar diffusion",
        "1501.05431", "Background for global winds with non-ideal MHD. M6 targets local disc models.", "10.1088/0004-637X/801/2/84")
article("GRB20", "grav", "Gressel et al. 2020", "Oliver Gressel, Jon P. Ramsey, Christian Brinch, Richard P. Nelson, Neal J. Turner, Simon Bruderer", 2020,
        "Global Hydromagnetic Simulations of Protoplanetary Disks with Stellar Irradiation and Simplified Thermochemistry",
        "2005.03431", "Background for irradiated global discs and thermochemistry. Outside the M6 targets.", "10.3847/1538-4357/ab91b7")
article("RRRZ25", "grav", "Rendon Restrepo et al. 2025b", "S. Rendon Restrepo, T. Rometsch, U. Ziegler, O. Gressel", 2025,
        "Self-gravity in thin protoplanetary discs: 1. The smoothing-length approximation versus the exact self-gravity kernel",
        "2506.10812", "Background for the effect of vertical thickness on thin-disc forces.", "10.1051/0004-6361/202555989")
article("VBG26", "grav", "Van den Bossche & Gressel 2026", "Marc Van den Bossche, Oliver Gressel", 2026,
        "Formation of spirals in early stage protoplanetary discs",
        "2603.23317", "Context for the formation of spiral structure in young discs.", "10.1051/0004-6361/202557851")
article("RR26", "grav", "Rendon Restrepo 2026", "S. Rendon Restrepo", 2026,
        "Self-gravity in thin protoplanetary discs: 2. Numerical convergence solved and revealing the overestimation in mass of formed planets with softening",
        "2605.13461", "Thin-disc force convergence and planet masses. This series is separate from the M6b gas and dust work.", "10.1051/0004-6361/202660974")
article("ZS22a", "movmesh", "Zier & Springel 2022a", "O. Zier, V. Springel", 2022,
        "Simulating cold shear flows on a moving mesh", "2205.07916",
        "Moving-mesh shear flow control for M6.", "10.1093/mnras/stac1783")
article("ZS22b", "movmesh", "Zier & Springel 2022b", "O. Zier, V. Springel", 2022,
        "Simulating the magnetorotational instability on a moving mesh with the shearing box approximation",
        "2208.01065", "Moving-mesh reference for the local magnetic shear tests.", "10.1093/mnras/stac2831")
article("ZS23", "movmesh", "Zier & Springel 2023", "O. Zier, V. Springel", 2023,
        "Gravito-turbulence in local disk simulations with an adaptive moving mesh", "2212.02526",
        "Adaptive disc comparison in the M6 plan.", "10.1093/mnras/stad319")
# Three-dimensional galaxies and boxes with gas, 24-25 December 2026.
article("P16", "movmesh", "Pakmor et al. 2016", "R. Pakmor, V. Springel, A. Bauer, P. Mocz, D. J. Munoz, S. T. Ohlmann, K. Schaal, C. Zhu", 2016,
        "Improving the convergence properties of the moving-mesh code AREPO", "1503.00562",
        "Time integration and gradients of the gas solver used for galaxies.", "10.1093/mnras/stv2380")
W[-1]["patterns"].append(r"Pakmor et al\.? \(?2016")
work("TSS94", "paper", "fv", "Toro, Spruce & Speares 1994", "E. F. Toro, M. Spruce, W. Speares", 1994,
     "Restoration of the contact surface in the HLL-Riemann solver", "Shock Waves 4, 25", "https://doi.org/10.1007/BF01414629",
     [r"Toro, Spruce", r"\bHLLC\b", r"10\.1007/BF01414629"],
     "HLLC flux of the gas solver used for galaxies and cosmological boxes.")
work("EIN88", "paper", "fv", "Einfeldt 1988", "B. Einfeldt", 1988,
     "On Godunov-Type Methods for Gas Dynamics", "SIAM J. Numer. Anal. 25, 294", "https://doi.org/10.1137/0725021",
     [r"Einfeldt", r"10\.1137/0725021"],
     "Bounds of the wave speeds in the HLLC flux.")
work("SOD78", "paper", "bench", "Sod 1978", "G. A. Sod", 1978,
     "A survey of several finite difference methods for systems of nonlinear hyperbolic conservation laws",
     "J. Comput. Phys. 27, 1", "https://doi.org/10.1016/0021-9991(78)90023-2",
     [r"\bSod \(?1978", r"10\.1016/0021-9991\(78\)90023-2"],
     "Shock tube test of the gas solver used for galaxies.")
work("YVD00", "paper", "bench", "Yee et al. 2000", "H. C. Yee, M. Vinokur, M. J. Djomehri", 2000,
     "Entropy Splitting and Numerical Dissipation", "J. Comput. Phys. 162, 33", "https://doi.org/10.1006/jcph.2000.6517",
     [r"Yee et al\.? \(?2000", r"10\.1006/jcph\.2000\.6517"],
     "Smooth vortex in equilibrium that measures the order of the gas solver.")
work("EVR88", "paper", "bench", "Evrard 1988", "A. E. Evrard", 1988,
     "Beyond N-body: 3D cosmological gas dynamics", "MNRAS 235, 911", "https://doi.org/10.1093/mnras/235.3.911",
     [r"\bEvrard\b", r"10\.1093/mnras/235\.3\.911"],
     "Collapse of a cold gas sphere under its own gravity.")
work("H90", "paper", "grav", "Hernquist 1990", "L. Hernquist", 1990,
     "An analytical model for spherical galaxies and bulges", "ApJ 356, 359", "https://doi.org/10.1086/168845",
     [r"Hernquist \(?1990", r"10\.1086/168845"],
     "Density of the dark halo and the bulge of the model galaxies.")
work("H93", "paper", "grav", "Hernquist 1993", "L. Hernquist", 1993,
     "N-body realizations of compound galaxies", "ApJS 86, 389", "https://doi.org/10.1086/191784",
     [r"Hernquist \(?1993", r"10\.1086/191784"],
     "Velocities of the model galaxies from the Jeans equations.")
work("FRE70", "paper", "grav", "Freeman 1970", "K. C. Freeman", 1970,
     "On the Disks of Spiral and S0 Galaxies", "ApJ 160, 811", "https://doi.org/10.1086/150474",
     [r"Freeman \(?1970", r"10\.1086/150474"],
     "Rotation curve of a thin exponential disk.")
work("ST99", "paper", "grav", "Sheth & Tormen 1999", "R. K. Sheth, G. Tormen", 1999,
     "Large-scale bias and the peak background split", "MNRAS 308, 119", "https://doi.org/10.1046/j.1365-8711.1999.02692.x",
     [r"Sheth (?:&|and) Tormen", r"10\.1046/j\.1365-8711\.1999\.02692"],
     "Expected number of dark matter halos in the 128^3 box.")

# Black holes, bars, dust and magnetic shear, 26 December 2026.
article("K08", "grav", "Khalatyan et al. 2008", "A. Khalatyan, A. Cattaneo, M. Schramm, S. Gottloeber, M. Steinmetz, L. Wisotzki", 2008,
        "Is AGN feedback necessary to form red elliptical galaxies?",
        "0712.3289", "Accretion and thermal feedback in the galaxy experiments.",
        "10.1111/j.1365-2966.2008.13093.x")
W[-1]["patterns"].append(r"Khalatyan et al\.? \(?2008|\bK08\b")
article("SDH05", "grav", "Springel et al. 2005", "Volker Springel, Tiziana Di Matteo, Lars Hernquist", 2005,
        "Modeling feedback from stars and black holes in galaxy mergers",
        "astro-ph/0411108", "Relative speed, Eddington cap and unresolved accretion in the black hole model.",
        "10.1111/j.1365-2966.2005.09238.x")
W[-1]["patterns"].append(r"\bSDH05\b")
article("C09", "grav", "Cattaneo et al. 2009", "A. Cattaneo et al.", 2009,
        "The role of black holes in galaxy formation and evolution",
        "0907.1608", "Review of the two modes of black hole feedback.",
        "10.1038/nature08135")
W[-1]["patterns"].append(r"Cattaneo et al\.? \(?2009|\bC09\b")
article("S07", "grav", "Sijacki et al. 2007", "Debora Sijacki, Volker Springel, Tiziana Di Matteo, Lars Hernquist", 2007,
        "A unified model for AGN feedback in cosmological simulations of structure formation",
        "0705.2238", "Low accretion rate bubble feedback in the black hole specification.",
        "10.1111/j.1365-2966.2007.12153.x")
W[-1]["patterns"].append(r"Sijacki et al\.? \(?2007|\bS07\b")
article("GZ07", "bench", "Gressel & Ziegler 2007", "Oliver Gressel, Udo Ziegler", 2007,
        "Shearingbox-implementation for the central-upwind, constraint-transport MHD-code NIRVANA",
        "astro-ph/0701903", "Radial shearing images and the magnetic boundary control.",
        "10.1016/j.cpc.2007.01.010")
W[-1]["patterns"].append(r"Gressel (?:&|and) Ziegler")
article("HB11", "fv", "Hubbard & Brandenburg 2011", "Alexander Hubbard, Axel Brandenburg", 2011,
        "Magnetic helicity flux in the presence of shear",
        "1006.3549", "Shearing-advective gauge for a periodic residual vector potential.",
        "10.1088/0004-637X/727/1/11")
W[-1]["patterns"].append(r"Hubbard (?:&|and) Brandenburg")
article("PG09", "bench", "Pessah & Goodman 2009", "Martin E. Pessah, Jeremy Goodman", 2009,
        "On the Saturation of the Magnetorotational Instability via Parasitic Modes",
        "0902.0794", "Motivation for testing three-dimensional perturbations of an MRI channel.",
        "10.1088/0004-637X/698/1/L72")
W[-1]["patterns"].append(r"Pessah (?:&|and) Goodman")
work("GAM01", "paper", "grav", "Gammie 2001", "C. F. Gammie", 2001,
     "Nonlinear Outcome of Gravitational Instability in Cooling, Gaseous Disks",
     "ApJ 553, 174", "https://doi.org/10.1086/320631",
     [r"Gammie \(?2001", r"10\.1086/320631"],
     "Relation between cooling time and gravitational stress in a disc.")
work("DMS95", "paper", "grav", "Dubrulle et al. 1995", "B. Dubrulle, G. Morfill, M. Sterzik", 1995,
     "The Dust Subdisk in the Protoplanetary Nebula",
     "Icarus 114, 237", "https://doi.org/10.1006/icar.1995.1058",
     [r"Dubrulle et al\.? \(?1995", r"10\.1006/icar\.1995\.1058"],
     "Settling under constant diffusion in the vertical dust test.")
work("HGB95", "paper", "bench", "Hawley et al. 1995", "J. F. Hawley, C. F. Gammie, S. A. Balbus", 1995,
     "Local Three-dimensional Magnetohydrodynamic Simulations of Accretion Disks",
     "ApJ 440, 742", "https://doi.org/10.1086/175311",
     [r"Hawley, Gammie (?:&|and) Balbus \(?1995", r"10\.1086/175311"],
     "Motion of radial images in the local sliding box.")
work("GLB65a", "paper", "grav", "Goldreich & Lynden-Bell 1965a", "P. Goldreich, D. Lynden-Bell", 1965,
     "I. Gravitational stability of uniformly rotating disks",
     "MNRAS 130, 97", "https://doi.org/10.1093/mnras/130.2.97",
     [r"Goldreich (?:&|and) Lynden-Bell \(1965\)", r"10\.1093/mnras/130\.2\.97"],
     "Vertical modes in the linear gravitational stability control.")
work("GLB65b", "paper", "grav", "Goldreich & Lynden-Bell 1965b", "P. Goldreich, D. Lynden-Bell", 1965,
     "II. Spiral arms as sheared gravitational instabilities",
     "MNRAS 130, 125", "https://doi.org/10.1093/mnras/130.2.125",
     [r"Goldreich (?:&|and) Lynden-Bell 1965", r"10\.1093/mnras/130\.2\.125"],
     "Local rotating flow and sheared disturbances in the disc.")
work("EP24", "paper", "grav", "Epstein 1924", "P. S. Epstein", 1924,
     "On the Resistance Experienced by Spheres in their Motion through Gases",
     "Phys. Rev. 23, 710", "https://doi.org/10.1103/PhysRev.23.710",
     [r"Epstein \(?1924", r"10\.1103/PhysRev\.23\.710"],
     "Stopping time of small grains in dilute gas.")
work("HB22", "paper", "fv", "Huang & Bai 2022", "P. Huang, X.-N. Bai", 2022,
     "A Multifluid Dust Module in Athena++: Algorithms and Numerical Tests",
     "ApJS 262, 11", "https://doi.org/10.3847/1538-4365/ac76cb",
     [r"Huang (?:&|and) Bai \(?2022", r"10\.3847/1538\-4365/ac76cb"],
     "Flux of pressureless dust where streams converge.")
work("VGF16", "paper", "fv", "Vico et al. 2016", "F. Vico, L. Greengard, M. Ferrando", 2016,
     "Fast convolution with free-space Green's functions",
     "J. Comput. Phys. 323, 191", "https://doi.org/10.1016/j.jcp.2016.07.028",
     [r"Vico et al\.? \(?2016", r"10\.1016/j\.jcp\.2016\.07\.028"],
     "Truncated Green function for the open vertical gravity solve.")
work("F18", "paper", "grav", "Fujii et al. 2018", "M. S. Fujii, J. Bédorf, J. Baba, S. Portegies Zwart", 2018,
     "The dynamics of stellar discs in live dark-matter haloes",
     "MNRAS 477, 1451", "https://doi.org/10.1093/mnras/sty711",
     [r"Fujii et al\.? \(?2018", r"10\.1093/mnras/sty711"],
     "Designing the bar experiment from the disc contribution to the rotation curve.")
work("PWG15", "paper", "grav", "Portail et al. 2015", "M. Portail, C. Wegg, O. Gerhard", 2015,
     "Peanuts, brezels and bananas: food for thought on the orbital structure of the Galactic bulge",
     "MNRAS 450, L66", "https://doi.org/10.1093/mnrasl/slv048",
     [r"Portail et al\.? \(?2015", r"10\.1093/mnrasl/slv048"],
     "Orbital frequency ratios in the stellar bar.")
work("SS04", "paper", "grav", "Shen & Sellwood 2004", "J. Shen, J. A. Sellwood", 2004,
     "The Destruction of Bars by Central Mass Concentrations",
     "ApJ 604, 614", "https://doi.org/10.1086/382124",
     [r"Shen (?:&|and) Sellwood \(?2004", r"10\.1086/382124"],
     "Central mass as a control on the persistence of stellar bars.")
work("SD09", "paper", "grav", "Sellwood & Debattista 2009", "J. A. Sellwood, V. P. Debattista", 2009,
     "Stochasticity in N-body simulations of disc galaxies",
     "MNRAS 398, 1279", "https://doi.org/10.1111/j.1365-2966.2009.15219.x",
     [r"Sellwood (?:&|and) Debattista \(?2009", r"10\.1111/j\.1365\-2966\.2009\.15219\.x"],
     "Motivation for repeating bar simulations with paired random seeds.")
work("HMS82", "paper", "grav", "Heisler et al. 1982", "J. Heisler, D. Merritt, M. Schwarzschild", 1982,
     "Retrograde closed orbits in a rotating triaxial potential",
     "ApJ 258, 490", "https://doi.org/10.1086/160100",
     [r"Heisler, Merritt (?:&|and) Schwarzschild \(?1982", r"10\.1086/160100"],
     "Planar control for retrograde orbits in the bar.")
work("W77", "paper", "ism", "Weaver et al. 1977", "R. Weaver, R. McCray, J. Castor, P. Shapiro, R. Moore", 1977,
     "Interstellar bubbles. II. Structure and evolution",
     "ApJ 218, 377", "https://doi.org/10.1086/155692",
     [r"Weaver et al\.? \(?1977", r"10\.1086/155692"],
     "Expansion of a heated bubble in the feedback test.")
work("EIS81", "paper", "fv", "Eisenstat 1981", "S. C. Eisenstat", 1981,
     "Efficient Implementation of a Class of Preconditioned Conjugate Gradient Methods",
     "SIAM J. Sci. Stat. Comput. 2, 1", "https://doi.org/10.1137/0902001",
     [r"Eisenstat \(?1981", r"10\.1137/0902001"],
     "Triangular sweeps in the gas linear solver.")
work("HILL78", "paper", "grav", "Hill 1878", "G. W. Hill", 1878,
     "Researches in the Lunar Theory", "Am. J. Math. 1, 5", "https://doi.org/10.2307/2369430",
     [r"\bHill \(?1878", r"10\.2307/2369430"],
     "Local equations of motion in the rotating frame.")
work("RL79", "book", "ism", "Rybicki & Lightman 1979", "G. B. Rybicki, A. P. Lightman", 1979,
     "Radiative Processes in Astrophysics", "Wiley", "https://ui.adsabs.harvard.edu/abs/1979rpa..book.....R",
     [r"Rybicki (?:&|and) Lightman \(?1979"],
     "High-temperature emission in the black hole feedback model.")
