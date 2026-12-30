# Gravitational work on transported and deformed magnetic volumes

Registered 30 December 2026 UTC, before new calculations, from e1408ca31.
Retain all [earlier measurements](../RESULTS.md), limits and failed gates.
This is a bounded work experiment. The [27 moving cells](../PROTOCOL.md)
change shape as well as mass. Applying only their old face-work estimate
would miss the [geometry term](../../SHAPE.md). The [instantaneous
adjoint](../../adjoint/RESULTS.md) changed the physical force substantially.
Keep the reciprocal momentum law. Test an alternative integrated *energy*
source, motivated by [work on transferred mass](https://github.com/arm2arm/openmhd-rs-/blob/aca6fc910/benchmarks/cosmology/gas-box/angle/heat/README.md).
The present code uses extended volumes and a different interaction.

## Discrete work

Use the original synchronized binary64 KDK, gas and particle impulses,
comoving ideal MHD with γ = 5/3, periodic unit box, G = 1, total mass
3/(8π), gas fraction 0.16, 30³ Gaussian split CIC mesh, spline softening
0.005, base volume quadrature, exact short point pairs, fluid-driven
planes and shared-face curl. No Lloyd iteration or topology changes.
Retain the magnetic source at both ends of each drift. The gas carries
total energy including the actual reconstructed field.

For endpoints 0,1 set A = (a₀+a₁)/2. Let Φᵢⱼ be the potential of
*all* matter at epoch j gathered over normalized gas volume i at
epoch i, with both indices denoting time. Compute the cross-epoch terms
on the actual polyhedra. Use the same short gas pair integral once to
accumulate both reciprocal gathers, with ascending owner order and the
mean of both orders for equal owners. Include same-owner gas terms.
Do not subtract a gas diagonal. Evaluate gas–point interactions on both
crossed geometries. Let Pᵢ = (Φᵢ₀+Φᵢ₁)/2, a vector indexed by gas owner.
An overbar on a vector denotes an arithmetic mean over its endpoints.

* Each owner receives geometry work −A m̄ (P₁−P₀).
* Each actual signed corrector mass exchange F from l to h contributes
  A F (P̄_l−P̄_h), split equally between the two cells. This corresponds
  to assigning the mean of the two potentials to the shared face.
* Apply the usual kinetic opening kick. At closing replace kinetic
  work with the two integrated terms above less the actual opening work.
  Preserve the impulse. Reject nonfinite or nonpositive states atomically.
  Do not add a measured global residual to any cell.
* Compute a separate point-motion work for comparison only. With H the
  point-only binding, diagonal removed, and Cᵢⱼ the interaction of gas
  epoch i with points epoch j, this is
  −A [H₁−H₀+(C₁₁−C₀₀+C₀₁−C₁₀)/2].

The sum of volume and point work must recover −A ΔU by reciprocity.
The physical residual still includes dark kinetic work less its own
binding work. The spectral force need not differentiate CIC energy.
No power or entropy accuracy follows from the algebra. The choice of
half shares is a local approximation, to be assessed separately.

## Controls and sequence

Use locked offline Linux releases with LTO off and 16 codegen units,
format checks and strict Clippy. Run each independent case in its own
REANA workflow, all ready peers concurrently, one CPU and thread for
Rust, Rayon, OpenMP and BLAS, 2 GiB and 900 s per trajectory. Each
force or additional work solve is capped at 500 million evaluations,
one million CIC node candidates per map. Preserve commands, binary
digests, stdout, restart identities, CPU settings and failures.

1. Require the original magnetic example controls and new Rust controls
   first. Cover coincident and different volumes, changing masses and
   points, reversal, periodicity, invalid inputs and resource limits,
   face orientation, pressure, unchanged impulse and magnetic state,
   rollback and checkpoint policy. Use 10⁻¹¹ absolute for gravitational
   identities, 10⁻¹² for local source identities, exact checkpoint and
   rollback comparisons. Replay the archived reader checks.
2. Run the new uniform cases, both fields in both backgrounds for two
   steps. In parallel replay the original offset four-step cases for
   both backgrounds and both fields. Require identical subsequent
   records and checkpoint bytes across midpoint restarts in each run.
   Compare the original endpoint diagnostics and digests against
   [the published summary](../through-d.json). Record any format or
   round-off variation. Require numerical agreement within the original
   arithmetic tolerances.
3. Only after these prerequisites pass, run the new offset histories
   on both fields and backgrounds, two and four steps. Run paired
   ordinary and new expanding guide histories with a second seed at
   both step counts. This seed adds to the offset gas velocity

       (0.009 sin(2πy)cos(2πz), −0.037 s sin(2πy), −0.024 s sin(2πz))

   for s = sinc(π/3) = sin(π/3)/(π/3), sampled at the initial generators.
   Keep pressure, field, density and dark initial data fixed. Recompute
   total energy. Require motion above 10⁻¹⁰ in all three coordinate
   directions. This probes transverse flow with changing volumes while
   retaining product faces.

Use the original drift of 1/1024, a = 1 or Einstein–de Sitter expansion
from 1/4 to (2−1/2048)⁻². Retain the original parent checks on
mass, momentum, positive state, clocks, forces, geometric conservation,
stage solves, work, induction, pressure during expansion and comoving flux.
Reconstruct work from the crossed potentials, actual signed face records
and owner masses. Require agreement with the potential change and
with the remaining particle residual to 10⁻¹¹ absolute per interval.
Verify closing energy against supplied work and the kinetic-only
counterfactual separately. Report the full signed energy defect,
changes under refinement, heat, mass-weighted and per-owner log entropy,
reconstructed magnetic field and all three parent divergence operators,
forces, cost and restart comparisons. Preserve all physical discrepancies.
No new physical threshold, broader qualification or long run follows.

## Independent reader controls

Before reducing new physical rows, also check the new reader on four
standard-library fixtures, in separate concurrent one-CPU, one-thread,
1 GiB REANA workflows. Exercise a closed ledger with two exchanging gas
owners, mixed geometry and a moving point potential. Reverse a face,
inject an inconsistent potential, alter the signed disposition between
owners while preserving the sum, and present malformed owner rows.
Require the correct ledger and reversed orientation to pass, and the
altered inputs to be rejected. These additional arithmetic controls do
not change any numerical limits.
