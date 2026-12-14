# Gas work across a changing 3D Voronoi mesh

14 December 2026 UTC · [Plan](PLAN.md) · [Measurements and hashes](../../../../../../../../tests/reference/m4_face_work/d72920bcbf/checks.json) · [Exact contact inventory](CONTACT.md) · [Box balance](BALANCE.md)

**All 12 gas and particle trajectories matched their controls,
including the restart digests.** At the smallest gravity timestep
the 32 face keys affected by the crossing carried only 0.00091% of
the absolute mass-transfer contribution to the gas–particle potential
during that interval. Most of the gas work discrepancy accumulated
outside the interval containing the crossing. The next checks focus
on mass transport and the force applied to gas in smooth intervals.

![Energy changes and minimum pressure ratios with direct particle forces at three timesteps](work.png)

The experiment uses the [live contact](../README.md) with 27
magnetized gas cells, 64 live massive particles, prescribed generator
motion, local gas caps h and h/2 and synchronized gravitational
kick–drift–kick intervals h. Each trajectory runs through 2H with
H = 1/256. The periodic unit box has G = a = magnetic permeability = 1,
ideal gas γ = 5/3 and binary64 arithmetic. Gas self-gravity and both
directions of the gas–particle interaction use an 8³ particle mesh
with volume-integrated cloud-in-cell (CIC) gas weights. Only the
particle pair method changes. The two TreePM grids use triangular-shaped
clouds and fully opened trees. Their widths count force nodes.
This is a short test at fixed scale factor. It leaves local gravity
clocks, sustained adaptive collapse and expansion open.

## Where the interaction energy changes

For a transfer of mass F from i to j use F (ψⱼ − ψᵢ), where ψ
is the mean of the endpoint volume weights dotted with the mean
of the endpoint grid potentials. Sum transfers for each periodic
face key over the gravity interval before taking absolute values.
The share below is the absolute sum on changed keys divided by
the absolute sum on all keys during the **contact interval**.
The last two columns include both the gas kick work from particles
and the gas contribution to the interaction potential, using the
[separate mass and shape identity](../budget/README.md).
All measurements are in box units with direct particle pairs.

| h | Absolute sum on changed keys | Absolute sum on persistent keys | Changed share | Signed residual in contact interval | Signed residual over 2H |
| --- | ---: | ---: | ---: | ---: | ---: |
| H | 5.383e-8 | 1.385e-3 | 0.00389% | +8.630e-6 | +3.730e-5 |
| H/2 | 1.570e-8 | 6.928e-4 | 0.00227% | +1.901e-6 | +3.726e-5 |
| H/4 | 3.154e-9 | 3.463e-4 | 0.00091% | +1.542e-6 | +3.721e-5 |

At H/4 the signed mass part on changed keys is +3.303e-10.
The shape and force terms refer to whole cells. The percentages
above describe transport alone. They cannot bound the indirect
effect of a contact on later velocities or force interpolation.

The initial endpoint-only geometry check (job 2377) failed. It
found just 12 lost and 12 new keys. [Exact integer clipping](geometry.py)
at alignment (2378) resolved the missing eight. Those faces shrink
to zero and reappear with their original keys. The graph has 101
positive-area faces before alignment, 81 at alignment and 101
afterwards. Each trajectory has 20 retirements and 20 births. Jobs
2379–2381 checked the identities, including periodic images, against
every timestep size and particle method.

## Trial energy source

Each trial starts from the original interval. At fixed impulses,
replace gas kick work by using one arithmetic mean potential per
face. Each adjacent cell receives −F (ψⱼ − ψᵢ)/2 and each cell
also receives minus its own shape term. Do this for both sources.
Recompute pressure from total, kinetic and magnetic energy. The
reported trial sums add independent interval changes. **No trial
state feeds the next interval.**

