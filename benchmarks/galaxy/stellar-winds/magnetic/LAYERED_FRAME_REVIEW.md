# Independent review of the paired layered frame-zero diagnostic

27 December 2026 UTC. I inspected `7f01c6e9c02cc052b012fe304c5d28d71892bece`
against the [registration](LAYERED_FRAME.md) at parent `b8fcaefd`, the
model sources and the archived inputs and receipts. This is a source and
record review only. I ran no builds, tests, mesh generation or workflows.
Line references to `frame.rs` are under
`crates/galaxy-sim/src/models/graded/readiness/`.

**Proceed with the two independent frame-zero diagnostics after matching
immutable preflight and all 12 separate controls pass.** I found no
blocking discrepancy for that measurement. The runner needs external
receipt and paired-output checks described below. A successful measurement
would still leave the bounded operators, moving geometry, adaptation,
matched hydro controls and coupled evolution unqualified.

## What the inputs bind

I compared the literals and byte order with the first [thermal](../fivefold/movie_rows/thermal.jsonl)
and [kinetic](../fivefold/movie_rows/kinetic.jsonl) rows, the earlier
[thermal](graded/thermal.log) and [kinetic](graded/kinetic.log) logs,
the [whole sample](layered/sample.json) and the [site receipt](layered/volume-budget.json).
The following SHA-256 values agree.

| Input | SHA-256 |
|---|---|
| Thermal checkpoint | `f5dd7f742abca5a2f339a8bab38c66b38607c181af13e93f94365c4eb9ec689a` |
| Kinetic checkpoint | `330de79cdb9d975397e8a4833d0c9b526176bbf1d5cd1d0e6b60f62af72a8de4` |
| 1,275,000 centred bodies | `8d52ab3d96039b1982f536bf87d4eeedcc348fdbbc6b13b0c7c10cf336251867` |
| Same bodies after placement | `dd994e2e691df5f43c1553c71726c80355e0b361838e4f232a9f4771dc72e34f` |
| 2,181,464 centred gas tuples | `5e9a8dcef111a2ec266bf0e64b4317a837472c71d153d11844f4cf50377efdfd` |
| 403,775 atmospheric xyz triples in box order | `183fd8efadcd860228713e217ee22bdb84e451bb5f3a642e15fb327bc993d6b3` |

- `frame.rs:73–98` checks the mode-specific restart before decoding,
  exact re-encoding, 227,521 original cells, zero time and steps, placed
  bodies and the original 5 × 10⁻⁶ mass target in 10¹⁰ solar masses.
  Settings come from the sealed restart, including 0.15/∛5 kpc softening,
  four gas substeps and 20,000 kpc³ merge ceiling. The stellar draw seed,
  thermal mode without wind, kinetic fraction 0.25 and loading 2 match
  the [original driver](REPLAY.md). The thermal format relies on the
  caller for the stellar model. The wind decoder also checks the stored
  parameters, threshold, target and seed. Fresh stars supply the floor
  and new reservoirs. The original system goes out of scope first.
- Lines 100–143 sample the isolated barred galaxy with key 2, 750,000
  halo, 125,000 bulge, 400,000 disc stars and 100,000 original gas
  tuples. Only the gas is resampled. The body hash covers ID, kind,
  mass, position, velocity, metals and birth time. The gas hash covers
  position, velocity, mass and specific heat, with Z = 0.01 checked
  separately. All numeric payloads use the archived little-endian order.
  The assembly callback verifies the translated disc prefix (+250 kpc
  once), excludes the loose fill and checks the volume-rule suffix and
  total before `Gas::restore` allocates the new mesh. The 3,000,000 disc,
  999,999 atmosphere and 8,000,000 proposal-cube limits remain. The
  [first incomplete fill](layered/first-budget.json) stays rejected.
- Lines 144–160 verify the closed 500 kpc cube, flow motion, γ = 5/3,
  ordered disc conserved bytes (m, m v, m(u + |v|²/2), four tracers),
  placed bodies before and after initialization, feedback presence and
  settings. `System::new` computes gravity and prepares gas slopes and a
  timestep without advancing, sorting or adapting the state. Every gas
  counter must equal 1,275,000 + i through 3,860,238. The seed and
  comparison bind namespace 1 and these counters in the same order.

## Geometry, adaptation and field

`frame.rs:163–261` checks finite positive volumes, neighbour minima,
masses, thermal energies, densities and pressures, finite phase totals,
wall and transition faces, finite maximum transition h ratio and relative
volume error ≤ 10⁻⁹. Ambient mass is 10⁻⁹ V, energy 21,000 times mass,
momentum and all tracers zero. Different volumes can change total
ambient mass and disc pressure. The exact disc contents and ambient
checks constrain velocities and tracers. The explicit primitive checks
are on density and pressure.

The adaptation scan uses both directions of every real face and ignores
walls. It matches `crates/galaxy-sim/src/system.rs:846–871` before
conflict resolution. Merge
requires m below half target, V below the ceiling and V < 4 Vmin.
Split requires m above twice target or V > 10 Vmin. The share sums
V |Banalytic|²/2 once over the union of those candidates and divides by
the whole analytic energy. The earlier count of 2,148,648 low-mass disc
sites tested only the mass clause. Actual removals, splits and field survival
cannot be inferred here.

