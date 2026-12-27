# Do gas heating and dark matter reversal occur at the same epoch?

Registered on 27 December 2026 UTC. The [smooth reference](../precursor/RESULTS.md)
passed the work checks up to a = 0.3990756424. The pressure
update in the [isolated collision](../collision/RESULTS.md)
conserved energy and produced compatible jumps on both sides.
Its profile errors sometimes increased when the step shrank.
The [original fixed-volume losses](../../shock-profile/README.md)
and the unresolved three-dimensional work comparison remain open.

## One new mode

Use the [same initial data, units and force integrals](../PROTOCOL.md)
in a periodic comoving unit box with uniform transverse directions,
G = H₀ = 1, Einstein–de Sitter expansion, baryon fraction 0.16,
γ = 5/3, a₀ = 0.25, displacement amplitude 0.625, sound parameter
0.018 and fixed comoving softening 1/16. Use binary64 and no magnetic
field. Keep the exact drift D, kick K, consistent gas inertia and
both path quadratures. Change only the following two rules in the
stream mode.

1. Use the [same dissipative pressure](../collision/PROTOCOL.md#force-and-heat)
   including its unit coefficient, now with the drift interval D
   and each layer's actual mass. The nodal impulse and heat use
   the same pressure. Record the signed expansion defect separately.
   Preserve both H and 2rH/(1+r), the heat increment above reversible
   compression at the new width. Their sums measure contributions
   during the steps. Subsequent compression also changes the final
   heat.
2. Keep the gas layers strictly ordered. Dark matter consists of
   softened points. Retain their masses, labels and continuous
   coordinates when their order reverses. Never sort or reflect
   them to prevent a crossing. Evaluate all sources and targets
   at the same point on the quadrature path, including any coincidence.
   A negative particle label gap is a measurement. It cannot
   authorize a negative gas width.

## Release and checks

Use N = 16, 32, 64 and CLOCK = 192, 384. Start at the original seed
in each run. After all controls pass, run to END = 98. Require
all six initialization records, including the gravitational loads,
to match the corresponding [smooth records](../precursor/rows/provenance.json)
exactly. Compare the heating with that reference before the cold
fold. The zero-field smooth runs remain available unchanged.

Release all six runs to END = 128 only after every previous process,
archive and engineering check passes. Apply the same rule for
END = 192. Each endpoint occurs at a = 0.25 × 2.5^(END/192),
after END × CLOCK/192 steps. Each later trajectory must match its
entire earlier stream through the last recorded boundary. Exclude
only the count in the header and the shorter completion marker.
Verify both raw and archived hashes. Retain failures and partial
records. A stopped history holds the next group. Do not retry
physical failures with a modified clock or pressure.

Retain the [material tolerances](../PROTOCOL.md#independent-review-and-decision)
for all applicable quantities, including gas order, positive masses
and thermodynamic states, momentum, reflection and both work
identities. Require finite positions of every particle at all
times. Recompute the spline force and loads on every path. Require
ratios of Kᵢ = Pᵢ/ρᵢ^γ between successive states and relative to
the initial adiabat at least 1−10⁻¹⁰. Compare the step ratios with
1 + 2H/[(1+r)I₀] within 10⁻¹⁰. Keep the total thermal lower bound.
Use the same 32 iterations and 5 × 10⁻¹³ velocity tolerance.

## Physical diagnostics

Track the minimum signed particle gap and first nonpositive gap.
Separately interpolate the reversal of labels N/2 ± 1 using the
[original definition](../../shock-profile/PROTOCOL.md). Retain gas
profiles at the last sample with a ≤ 0.4, the last before measured
reversal when available, and the final sample. Compare density on
the same 16 material intervals at each endpoint. Keep mass-weighted
log entropy, its positive and negative contributions, minimum and
central entropy ratios, mass below the entropy floor, thermal ratio
and peak density relative to the mean. At every boundary after 0.4
apply the original two-sided pressure-drop and jump screen on both
halves, using moving faces and mean layer velocities. Keep every
outcome, including missing support. A compatible sample alone
cannot identify a shock. No new physical accuracy or timing limit
is defined. Release depends on engineering checks only.

## Execution

Use one locked Linux release, offline, with LTO off and 16 codegen
units, formatting and strict Clippy. Run each Rust material test and
every Stream, Profiles and Crossing method separately on REANA.
Stage Python modules flat with each test. Submit ready peers
concurrently with one CPU and thread per case including BLAS,
OpenMP, Rayon and the Rust test runner. Use 1 GiB for Python and
2 GiB for Rust. Keep commands, input hashes, receipts and failures.

~~~sh
./solver TEST --exact --nocapture
python3 -B test_stream.py Stream.test_NAME -v
python3 -B test_profiles.py Profiles.test_NAME -v
python3 -B test_crossing.py Crossing.test_NAME -v
timeout 1800 ./solver stream N CLOCK END
python3 -B crossing.py rows --through END
~~~
