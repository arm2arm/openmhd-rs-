# Does force balance change the late radial energy residual?

Registered 27 December 2026 UTC after the [five analytical and
operator controls](controls/provenance.json) passed and before the
first trajectory. Test the [radial reconstruction](PROTOCOL.md) as
a separate candidate. Preserve the [22 failed windows](../extended/RESULTS.md)
and all previous cadence, energy and timestep failures.

## Frozen comparison

Keep the [extended protocol](../extended/PROTOCOL.md), including
the periodic sliding sheet, both gases, three modes, both starting
caps, physical coefficients, binary64 precision, 128² grid, rollback,
restarts and all numerical and transport limits. Change only the
radial interface pressures as registered. At six compare the
initial state and initial samples to the old trajectory, verifying
both binary identities. The evolution may differ from the first
step. Reconstruct the analytic seeds independently. In this series
require exact native prefixes for all longer histories, including
WORK, FINE, thermal and cell records and checkpoint digests, with
only the requested endpoint and completion record excluded.

Observe [stage powers](../extended/stages/PROTOCOL.md#measurements)
in every run, for each unit through the requested endpoint. Apply
the same absolute 10⁻¹¹ per area closure tests on the integrated
work. Keep the signed residuals against sampled stresses, including
the split between trace pressure, advection, Riemann and blend
terms, even when the accounting identity closes. Apply the original
pressure and energy tests and refinement bounds for all registered
units, disjoint segments and prefixes. Retain the coarsest sampling
results separately. The transport screen is diagnostic at 12 and
scored at 18.

For each completed six-unit boundary compare the radial controls
with the prior radial histories. Measure the azimuthally averaged
surface density, connected half-peak and half-contrast widths in
columns, mass concentration in contiguous two-, four- and eight-
column bands and local mass-weighted velocities from the lab-frame
integrals. Use h = 8/128 and subtract the local background shear
when reporting peculiar azimuthal velocity. These descriptive
measures have no release threshold. A passing short history alone
cannot establish ridge resolution or saturation.

## Execution

Use one locked offline Linux release with LTO off and 16 codegen
units. Require formatting, strict Clippy, the five source controls,
all 16 example tests and six Balanced reader controls. Stage
balanced.py and test_balanced.py with extended.py, stages.py,
cadence.py, compare.py, dyadic.py, onset.py, limits.py and check.py.
Submit one independent REANA workflow per case, ready peers
concurrently. Use one CPU and thread including Rayon, BLAS, OpenMP
and the Rust test runner. Use 1 GiB for Python and 2 GiB for Rust.
Retain commands, receipts, hashes, lossless compressed histories
and all failures.

Use GAS in g2, g53, MODE in axis, lead, phase and CAP in 256, 512.
Start all twelve peers from the seed at each END in 6, 12, 18 in
order. A process, archive, accounting or numerical failure holds
the next group. Stop at 18 even if all checks pass.

    ./solver TEST --exact --nocapture
    python3 -B test_balanced.py Balanced.test_NAME -v
    timeout 5400 ./solver balanced GAS MODE CAP END
    python3 -B balanced.py rows --through END
