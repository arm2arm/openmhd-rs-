# Adaptive gas and live particles in a nonexpanding box

Registered 13 December 2026 UTC for #13 and #15. This is a short
coupling diagnostic. It does not qualify cosmological collapse.

Use the [adaptive gravity example](../../../crates/cosmology/examples/adaptive-gravity.rs)
with the [irregular periodic MHD initial state](README.md), binary64,
γ = 5/3, G = 1, fixed scale factor 1 and four gravity intervals of
2⁻²⁰ in code units. Use 64 live particles of mass 1/16 at rest, with
each coordinate x = (j + 1/4)/4 shifted by −0.04 sin(2πx).
For each PM evaluation place one mass carrier per gas cell at its
actual centroid. Rebuild the input in owner order after any edits.
Use a periodic 8³ Poisson mesh with matched cloud-in-cell deposit and
gather and no tree force. Both species take opening and closing half
kicks from the same field. Drift collisionless particles once between
kicks. The gas advances on the regularized moving mesh with local
steps. A failed trial must not publish the particle updates.

After a locked release build and the example kick test, run five
independent REANA workflows using [run_case.py](run_case.py) with
four threads, 5 GiB and one BLAS thread. Use the same caller policy
and output order as the adaptive controls.

* `mixed` alternates insertion and removal at the start of each
  synchronized window, with two gas clocks.
* `resume` restarts both species after the second window. Compare
  all output bytes, including the state digest at each window.
* `equal` uses identical edits and one hydro clock.
* `fixed` keeps 64 moving cells with two clocks and active gravity.
* `off` uses zero acceleration on both species with edits and two
  clocks. Evaluate the PM energy for diagnosis only.

Require the expected cell counts, 64 live particles, two kick calls
per interval, a positive gas pressure, actual mixed flux exchanges
in the two-clock cases, GCL ≤1e−12, projection and mean field errors
≤1e−9. At every edit and step check each species mass, combined
momentum, gas energy minus reported kick work and collisionless
kinetic energy minus independent mean-velocity work to 1e−10 in unit
box scales. Require nonzero particle motion and gas work when gravity
is on and no kick work when off. Check equal-clock agreement of the
integrated state within 1e−9. Report the PM energy jump for every
edit using both the deposited energy and the estimate with the
assignment diagonal removed. These jumps are measured separately
from mechanical work. No tolerance for a physical collapse or
gravitational energy qualification is inferred from this diagnostic.

## Retained PM sources

The first five controls at `d32b132d95` passed the dynamical and
restart checks. The largest absolute deposited PM energy jump was
8.42e−4 at a remap. It also occurred with the kicks disabled. Removing
the self terms still gave a 4.57e−4 pair energy jump. The fixed-count
control had zero discontinuity. Merely relocating the mass carriers
during a change of cell count changes the discretized force problem.

Register a second comparison as a project experiment. Keep the
original 64 gas quadrature sites and give every cell a row of
nonnegative mass fractions W with unit sum. Initially W is the
identity. For an edit, carry fractions with each actual mass transfer.
Mix the contributions by mass at each receiver. Keep quadrature
positions fixed throughout the edit. The deposited mass at site j
is Σᵢ Wᵢⱼ mᵢ. Return accelerations by the transpose of that map,
gᵢ = Σⱼ Wᵢⱼ gⱼ. Then the gas impulse computed on either representation
is the same. A carrier keeps its own self term across edits.

Between edits, hold W fixed through the hydro window. Drift each site
with the mean displacement of contributing cell centroids, weighted by
the opening contributions Wᵢⱼ mᵢ, using unwrapped positions. Deposit
the new hydro masses at the closing positions before both closing
kicks. Include all rows and site locations in the combined checkpoint.
This dense reference with 64 sites tests consistency for short
intervals. It cannot provide additional force resolution by splitting
a cell. Resampling and long-term quadrature error are open.

After the two release tests, repeat all five controls in the
`retained` profile and repeat the original `mixed` and `fixed` with
`rest` on the same release. Apply all previous diagnostics. Require
each carrier mass to change by at most 1e−13 at each edit and both PM
energy jumps to stay below 1e−12. Require the no-edit controls to
agree to 1e−12 in the physical state diagnostics. Compare total
energy drift over time separately. No thermal compensation is applied.

## Measurements at fixed scale factor

The [initial five runs](../../../tests/reference/m4_adaptation/d32b132d95/gravity.json)
and all [seven runs with the second build](../../../tests/reference/m4_adaptation/7f11da428d/gravity.json)
passed their respective checks on REANA. The second release also
[passed both unit tests](../../../tests/reference/m4_adaptation/7f11da428d/checks.json).
The following comparisons use that single release and the same two
hydro clocks. Each jump is the largest absolute change at an edit.
ΔE is the signed change from initial to final time in gas total energy
plus particle kinetic energy plus the PM pair estimate, in code units.

| Gas deposition | Max jump in deposited energy | Max jump in pair estimate | ΔE |
| --- | ---: | ---: | ---: |
| Centroid per cell | 8.4181e−4 | 4.5699e−4 | −9.5597e−5 |
| Retained sources | 5.5511e−17 | 0 | −2.0300e−8 |
| No edits, either method | 0 | 0 | −1.3970e−8 |

The mixed retained run restarted with identical output, including
the hashes of the combined checkpoints. The largest mass, momentum
or mechanical work residual was 9.16e−16 or smaller. Changing only
the hydro clocks changed the integrated state by at most 2.23e−16.
With no edits, the recorded physical states agreed exactly. With
the kicks off and sites retained, the maximum pair jump was 1.12e−16
or smaller. Removing the discontinuity leaves a measurable energy
drift across the four intervals. Compare the time and spatial errors
separately before interpreting it. The PM force is obtained from
a spectral gradient and CIC gather. Its work can differ from the
change in the deposited quadratic energy.

Replay the compressed traces and the independent budgets with NumPy.

```sh
p=benchmarks/m4/adaptation
r=tests/reference/m4_adaptation
python3 -B "$p/verify_gravity.py" "$r/d32b132d95"
python3 -B "$p/verify_gravity.py" "$r/7f11da428d"
```

## Collective gravity windows

Register a replicated, distributed-face extension of the mixed retained
run. Use the same serial step and particle callback in both drivers.
Repeat the seven serial cases after extracting the shared code. Require
the same physical traces and checkpoint payloads on a given build.
In the MPI build use the [adaptive driver](../../../apps/openmhd-mpi/examples/adaptive/gravity.rs)
with the existing [launcher](mpi_case.py). Run the following segments
as independent REANA jobs after the unit and build checks. Use 5 GiB
and one CPU per rank, with one CPU for serial and one thread per BLAS
and Rayon team.

* Run serial to `split` and `joint`, after one and four gravity windows.
* Stop two ranks after the first window at 65 owners. Restart the
  complete gas, PM source and collisionless state on four ranks.
* Compare to four ranks from the initial state. Every parallel
  checkpoint must match its serial counterpart exactly. Keep the
  previous positive workload, per-sweep balance, geometric closure,
  projection, pressure, budget and PM continuity checks. Require
  four hydro ticks per gravity window and strictly positive work
  on the initially stationary dark matter for each window.
* Before each parallel segment, have rank 1 withhold the opening
  force. Require collective rejection without starting a face sweep
  or modifying the checkpoint. Separately test a failing closing
  force with the in-process layout.

The shared gravity calculation stays on each rank. Only the gas face
evaluations are partitioned. These restarts are at synchronization.
The [pending-flux comparison](RESULTS.md#adaptive-mpi-restart) uses
a different checkpoint inside a hydro window without gravity.
