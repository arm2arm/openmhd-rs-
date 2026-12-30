# Why the five restored sheets separated

30 December 2026 UTC. The runtime math library matters even with the
original cleaning bound. Pinning the reference libm and resuming the
native reference executable avoids importing any of the five separated
states. This is a reproducibility fix. It makes no claim that one
trajectory is physically superior.

## Failed histories

All five [restored-guard runs](../LAUNCH.md) repeated the earlier
clock splits correctly. They then departed from the 533b933fe reference.
See the [receipt summary](interruption.json) for the numerical differences,
final captured values, checkpoint hashes and separate interruption.

| γ | Ωτ | First failure Ωt | Field | First step-count difference Ωt | Last captured Ωt |
|---|---:|---:|---|---:|---:|
| 2 | 10 | 13.25 | minimum pressure | 23 | 77.5 |
| 2 | 20 | 27 | minimum density | 45.5 | 73.5 |
| 2 | 50 | 36 | minimum density | none | 72.75 |
| 5/3 | 20 | 41.75 | minimum density | none | 123.5 |
| 5/3 | 50 | 31 | gravitational stress | 59 | 117.5 |

The first four differences are one unit of the last printed digit of
an extremum. The allowance for block totals does not apply to extrema.
The stress difference is two such units. None is an allowed replay.
At the first change in step counts the cumulative halving counts still
match. All five workflows ended with exit 143, without a clean native
stop. The service interruption came later than the discrepancies.

## Crossed controls

[Sixteen REANA controls](controls.json) crossed the two binaries with
two math libraries at both γ values, stopping after the first accepted
step or at Ωt = 0.25. The tests use the same seeded 512² case at Ωτ = 20,
before cooling changes at 10. REANA reported AMD EPYC 9335, 16 available
CPUs and glibc 2.35. Only the math library path changes between the two
environments of a given executable.

| Input | SHA-256 |
|---|---|
| Original solver, 533b933fe | db89652d614a0250c282c6575c42662562fe3391c7079a1b39d87b6d8a61eb6e |
| Guard restored, f50cdcd3e sources | 9c4b3557854ab098dce2739bd3a9dbb3b8ed05b0f1f97ae308402f7399218eba |
| Image libm | ec93672ba45de8a12ff774c9bcd993fa5c00155f0a64dfe1c4e984282eaf236e |
| Reference installation libm | eaf47111e848a75348fff6a2232a1fbac70e262fb342beedcea4b914822ad937 |

The original run did not archive a per-process library map. The pinned
copy matches the reference installation and its saved link sysroot.
The release test is the independently regenerated suffix of each table.

* With a common library both builds agree exactly in the cell arrays
  and all four driver words at both endpoints. Diagnostic sums can
  still differ. The exact histories of the accelerated builds do not
  follow from these short matches.
* With the original executable and different libraries the initial
  totals and all first-step cells agree. By 0.25 all 262,144 cells
  have at least one changed component for each γ. The largest absolute
  difference in integrated cell energy is 1.804×10⁻¹² for γ = 2 and
  1.388×10⁻¹² for γ = 5/3 in code units. The magnetic and scalar
  variables are unchanged. See [the cellwise comparison](cells.json).
* The counters at 0.25 are identical across all four combinations for
  each γ (64 or 60 steps and two retries). For γ = 5/3 the original
  executable's open budget changes from 3.108624469×10⁻¹⁷ to the
  archived 8.881784197×10⁻¹⁸ when the library is pinned.

## When the cell arrays separate

Four [32-step probes](faces.json) and four [adaptive traces](adaptive.json)
used the unmodified original binary, stopping after each accepted step.
The repeated runs reproduced their common first 32 records and ended
with the same cell and driver hashes as the corresponding uninterrupted
runs to 0.25. At each stage a separate observer evaluated the radial face
formula of Config::mesh with the same versioned hypot symbol as the
solver. See [the fixed-step observer](faces.py) and [the extension](finish.py).

A first difference in hypot at step 10 rounds away in the face area.
For each γ, the first unequal area coincides with the first unequal
native cell array at **step 35**. The states and proposed steps still
agree through step 34. The cooling factors are equal at the split.
The earlier integer retry counts remain two in both runs.

| γ | Ωt after step 35 | First stage and radial face | Image area | Pinned area | First unequal next dt |
|---|---:|---|---|---|---:|
| 2 | 0.13805994420360898 | 3, 1 | 0x1.4d83158c1065dp-6 | 0x1.4d83158c1065cp-6 | step 36 |
| 5/3 | 0.13966272509117336 | 2, 2 | 0x1.02740884fd8e4p-4 | 0x1.02740884fd8e3p-4 | step 35 |

The one-unit differences are in the last binary place. This isolates a
runtime-dependent path into the gas update before the clock disagreement.
The area reconstruction is independent of the solver. No single-symbol
substitution was made, so other math calls are not excluded as later
contributors. No guard, timestep, flux, tolerance or historical value was
changed to obtain a match.

See the [native restart plan](PLAN.md) and [reproduction steps](REPRODUCE.md).
