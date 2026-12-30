# Combined local clock test for #66

30 December 2026 UTC. After [the separate delays](../approaches/RESULTS.md)
at e15a93055, before the combined option is implemented or run.

Use a new opt-in direct Gaussian-split block clock. Keep all defaults,
forces, kick ordering and dyadic limits. For consecutive equal ln a
intervals at the same η and maximum bin, compare the ordinary opening
proposal at each boundary. Hold every previously fastest member of a
slowing pair that crosses the softening radius in **either** direction.
Use the union over qualifying pairs, including both members of a tie.
Remember the unmodified proposal only, to prevent an inherited hold
from propagating. First, restarted, clipped and changed-policy steps
start fresh. A rejected step must leave prior history intact.
The criterion is independent of particle IDs.

Use the original s1 and s2 coarse starting states and two intervals of
0.00125 in ln a, η = 0.00125, maximum bin 12, 64³ particles in a
periodic 100 comoving Mpc/h cube, direct 512³ Gaussian TSC, comoving
ε = 0.02 Mpc/h, identical cosmology and binary64 arithmetic. Preserve
the [frozen 28 pairs](../approaches/selection.json) and verified η/16
and η/64 references at the same PM endpoints.

Run all independent controls concurrently as separate REANA workflows
(one thread and CPU, 2 GiB each). Include periodic entry and exit, ties,
no inhibited refinement, reciprocal kicks, failed steps, a history
reset and the ordinary path. After all pass, reproduce both ordinary
runs in parallel and require every original native and sparse digest.
Then test the combined option at both epochs concurrently. Use eight
CPUs and Rayon workers, one OpenMP and BLAS thread, 20 GiB and a
900-second solver timeout per evolution. Require the exact union of
the two independently verified delay masks and the original crossing
counts, unchanged first-half sparse traces, matching IDs and masses,
sparse impulse accounting, and normalized net momentum drift below
10⁻¹⁰. Stop at any failed prerequisite. No longer run.

Measure x (periodic) and q = a v vector RMS against η/64 over the
full box, selected pairs and direction cohorts. Compare ordinary,
combined, separate delays and η/16. Report decreases and increases.
Measure scheduled reciprocal kicks, time spent preparing the option,
wall and CPU duration and peak resident memory. Single process
measurements on separate hosts cannot establish a speedup. Preserve
the original 23/24 halo comparison and 144/144 power results. These
short replays do not qualify a clock or change any acceptance limit.
