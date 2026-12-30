# Frozen source transfer control ST1

Registered before running the measurements. This is an isolated source
operator experiment for item 9. C1, C2 and the magnetic disc are open.
No volume solver, hydro, induction, expansion, kicks or halo catalogue
enters this experiment.

Use [G3 amendment 1](../../g3/one-zone/PROTOCOL.md) and
[the stochastic endpoint split](../../../docs/galaxy/COSMIC_STARS.md).
Use the ionized z=0 physical threshold, primordial cold extension,
zero UV, CMB at the stated epoch, gamma 5/3, default two-phase parameters,
passive metals, prompt recycling, smooth thermal feedback and no winds or BH.
Use binary64 SI. The Rust worker runs the existing RandomStars and
Interstellar implementation. Key one draw per parent by namespace 1,
index 0..11, accepted step 0..3, seed [17;32]. Record expected locked
mass separately from particle mass. This is not the deterministic
one-particle-per-subinterval model. Give sampled particles their parent's
centroid and peculiar velocity, the outer formation interval and midpoint
estimate and activate only at its end.

Twelve fixed cubes in a 3 by 2 by 2 grid each start with 1e35 kg,
60% clouds, 0.1% metals and density ten times the threshold. Hot specific
energy is 0.01 times the returned-mass SN energy. Use unequal nonzero
velocities. Add a fixed off-grid dark monopole of 5e35 kg. Isolated
direct gravity uses G=6.67430e-11 and common physical Plummer softening
one quarter of a cube side, with all distinct pairs including new-new
pairs and no self terms. Run four physical 1 Myr transactions at fixed a.
Compare these independent cases, each on one and four process owners.

| case | a | target / initial cell mass | guide field | boost (km/s) |
|---|---:|---:|---|---|
| dense | 1 | 1e-8 | yes | none |
| early | 0.25 | 0.002 | yes | none |
| bare | 0.25 | 0.002 | no | none |
| drift | 0.25 | 0.002 | yes | (300,-200,100) |

The uniform rationalized physical field equals sqrt(initial density)
times (30,-40,20) km/s. Store Bc=a² B, Vc=V/a³, a m v and
E*=a²(U+K)+a Vc |Bc|²/2. Store heat independently. The fluctuation
potential is zero, all flux is harmonic. Hold geometry, A, Bc and field
energy exactly fixed during birth. Compare recovered heat from E* with
stored heat. Physical raw energy includes gas, stellar kinetic and W.
For F formed and L expected locked, predict prompt return 0.1 F,
L=0.9 F, new metals 0.02 L and thermal change
Q=0.1 F u_SN + heating - cooling - heat carried into stars.
Check these per parent, including proportional heat and tracer removal.
The independent potential jump is -G/epsilon sum dm (m_before - dm)
over actual draws because every other monopole sees unchanged total
co-located mass. Require raw energy change to agree with Q + jump
and corrected drift after cumulative subtraction to close. Compare
the pair sum and analytic jump separately. Do not remove the jump
from reported raw histories.

Use strict G-BIRTH-LEDGER scales for this subset. Normalize mass, tracer,
momentum and angular errors by initial gas mass, initial metal mass,
initial gas sum m|v| and sum m|r||v| respectively, using vector norms.
Normalize thermal and total energy errors by initial thermal and initial
U+K+magnetic+|W| respectively, jump residual by initial |W|. Local
denominators are per parent. Require mass, L, momentum and metal errors
<1e-12, angular <1e-11, energy and jump errors <1e-10. Require finite
admissible states, nonzero radiation, evaporation, condensation and SN,
all 48 births for dense and both draws and misses in early. Require
exactly identical source histories for early/bare/drift, and identical
canonical checkpoint and final state across owner counts and a fresh
midpoint restart with changed ownership. Reject malformed or repeated
proposals and a damaged checkpoint. Inject a late invalid proposal
before retry and require no accepted-state change. Failures stay visible.

Each test and case runs separately on REANA, concurrent within phase,
1 CPU for preflight, one CPU per worker for measurements, 2 GiB,
single-thread children. The coordinator waits for the children and joins
by immutable ID. These are local OS processes with serialized exchange,
not MPI, distributed gravity or an extension of production restart files.
Only release measurements after build and test receipts are checked.

## ST2 MPI transport extension

Register separately before MPI preflight or MPI source execution. Keep
the ST1 source executable, inputs, limits, reduction and references. Only
proceed to the MPI sources if ST1 and an independent MPI transport
preflight pass. Run each of dense, early, bare and drift as one REANA
workflow with 4 CPUs, 2 GiB and single-thread kernels. Compare to the
serial archived record at the same parameters.

Use MPICH 4.3.2 and mpi4py 4.1.1. In a four-rank run assign parent i
to (i+step) modulo three. Rank 3 contributes an empty batch, participates
in all collectives and writes the step-two checkpoint. On step index 2
introduce a bad parent on rank 1 before calling the Rust kernel. All
ranks must reject the entire attempt and keep their accepted digest,
then retry the identical interval. Exchange by allgather and commit by
parent ID. Every rank must agree on every accepted digest. A new
two-rank job in the same workflow reads the checkpoint on rank 1,
broadcasts it, repartitions between both ranks and completes the last
two steps without a fault. Require identical canonical midpoint and
end states, including all worker records and stars, with and without the
fault and across both ST1 owner counts. No edits to the production
solution. The parent catalogue and accepted state are replicated. No
claim of scaling or independent gravity ownership.

## ST1 archived sensitivity calculation

After seeing the ST1 histories, before computing these ratios, record
three accounting errors to compare against the existing 1e-10 energy
limit. Use only the archived histories and the original physical scale
E₀ = U+K+magnetic+|W| at startup. Report (1) the absolute final drift
after subtracting Q alone, (2) the spurious loss divided by E₀ for a
proportional debit of each parent's fixed magnetic energy at every
sampled birth, and (3) the cumulative excess divided by E₀ from
injecting the smooth SN energy twice. These are algebraic sensitivities
at the measured states. No faulty trajectory is evolved and the original
limits and verdicts are unchanged.

## Execution audit

The original four-CPU workflows logged nproc with OMP_NUM_THREADS=1
and an unlimited cpu.max. That output alone cannot establish launch
affinity. Keep those receipts and repeat the four-CPU cases with the
same commands, binaries and inputs after a separate transport preflight.
Record sched_getaffinity, effective cpuset and nproc with and without
the OpenMP setting. Stop before launching a child if fewer than four
CPUs are visible. Require byte-identical complete output SHA-256 for
each repeat. No new physics comparison.
