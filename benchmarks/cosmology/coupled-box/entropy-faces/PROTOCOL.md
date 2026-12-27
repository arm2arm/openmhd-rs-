# First-step gas fluxes and entropy

Registered 27 December 2026 UTC before the face measurements. All
[twelve paired runs](../paired-impulse/RESULTS.md) failed the original
local entropy limit. Their closing impulses left at most 1.25 × 10⁻²¹
of absolute gravitational heat in code units. The [earlier
reduction](../entropy-projection/README.md) recovered net hydro
increments. It could not identify how much each bounding face and the
second flux evaluation contributed.

Measure those contributions on the original first interval. In
particular, inspect Drift planes 6 at 16³ and 13 at 32³ and compare
both reconstructions at every resolution. Check whether departures
from the smooth flux are already present at the first evaluation,
whether the second evaluation strengthens them, and whether a passively
transported constant entropy changes. The measured initial rate includes
the opening kick. The Drift label denotes the reconstruction policy.
With zero reference velocity and stationary faces the relative speed
in [the drift correction](../../../../crates/mhd-vector-pot/src/moving3/stage.rs)
is zero. A difference between policies cannot identify the responsible
limiter or Riemann branch.

## Fixed controls

Use the [paired protocol](../paired-impulse/PROTOCOL.md) and its
[original initial conditions](../CROSSING.md). The comoving unit cube is
periodic with G = H₀ = 1, Einstein–de Sitter expansion, gas fraction
0.16, γ = 5/3, binary64 and zero magnetic field. Keep the fixed regular
gas mesh, layer gravity with ε = 1/16, opening kick, paired closing
impulse and both particle kicks. Use both reconstruction policies, N =
8, 16, 32 cells per side per component, and both 192 and 384 interval
clocks from a = 0.25 to 0.625. Stop after the first interval. Neither
the production solver nor its step controls change. With the new flag
the [example](../../../../crates/cosmology/examples/sheet_force/face_audit.rs)
requests the existing periodic Heun predictor and face ledger. It
creates a fresh sidecar. The flag requires a fresh paired first step.

Record the revision, Linux release build and compiler, flags, executable
digests, commands, workflow IDs, resource requests, stdout, stderr,
statuses and file digests. Format and lint the target. Build on Slurm
with LTO off and 16 codegen units, retaining the release test executable.

```sh
export CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16
cargo fmt -p cosmology --check
cargo clippy --offline --locked -p cosmology --example sheet-force -- -D warnings
cargo build --offline --locked --release -p cosmology --example sheet-force
cargo test --offline --locked --release -p cosmology --example sheet-force --no-run
```

On REANA run the following preflights independently. Use four cores
and 10 GiB for each Rust test, one core and 1 GiB for Python. Use one
Rayon pool and one thread for any nested library.

```sh
export RAYON_NUM_THREADS=4
./sheet-force-tests infall::face_audit::tests::periodic_layer_flux_has_the_physical_sign --exact --nocapture
./sheet-force-tests infall::face_audit::tests::audit_preserves_the_paired_trace_and_checkpoint --exact --nocapture
python3 -B -m unittest discover -s benchmarks/cosmology/coupled-box/entropy-faces -p 'test_*.py' -v
```

The example checks the periodic sign and adjacency and requires
byte-identical CSV and native checkpoint for the observed and ordinary
8³ paired Drift step. The standard-library reader tests synthetic
positive and negative fluxes, vector kinetic energy, near-equal mass,
both stages, and rejection of altered states, exchanges and records.

After the preflights pass, run all twelve independent cases concurrently
in separate REANA workflows and clean directories. Use four CPU cores,
four Rayon threads and 10 GiB each. For each combination set N and C
from the above list and run the corresponding single command. Keep
rejected cases and exclude incomplete files.

```sh
./sheet-force --infall --threads 4 --paired-impulse --audit-faces "drift-$N-$C.flux" "$N" "$C" 0.0625 --stop-at-step 1 > "drift-$N-$C.csv"
./sheet-force --infall --threads 4 --limited-linear --paired-impulse --audit-faces "linear-$N-$C.flux" "$N" "$C" 0.0625 --stop-at-step 1 > "linear-$N-$C.csv"
```

## Sidecar and independent balances

The header records `C2_FACE_AUDIT_V1 POLICY N Δτ`. In each of the
three ordered sections, a row contains the section name, zero-based
plane index i and the integrals (m, Jₓ, Jᵧ, J𝓏, E) of gas mass,
canonical momentum and total energy in volume V = 1/N. OPEN follows
the opening kick, PREDICT is the Euler predictor and ACCEPT is the
Heun state before the closing impulse. A RIGHT row gives i, the count
N² and four five-component vectors. These hold the old rate F₀, the
predictor rate F₁, the reported Euler exchange and the reported Heun
exchange. The rates include face area. Positive x points from plane i
to i+1 at x = (i+1)/N, including the last periodic seam. Transverse
pairs lie within one plane and cancel. END gives N. The driver requires
regular cell volumes and face areas, zero GCL exchange, no magnetic
field and a complete face inventory. It sums each column with compensated
binary64 addition.

Require finite complete records and the exact CSV clock. For each of
the five components separately, check the following in code units to
absolute error below 10⁻¹².

