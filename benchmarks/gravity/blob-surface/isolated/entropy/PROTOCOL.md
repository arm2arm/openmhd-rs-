# Can splitting the same face work differently prevent entropy loss?

Registered as a retrospective analysis on 27 December 2026 UTC,
before reducing the original [isolated work](../PROTOCOL.md) streams.
Those measurements showed that depositing half the gravitational work
on each side of a face conserved total energy and reduced entropy.
Use all 32 accepted steps of all eight face histories on 8³ and 16³,
with and without the guide field and with both spin signs. Preserve
the [reported results](../RESULTS.md). No additional evolution,
source adoption or change in an acceptance threshold is involved.

## What is allowed to vary

Freeze one accepted step at a time. Hold fixed the opening energy
and momentum kick, all mass, momentum, magnetic and total energy
fluxes, the two gravitational fields and the closing momentum kick.
Let Wₑ = Fₑ (ψᵢ − ψⱼ) be the signed gravitational work of the
accepted mass exchange, including periodic gas seams. Here ψ is
the average of the two isolated potentials in time. Keep Wₑ fixed.
Allow the two closing energy deposits for this face to change by
+xₑ and −xₑ with |xₑ| ≤ |Wₑ|/2. This covers every convex split of
the signed work between its owners. Require positive internal energy.

Let uᵢ be each cell's integrated thermal energy at the archived
endpoint and D the signed incidence matrix, positive at owner i.
For γ = 5/3 and unit specific gas constant, the change in total
entropy relative to the archived endpoint is

    f(x) = Σ mᵢ log(1 + (Dx)ᵢ/uᵢ) / (γ − 1).

Use the [original pressure and density](../isolated.py) to reconstruct
each step's entropy change. Record the separate closing-kick change
and net thermal energy change from that kick. A negative thermal sum
excludes preserving the entropy of every cell across that kick.
It need not exclude preserving the integrated entropy of the step.

## Upper and lower bounds

At any feasible split x the entropy is concave in x. Set
gᵢ = mᵢ / [(γ−1)(uᵢ+(Dx)ᵢ)]. For any feasible y the tangent inequality
and the independent limits on each face give

    f(y) ≤ f(x) + Σ [|Wₑ| |gᵢ − gⱼ|/2 − xₑ (gᵢ − gⱼ)].

Start at x = 0. Perform four sweeps of exact one-face maximization,
alternating increasing and decreasing order of owner pairs. Each
coordinate equalizes specific internal energy at the two owners if
the allowed interval permits it. Otherwise take the nearer interval
boundary. Rebuild cell energies from the original endpoint and the
signed transfers at each sweep boundary. Check positivity, capacities,
conservation, monotonicity and the tangent bound, retaining the best
upper and lower bounds including the initial point.

Add these bounds to the original full-step entropy change and to
the closing-kick change separately. Use the existing 10⁻¹⁰ absolute
accounting tolerance as a roundoff guard. An upper bound below
−10⁻¹⁰ rules out a nonnegative entropy change in this family. A
feasible lower bound above 10⁻¹⁰ establishes existence on this frozen
step. Label the rest unresolved. These are binary64 diagnostics,
without interval arithmetic. Changes at separate steps do not describe
a new trajectory. Do not feed the hypothetical deposits to the solver.

## Evidence

Before reduction run each synthetic Split method separately on REANA
using one CPU, one thread and 1 GiB with BLAS and OpenMP restricted
to one thread. Stage split.py and test_split.py and run
`python3 -B test_split.py Split.test_NAME -v`. Require all controls.
Check the prior paired archive. Check the original hashes of
record.faces, work.txt and solver.txt for each workflow against its
original receipt. Reconstruct the step changes and both cumulative
kick measurements within 10⁻¹⁰. From this directory use
`python3 -B bounds.py NATIVE`, with NATIVE/CASE holding the three
native files. Save all per-step bounds and the workflow identities.
