# A small set of close pairs dominates late acceleration sensitivity

Halving ε from 0.01 to 0.005 comoving Mpc/h changed the acceleration
field by **50.37% in relative RMS** at fixed particle positions.
Only 2,339 of 262,144 particles lie inside the union of the relevant
spline supports. Every other acceleration stayed exactly unchanged.
The large response is consistent with the spline force law. It leaves
no evidence of softening convergence in this force norm.

The [independent radial integral](PROTOCOL.md) predicted every change
to within 3.07 × 10⁻¹⁵ relative RMS. Peak errors stayed below
5.48 × 10⁻¹⁵, and normalized net force below 1.34 × 10⁻¹⁷.
These are checks of the force **difference**. The common PM force
cancels even if it is inaccurate. All three evaluations use the
same late 64³ particle distribution at a = 1, a 512³ force mesh and
the direct short-range sum. No time steps were taken.

| Smaller ε | Larger ε | Pairs in support | Affected particles | Force change | Relative RMS error |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0.005 | 0.010 | 1,197 | 2,339 | 50.37% | 3.061e−15 |
| 0.010 | 0.020 | 7,271 | 12,537 | 45.07% | 2.684e−15 |
| 0.005 | 0.020 | 7,271 | 12,537 | 93.21% | 1.858e−15 |

Force change divides the mass-weighted RMS of the observed difference
by the RMS at larger ε. Error divides the RMS residual by the RMS of
the independent difference. Neither ratio describes halo mass or power
sensitivity after evolving from matched initial conditions.

The [six short restarts](trajectories/RESULTS.md) follow these same
particles to a = 1.0048. The 2,339 initially selected particles account
for 90.38% of the squared velocity response to halving ε from 0.010 to
0.005. The change in halo membership is visible in the pair counts.

All five reader controls and three [REANA captures](logs/provenance.json)
passed. The executable was built at `1d7e6b3b46` and the scripts were
recorded in `40b5becf9a`. The [report](results.json) contains the
release, initial, native, compressed and script hashes. Reproduce
from the preserved `forces.csv.gz` outputs using the [capture names and
replay command](PROTOCOL.md#execution-and-replay). The compact archive
omits the large native packets. They remain in those REANA workspaces.