| Particle pairs | h | Solver ΔE | Trial sum of ΔE | Minimum K ratio, solver | Minimum K ratio, trial |
| --- | --- | ---: | ---: | ---: | ---: |
| direct | H | 3.9783e-5 | 7.4112e-7 | 0.9999021 | 0.9988697 |
| direct | H/2 | 3.9565e-5 | 5.6292e-7 | 0.9999507 | 0.9994291 |
| direct | H/4 | 3.9469e-5 | 5.1835e-7 | 0.9999752 | 0.9997131 |
| tsc32 | H | 4.0581e-5 | 1.5390e-6 | 0.9999021 | 0.9988697 |
| tsc32 | H/2 | 4.0363e-5 | 1.3608e-6 | 0.9999507 | 0.9994291 |
| tsc32 | H/4 | 4.0267e-5 | 1.3163e-6 | 0.9999752 | 0.9997131 |
| tsc64 | H | 4.0131e-5 | 1.0893e-6 | 0.9999021 | 0.9988697 |
| tsc64 | H/2 | 3.9913e-5 | 9.1112e-7 | 0.9999507 | 0.9994291 |
| tsc64 | H/4 | 3.9817e-5 | 8.6657e-7 | 0.9999752 | 0.9997131 |
| cic | H | 4.6669e-4 | 4.2763e-4 | 0.9999021 | 0.9988692 |
| cic | H/2 | 4.6633e-4 | 4.2731e-4 | 0.9999507 | 0.9994288 |
| cic | H/4 | 4.6620e-4 | 4.2723e-4 | 0.9999752 | 0.9997129 |

K is P/ρ^γ. Take the smallest end/start ratio over all cells and
individual gravity intervals. With direct pairs at H/4 the trial
reduces the residual 76.1-fold by construction, leaving the particle
contributions. Pressure stays positive, yet the largest local drop
in K grows from 0.0248 to 0.287 parts per thousand. The number of
cell intervals with K decreasing by more than 1e-12 relative rises
from 72 to 100 out of 216. Mass crosses cell boundaries, so these
local decreases need a periodic entropy check.

## Resolved entropy in the periodic box

The [box balance replay](balance.py) measures the mass-weighted
mean of log(P/ρ^γ) in fixed code units. This is the resolved
specific entropy in units of cᵥ up to a constant. For each trial
we checked its change relative to the solver by a separate sum
of mass times log(1 + ΔP/P). Count decreases larger than 1e-10
in magnitude, as [specified before the replay](BALANCE.md).

| Direct pairs | Solver change over 2H | Sum of trial changes | Intervals decreasing, solver | Intervals decreasing, trial |
| --- | ---: | ---: | ---: | ---: |
| H | +6.720e-6 | −2.095e-5 | 0/2 | 2/2 |
| H/2 | +6.815e-6 | −2.070e-5 | 0/4 | 4/4 |
| H/4 | +6.839e-6 | −2.058e-5 | 0/8 | 7/8 |

**The trial fails the entropy check.** All four methods gave the
same counts. The trial decreased the box mean in 52 of 56 intervals
and the existing solver in zero. Keep the existing kicks. A positive
change in the resolved mean alone cannot establish physical accuracy.

For a face whose sweep S enlarges cell i, a uniform gas at the mean
density ρ₀ would transfer −ρ₀ S to j. In the direct H/4 particle
potential its summed mass term is +1.22623e-6 and its changing shape
term is −1.22623e-6. Across all cases the uniform cancellation and
decomposition errors are below 5.1e-17. The force nodes receive equal
volume to 1.45e-15 relative. The direct H/4 residual therefore still
contains +1.22439e-4 of kick work, −8.52659e-5 from the remaining
mass flux and +3.65040e-8 from the remaining shape term. Test the
acceleration used for gas momentum against the work of the mass flux
on persistent faces. Start with a smooth flow and a stationary mesh,
then include prescribed motion and fluid-selected motion. Resolve
the momentum and thermal budgets together before testing collapse.

The nnewl2 login connection timed out before this additional replay.
REANA ran the [measurements](../../../../../../../../tests/reference/m4_face_work/d72920bcbf/balance.json)
and the expanded 13-test suite separately with Python 3.11.6, one CPU,
2 GiB and one BLAS thread each. The largest identity error was below
3.56e-15. Both workflows passed the record checks, including controls
for corrupted pressure and nonuniform volume deposition. The runs
used the original archived trajectories. The SHA-256 of `balance.json`
is `4b63263ffcb4b759fe3d98898eba134c234f046fc677255c48ecdd362075c78c`.

