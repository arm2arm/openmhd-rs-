# Active plane-symmetric collapse diagnostic

Only the [face-potential division](VOLUMES.md) qualified for a live
experiment. Freeze the diagnostic at `7718215439`. Reuse the initial
state, zero field, physical units, periodic box, γ = 5/3 and clocks of
[the original crossing](../CROSSING.md). Use ε = 1/16. Run the fixed
3D gas solver and all the original particle labels. Replace both
force evaluations with the same integrated layer potential and apply
each side's work up to its shared face. Stop on lost transverse
symmetry, nonpositive pressure, failed field identities or excessive
CFL. Do not repair a state. This is a separate gravity model with
a plane-symmetry assumption. It never evaluates the PM plan or tree.
Only the sheet executable exposes this experiment.

Run the Cosmology library, periodic box and two example test suites
in release mode before the active test. Give each independent case
24 cores with a single Rayon team on Newton, two cases per node.
Use four cases at 8³ and 16³ per species with 192 and 384 steps.
Save a rolling checkpoint every 24 steps. Stop first at the step
that the earlier [TreePM face work](../RESULTS.md#gravitational-work-and-positivity)
could not accept. Those steps are 97 and 193 at 8³, 124 and 247 at
16³. Require the registered early cold comparisons and balance checks
in each run before resuming the second part. Compare the minimum
plane K at the early output and through this stop.

If all four pass, use the same release and restore each stopped
checkpoint in a new directory. Integrate to a = 0.625. Check all
original clock, mass, force, momentum, face, impulse, energy,
positivity, cold comparison, compression, heating, order reversal
and time refinement limits. Require summed absolute gas work
discrepancies below 10⁻¹¹ and peak expansion-adjusted energy error
below a tenth of each original velocity-source result as in the
[work comparison](../FACE_WORK.md). Report minimum K relative to its
initial value across the entire trajectory. Treat a loss of entropy
before the shock as unresolved even if pressure stays positive.
For the 192-step cases additionally resume step 96 on one thread and
require identical subsequent CSV rows and final bytes.

Retain partial histories and failures. A positive diagnostic cannot
qualify the 3D gravitational operator, a resolved shock, a deforming
mesh, or production cosmology. For example, from a new directory in
the original build, the first 8³ check is

```sh
"$EXE" --infall --threads 24 8 192 0.0625 --checkpoint-steps 24 --stop-at-step 97
```