* The Euler exchange equals Δτ F₀ and the Heun exchange equals
  Δτ (F₀ + F₁)/2 at every interface.
* Each stage minus OPEN equals the corresponding exchange at i−1
  minus that at i. The global change vanishes.
* Each stage's transverse momenta vanish.

Require positive mass and pressure at each stage. Compare the OPEN and
ACCEPT densities and pressures with the initial and final CSV profiles.
Check relative entropy, reflection of the accepted entropy change, the
minimum and the summed absolute transferred mass against the CSV. Use
absolute error below 10⁻¹⁰ in code units or in the stated ratios. The
paired closing impulse preserves heat to the previously registered
bound. It changes momentum, so the accepted hydro momentum is checked
through the face exchanges.

## Exact finite-step attribution

Let a denote OPEN and b either PREDICT or ACCEPT, q = J/m,
H = E − |J|²/(2m), p = (γ−1) H/V and K = p/(m/V)^γ. Use the initial
CSV value Kᵢ for each plane. Define

    B(m) = Kᵢ (m/V)^γ V/(γ−1)
    h = [B(m_b) − B(m_a)]/(m_b − m_a)
    W = (q_a · q_b/2 − h, −(q_a + q_b)/2, 1)/B(m_b)

Use log1p and expm1 for the secant and γB(m_a)/m_a at equal mass.
The kinetic energy difference is exactly
(q_a + q_b) · ΔJ/2 − (q_a · q_b) Δm/2. With U = (m, J, E),

    K_b/Kᵢ − 1 = [H_a − B(m_a)]/B(m_b) + W · ΔU.

Contract W separately with each signed left (+) and right (−) term

    Δτ F_smooth
    Δτ (F₀ − F_smooth)
    Δτ (F₁ − F₀)/2      for ACCEPT only.

At each edge invert x = u + D sin(2πu)/(2π) by bisection, D = 0.25/0.4.
Use ρ̄ = 0.16 × 3/(8π), ρ = ρ̄/(1 + D cos(2πu)), q = √0.25 (x − u),
K₀ = 0.018²/(γ ρ̄^(γ−1)) and p = K₀ ρ^γ. The instantaneous smooth
positive-x Euler flux before the opening kick is

    F_smooth = (ρq, ρq² + p, 0, 0, q [ρq²/2 + γp/(γ−1)]).

Require closure below 10⁻¹⁰ in K/Kᵢ on every plane at both stages.
Report mass, momentum and energy terms in the box frame and both face
totals at the accepted minimum in the first half of the box. Count all
planes below the original bound. The split uses the same stage weights
on both faces. Its terms describe that finite-step balance. Individual
terms need not be invariant under a boost or represent parcel heating.

For sensitivity only, estimate the instantaneous numerical rate before
the opening kick from the two clocks. For kick factor
s = 2[(a₀ a₁)^(1/4) − √a₀], use the intercept of the line through
(s, F₀) at the two durations, and subtract F_smooth. Contract it with
the fine ACCEPT weights and duration at the fine minimum. Report each
side and the net. This assumes local linearity in s. Two samples do
not establish an order of convergence.

Separately transport m Kᵢ offline with the recorded mass rates. Take
the upwind plane's specific value at each interface, recompute it using
the measured predictor masses, then use the two stage fluxes with the
same Heun weights. Require the initial, predicted and accepted specific
values to agree with the uniform K₀ to relative error below 10⁻¹⁰.
This constant-scalar consistency check cannot diagnose entropy
production in shocks. It never feeds back into the solution.

## Reduction and scope

Collect the matching CSV and flux files in DIRECTORY. Run in the full
repository with Python 3.9 or later and its standard library.

```sh
python3 -B benchmarks/cosmology/coupled-box/entropy-faces/audit.py DIRECTORY > results.json
```

Append `--case drift-8-192` or another case key for an isolated check
without the two-clock comparison. The [reader](audit.py) verifies the
original archive digests through the [paired checks](../paired-impulse/check.py)
and the [paired row receipts](../paired-impulse/rows/provenance.json).
Replay the earlier transport, force, kick, energy and impulse checks.
Require each CSV value to agree with the paired record to absolute
error below 10⁻¹⁰ and preserve its physical verdict. Report exact CSV
identity separately. A failure of these controls or a missing case
rejects the audit. Exit zero denotes successful accounting only.
`physical_pass` retains the separate local and total thermal bounds of
the paired protocol, including the 10⁻¹⁰ tolerance. No change of limits,
longer run, shock or C2 qualification follows from this measurement.

## Ledger path regression

A trial must not name the native restart as its output. Check that
the face and viscosity paths reject empty names and checkpoint
extensions before opening files, including mixed-case extensions.
Run `infall::tests::trial_ledgers_reject_checkpoint_paths` and repeat
`infall::face_audit::tests::audit_preserves_the_paired_trace_and_checkpoint`
and `infall::viscosity::tests::first_step_is_isolated_from_native_restarts`
on one locked release on REANA. Use a separate exact-test workflow
per case with four CPUs, four Rayon threads and 10 GiB. Keep BLAS
and OpenMP single-threaded. This does not release a longer run.
