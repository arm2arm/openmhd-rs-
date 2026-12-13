# Cross-rank first crossing

After the four [serial sheet tests](../CROSSING.md) and release tests
pass, repeat the 8³ gas and 8³ particle, PM 64³, 192-step sheet on the
two Newton nodes using source `7e65652123` and the separate MPI example.
Use the serial mode of that executable as reference. Keep the existing
[comparison and coverage criteria](README.md). Check the complete
middle and end states on two ranks and then four ranks, and resume
the two-rank midpoint on four. Only then run 96 one-thread ranks with
48 disjoint bindings per node. Resume the four-rank midpoint on 96 ranks.
Require the same physical time, carrier inventory, rank accounting and
force coverage, including positions compared by periodic distance.
Keep every serial, distributed and restart trajectory. The serialized
case and executable must agree on every rank. Require the central
particle layers to reverse order and the final gas peak and central
entropy to exceed the initial values. Report differences in crossing
time and central heating. A resumed calculation has a fresh diagnostic
row at its initial time. Exclude that row from comparisons of step work.

The entire mesh and particle catalogue are replicated on each rank.
Face exchanges and short-range work are distributed and the force grid
is on rank zero. These timings include no adaptive refinement, no
rank-local data migration and no asynchronous stepping.
