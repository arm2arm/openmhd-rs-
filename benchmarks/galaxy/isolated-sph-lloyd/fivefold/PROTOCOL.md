# A 32,000-element disk with adaptive clocks

Start from [the 6,400-element disk](../README.md) with the same halo, gas
mass, thermodynamics, boundaries and two-arm perturbation. Use 160 columns
and 200 staggered rows in the same 36 kpc square. This gives five times
as many sites exactly. Keep the 1.5 Myr cadence through 288 Myr, giving 193
paired frames. Both runs use the same positions, velocities, masses and
specific internal energies. The SPH smoothing length is 1.5 × 36/√32000 kpc.

## Clocks

At each 0.375 Myr synchronization, compute a local limit per owner. Use
length ℓ = √(cell area) for gas and the mean spacing 36/√32000 for SPH.
Let c be the local adiabatic sound speed, s the largest approaching
line-of-centres speed of an opening neighbour (zero if none), and g the
halo acceleration. Use the smaller of 0.16 ℓ/(c+s) and 0.065 √(ℓ/|g|).
These factors are choices for this experiment. Use the existing
[dyadic scheduler](../../../../crates/mhd-parallel/src/time_bins.rs) with
levels 0 through 6, neighbouring steps within a factor two on the opening
graph of real SPH pairs or interior faces. An unrepresentable bound is
an error. A new neighbour may appear inside the window.

* Every SPH particle starts its own linear trajectory and thermodynamic
  predictor at block opening. Sum common-midpoint force and work samples
  into both partners' registers. Close position from the local midpoint
  velocity and close velocity and thermal energy from the integrated
  rates when due. Apply the reflecting boundary in the particle frame.
* Each Voronoi owner takes halo half kicks at the ends of its local
  block. Inactive owners supply linearly predicted primitives from
  opening Euler slopes and halo acceleration at the common gravity half
  tick. Integrate the original two-mesh flux and volume corrections into
  running conserved totals. Only a closed owner restarts from that total.
  Rebuild the predictive Lloyd trajectory with its original 0.20 sound
  speed cap at each fine tick. Do not retain a face when its topology changes.

Both methods use the finest tick of each window to sample interactions.
This keeps each shared exchange paired. Coarse blocks defer state refresh.
This approach makes no claim of a performance gain. Each BINS row
records the window, tick count, local update count, owners changing level,
minimum requested bound and populations at levels 0 to 6.

## Order and evidence

Use source `45cbe0565b`. Build the isolated-disk example and test executable,
then run the six individual Rust tests on REANA. Check the original 80 × 80
fixed-clock preview against the old snapshot bytes. Compare two 3 Myr
adaptive runs to 16 equal steps per frame on the same fine sampling.
Check positivity, total mass, clock accounting, step and frame times,
and a shared initial state. Report the short differences in position,
rotation and radial profiles. These are engineering comparisons. Neither
a convergence rate nor a formal qualification is assigned.

Use one REANA job per case, concurrent within each stage. Request one CPU
and 2 GiB for each unit test, one CPU and 4 GiB for serial SPH, and eight
CPUs and 4 GiB for the mesh. Keep nested libraries single threaded.
Check the full runs against the short prefixes and verify all captured
meshes and both clocks before encoding. Leave all older runs intact.
