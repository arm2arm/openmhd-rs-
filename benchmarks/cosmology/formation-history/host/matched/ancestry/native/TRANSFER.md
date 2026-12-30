# Does an MPI source start keep the measured dark order?

Supplement to the [two native trajectories](PROTOCOL.md). Frozen
30 December 2026 after the completed 32³ trajectory and reference
snapshots, while the 64³ trajectory was still running. Neither new
z = 10 output has been imported into C3 yet. The historical 32³ files
already differ in full-file digest from the new ones. The old files
remain untracked. This test only uses the new ID-bearing output.

Use each verified z = 10 pair, after a real scheduled sort, with the
existing Linux MPI build `acc862ae9` of `cosmic-box-mpi`. Its C2
reader imports the unsplit owner ranges and checks the regenerated
centres and volumes before any stellar sources. Use `stars-zero-uv`
with `--c2-collapsing` and end equal to the exact input a = 1/11.
Request four MPI processes and one Rayon thread per rank, four CPUs,
16 GiB and 900 s, one independent REANA workflow per ready input.
Use h = 0.678, target mass 0.1 in units of 10¹⁰ solar masses/h, seed
17 and shared gravity. Choose zero radiation explicitly, with no wind,
sink, increased UV, redshift extrapolation or source advance.

Require the digest-verified input record of the matching trajectory, the
two SHA-256 bindings and checksum of the original DXID0001 companion,
full ID permutation, nonidentity order and the matching parent digest
in `c2-origin.txt`. Verify header, all data pages, count, motion,
initial and final clock equality, zero steps and source budgets,
and no new particles or stars. Compare all seven dark columns and
all saved gas site coordinates, masses, energies, momenta and tracers
to the native input without reordering. Require exact bytes for dark
matter and identical binary64 values for the named gas fields. Require
per-cell relative volume agreement to 10⁻⁸ and no stellar expectations.

Reconstruct the initial ID-ordered dark phase array by applying the
verified parent permutation to the **imported C3 bytes**. Require the
same digest and dark group labels as the source-free analysis. Check
that an altered or absent parent sidecar is refused by the observer.
A valid crosswalk would bind the source step-zero checkpoint to the
parent companion. The source driver does not itself persist this map
or check the companion. This exercise cannot validate cooling, UV,
feedback or longer identity continuity.
