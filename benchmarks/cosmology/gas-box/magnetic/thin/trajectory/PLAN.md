# Fixed-trajectory test for the 8168 amplification

1 January 2027. Registered before this audit, using ce9a5f656dd8108928032016a5be46f65a9e09c7.
The prior [matched histories](../feedback/matched.txt) already identify
the first printed peak doubling at outer step 140. This is a targeted
diagnostic, with the original failures, guard and all acceptance rules
unchanged. No candidate selection or new evolution is authorized here.

## Data requirement and stop

Focus on the 8168 trajectory from the saved a = 1/8 state (step 130)
through step 140. Begin all arms with that same A, mean, gas, geometry
and row order. Require every accepted gas substep, including a way to
recover exactly the ordered old and new mesh neighbourhoods, volumes,
centres, periodic offsets, velocities after the opening half push and
before the closing half push, both velocity gradients, ds, growth factor,
damping increment and mapping of cells across sorts. Equivalent data
are the realized departure, motion and Jacobian plus the geometry,
common source increments, growth, clock and permutation. No advancement
on retries. Check identity of these inputs for every arm. Require a live
or archived 8168 control at each update and agreement with the saved
history at its printed precision.

If the sequence or paired control is missing, **stop the deforming
comparison**. Report the coverage gap, the nearest measured bracket,
and a costed minimal future diagnostic. Snapshots at different times,
history summaries, constant-velocity boosts, independently evolved boxes
and interpolated motion cannot supply this sequence. Do not construct
a synthetic path or attribute its growth to 8168.

## Discrimination on one measured trajectory

Keep the original 8168 update, limiter, mean, gauge, common driver
seep, growth, fallback and guard. Feedback, timestep and sorting come
only from the 8168 driver. At every update carry two passive potentials
that differ only in the weight used by Fit::at(origin), including its
polynomial evaluation. In **both**, evaluate the gauge derivative with
the near weights on that arm's own A. Hold its operator fixed, not its
value. Use the same old geometry and departure for both. After each
update, read each A twice on the identical new mesh. Readout never
enters the next update. W is the original wide fit and N the rejected
near fit. At fixed cell identity use seed-normalized vector fields
Bᵢⱼ with interpolation i and curl j. Record

* interpolation at wide curl, Bₙw − Bww, and at near curl, Bₙₙ − Bwₙ
* curl at wide interpolation, Bwₙ − Bww, and at near interpolation, Bₙₙ − Bₙw
* interaction, Bₙₙ − Bₙw − Bwₙ + Bww.

Use the same cell for each difference before taking norms. Record
volume RMS, maximum and location, density, pressure ratio, slip/h,
neighbour IDs, fallback and limiter activity. Require closure of the
three-term decomposition of Bₙₙ − Bww. The near/near arm must reproduce
the driver on every accepted update, including A and fallback status.
Duplicate identical arms, the initial interpolation contrast and the
zero-slip interpolation contrast must vanish. Verify constant A plus a
uniform mean on a stationary periodic mesh. Reject nonfinite or missing
values, untracked permutations, omitted fits and failed controls.
Use 1e-10 times max(1, largest input vector norm) for roundoff in
normalized vector controls and onset reporting. Check each vector
against its own local scale. Compare at the same cell as the driver
peak as well as over all cells. Report the first resolved contribution
of each term and its projection onto the peak direction at step 140.
Allow mixed effects. This tests incremental sensitivity after step 130,
conditional on the existing A, gauge operator and driver forces.

## Local checks even when the sequence is absent

Only inspect small committed rows and source. Match by actual printed a
and retain both outer step indices. Audit all recorded snapshot spacings,
the count of missing interior outer states, and sorts at multiples of 64.
Recheck the first printed difference and factor-two crossings, using
the same descriptive thresholds as [before](../feedback/PLAN.md).
Within each measured snapshot hold state and geometry fixed and read
the existing paired wide and near summaries. Report peak magnitudes,
indices, densities, pressure extrema, vector-difference RMS divided by
wide RMS and first near/wide peak ratio at least two. If maxima differ
identify them separately. A difference of maxima is not a paired vector
effect. Require the initial uniform seed and zero readout difference,
the paired rest and transverse boost controls (RMS change below 1e-10),
complete, finite, unique rows and zero omitted fits. Verify the
previously recorded failed limits and both pressure stops remain.
Reject missing or duplicate rows. These checks do not substitute for
the missing interpolation arms. No new cluster jobs or production runs.