## Implementation and evidence

The opt-in `advance_kdk_with_event_transfers` in the
[moving stepper](../../../../../../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/coupling.rs)
and its adaptive wrapper accumulate only accepted corrector transfers
and geometrically corrected sweeps. Both owners share one entry with
opposite signs, including deferred updates. The book stays private
until review and the second force and kick succeed. A rejected review
and a failed closing force each left the checkpoint unchanged. Neither
returned a transfer book. The default update and checkpoint format
are unchanged.

* Slurm 2348 on nnewl2 ran the locked workspace suite at `2f4d98cf`
  with Rust 1.85.1. 934 passed and 10 were ignored. At driver source
  `d72920bcbf` job 2349 used Rust 1.97.1 and passed 45 release tests
  for cosmology and the examples, 180 magnetic library tests, strict
  example Clippy and the rejection controls.
* Jobs 2350–2376 used one process and four Rayon workers per evolution,
  one BLAS thread and 12 GiB. Each level ran eight independent jobs
  across two nodes. A one-core replay had to pass before refinement.
  The [Rust check](../../../../../../../../crates/cosmology/examples/adaptive_gravity/contacts/flow.rs)
  recomputed the two Heun rates and the geometric correction on the
  finest contact path. The Python replay reconstructed both kicks,
  volumes, all five conservative gas integrals, pressures and work
  from the saved transfers. The 12 instrumented trajectories counted
  1,250,016 face updates, excluding repeated restart segments. The
  largest absolute discrepancy in the Python identities was 3.56e-15
  or less against a 1e-10 limit.
* Removing the extra records reproduces every same-build control byte
  including the native restart digest. Across builds only the final
  build-dependent digest is excluded. The [parent divergence measurements](../README.md#contact-conservation-and-magnetic-diagnostics)
  at 0, H and 2H still apply. The linear least-squares trace, arithmetic
  face-mean flux per volume and limited reconstructed face-mean flux per
  volume peaked at 4.095e-5, 7.142e-5 and 1.489e-4 in field per box length.
* Job 2382 verified all compressed trajectories and both controls against
  the raw cluster records. The four live, five source and ten transfer
  tests passed. Matplotlib 3.11.2 generated the plot.

## Reproduce the checks

Use Python 3.11 or newer from the repository root. Only the plot
requires Matplotlib. The tests read the previous live and source
archives as well as this experiment's records.

```sh
d=benchmarks/m4/adaptation/volume/work/force/live/transfer
python3 -B "$d/test_transfer.py" -v
python3 -B "$d/balance.py" > balance.json
python3 -B "$d/plot_transfer.py" work.png
```

For one fresh pair, build the release example from the pinned driver
source in the same environment as the original live runs. The comparison
is deliberately strict about the physical records.

```sh
cargo build --release --locked -p cosmology --example adaptive-gravity
driver=target/release/examples/adaptive-gravity
"$driver" live direct 4 4 > live-direct-4.txt
"$driver" live-flow direct 4 4 > live-flow-direct-4.txt
python3 -B "$d/transfer.py" direct 4 live-flow-direct-4.txt live-direct-4.txt
```

For the full Slurm sequence, [submit.py](submit.py) takes two node
names and accepts prerequisite job numbers with `--afterok`.
Use a fresh run directory directly under the sealed build directory.
The [job script](slurm.sh) expects that parent to contain the full
driver revision in `revision`, executable `driver`, site module setup
`ohpc.sh` and SHA-256 manifests `inputs.sha256`, `binary.sha256` and
`controls.sha256` for the build inputs, executables and completed
negative controls. Stage the benchmark scripts and reference data
in the run directory with repository-relative paths and list them
in `records.sha256`. Generate the manifests with `sha256sum` from
their respective directories. Run `python3 -B "$d/contact.py" .`
there after all twelve pairs have passed.
