# The second stage exhausts the combined timestep allowance

**All four leading waves failed in the second SSPRK evaluation.**
The transport test alone passed, and the face waves alone would
also have fitted. Their sum crossed the unchanged limit of 0.9.
Thermal conduction was the largest individual term in every
rejection. The accepted state stayed unchanged in all four cases.

The [diagnostic](PROTOCOL.md) retained the original steps and
compared 7,614 values at 282 common sample times across the four
trajectories. All matched exactly. The 16 completed unit windows
retain their original energy checks. No failed trial was retried
and no trajectory was extended.

## Last attempted interval

Each contribution is dimensionless, multiplied by Δt = 1/256.
The first stage uses the opening state with a half cooling step.
The remaining columns show the second stage, evaluated on the
Euler trial at t + Δt. That trial time is outside the accepted
history. The wave cell is the zero-based index of the first largest
area-weighted signal sum, with x varying fastest.

| γ | Seed | Step | Stage 1 sum | Waves | Viscosity | Conduction | Stage 2 sum | Wave cell |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 2 | lead | 1083 | 0.899596 | 0.323913 | 0.046453 | 0.531053 | 0.901420 | 11969 |
| 2 | phase | 1082 | 0.899090 | 0.322465 | 0.045907 | 0.532520 | 0.900892 | 15862 |
| 5/3 | lead | 1158 | 0.896740 | 0.370036 | 0.093580 | 0.436949 | 0.900565 | 13119 |
| 5/3 | phase | 1159 | 0.899462 | 0.369719 | 0.093337 | 0.440278 | 0.903334 | 457 |

The conduction contribution grew from
0.2424 at γ = 2 and 0.1616 at γ = 5/3 to the terminal values above.
Conductance itself fell from 0.24 to 0.213–0.220. The thermal rate
increases as the minimum density falls. The initial minimum of
0.9900 fell to 0.4001–0.4008 at γ = 2 and 0.3334–0.3353 at γ = 5/3
in the rejected trials. The viscosity bound uses the simultaneous
density contrast. These global bounds need not be attained at the
wave cell. They constrain the timestep and cannot diagnose local
heating. The data do not establish that halving the step would
suffice at later times.

## Verification

The [25 REANA workflows](rows/provenance.json) include 11 library,
six example and four independent reader controls. All passed before
the four diagnostic runs using Rust revision `05c27a7393`. Across
13,442 stage evaluations, the maximum scaled errors were
5.56 × 10⁻¹⁷ for conductance and 4.42 × 10⁻¹⁶ for the transport rate.
At every common opening the two density extrema matched exactly.
The [executable](../../../../crates/mhd-vector-pot/examples/sheet_onset/limits.rs)
checked checkpoint bytes before and after each rejection. The text
replay checks the corresponding digest pair.

Run `python3 -B limits.py rows | cmp - results.json` in this directory
to compare against the [full reduction](results.json). A successful
replay confirms the [four original failures](../RESULTS.md). The
transport windows beginning at Ωt = 6 remain unobserved.