The [survey](SUPPORT.md) includes self and both full real face rings
before the 4h centroid cut, h = V^(1/3). It cross-checks the prefix with
the metal tag. Every count above 256 rejects, including all-zero stencils.
Singular gradient inversions and opposite walls reject. Reach > 8h proves
a diameter violation. Reach in (4h, 8h] leaves it unresolved and also
prevents a pass. The diagnostic continues to collect field evidence
where possible.

The compact vertical potential uses R = 9 kpc, H = 125 pc, zero cleaning
scalar and 0.1 μG = 10⁻¹¹ T at the analytic maximum. The code samples
volume centroids and tests each atmospheric analytic vector directly.
The [curl screen](RESOLUTION.md) retains the quadratic fit and both
independent divergence measures. Lines 348–365 require both peaks within
1%, both maximum magnetic-to-thermal pressure ratios < 1, vector L1 ≤ 0.1,
energy ratio in [0.9, 1.1], fitted atmospheric energy below 1% of the
analytic total and no failed fits. Each fitted Σ V h |div B| / Σ V |B|
must be ≤ 0.1, separately for the weighted neighbour gradient trace and
the signed shared arithmetic face flux. Analytic divergence and maxima
are diagnostics. Failed fits contribute zero only to partial measurements.

## Preflight, resources and interpretation

Verify the locked release build, pinned x86_64 image, linked libraries,
source and runner, the sealed executable and the inventory of both test
binaries, including both ignored frame cases. Record the new
binary hashes. The earlier volume receipt records architecture and binary
hashes. Check image identity against the workflow configuration as well.

| Artifact | SHA-256 |
|---|---|
| Sealed `original` from `fe362cd2` | `1808b01b2d0a69d1426feb697ded8cd4169859f994375d6bd171f3d300f21ae3` |
| Reviewed `frame.rs` | `51a19c1f2aba199b20842b8ed470557e59fff49a08485d2a9a8f4a0c2ac9d161` |
| [Runner](layered-frame.sh) | `8171792f0e266e5b8eeb188a1f1d3bab33be3e134d82286b86dabf40f01f7bf6` |

Use the release library test executable as `disc` for the six
[atmosphere controls](VOLUME_GRADE_REVIEW.md) and three
`models::layered::tests` controls (buffer, fractional edge and cost).
The other three are in **the separate `magnetic_start` integration
binary** under `quadratic_curl_on_irregular_points`,
`a_planar_stencil_cannot_determine_the_curl` and
`linear_divergence_interior`. Submit ready controls concurrently, one
workflow each, one CPU, 4 GiB and one harness, Rayon and native thread.
Require exactly one named passing test in each.

After all 12 pass, use two fresh independent workspaces concurrently.
Request four CPUs and 16 GiB each. The runner sets four Rayon workers,
one harness and serial native libraries. At 16 incident faces per cell,
about 20.7 million shared 96-byte faces occupy about 1.85 GiB before
block joining. Blocks and their joined copy coexist. Capacity slack,
indices, search, gravity, slopes and fits also cost memory. The request
is reasonable for a limited trial. Neither peak memory nor runtime is
established on the thin mesh.

The runner limits original preparation to 240 s with last frame zero,
then allows 1,800 s for exactly one ignored
`models::graded::readiness::frame::{thermal,kinetic}` test. It compares
snapshot and restart before and after, preserving a failed test status
when the final comparison succeeds. It prints hashes and cgroup data
without enforcing them. Verify those against preflight and the allocation.
Require fresh `ROW 0` and `SAVED 0` evidence because an existing restart
can bypass regeneration. An unmatched test filter can exit successfully.
Require the exact test name, one selected case, full measurements,
`FRAME ZERO ONLY`, one pass, successful receipt and final comparison for
a positive decision. The shell's `frame unchanged` also appears on failure.
With uncaptured output the first `original_sha256` can share a line
with the test name.

Compare all nine physical hashes across modes (centred bodies and gas,
placed bodies, atmosphere, sites, gas with volumes, IDs, field and
support), and compare the physical reports. The original checkpoint
hashes must differ as registered. The support hash covers ordered counter
and count pairs, omitting the fixed namespace used by the earlier driver.
It does not describe full neighbour membership.

Two reporting limits matter on rejection. The new output omits the
earlier active subset of overfull lists. A wall error can precede a
capacity error in reconstruction, so the fit rejection tally alone
cannot always recover that subset. Also, `compare` can return early on
an undefined diagnostic such as a singular gradient or empty fitted
field, before it reports fit totals. Keep such outputs incomplete.
Where defined, the atmospheric fraction of fitted energy is
`leakage / energy_ratio`. Keep the leakage gate over reference energy.
The output gives energy ratios, omitting absolute magnetic energies,
field-cell count and maximum Alfvén speed from the older seed report.
Retain that distinction if comparing initial-condition records.
Preserve failures and partial logs. A failed mesh gives no field verdict,
and a timeout, resource failure or missing evidence cannot clear a gate.
