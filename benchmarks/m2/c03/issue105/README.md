# Issue #105 matched 64³ C03 vortex controls

The [completed endpoint comparison](pr97/verified-endpoints/README.md)
reports 13/13 frozen checks for pressure weight one and 0/13 for gas-only
van Leer reconstruction. Both results apply to the fixed 64³ fixture.
The source patches here document the experiments. The solver defaults
remain unchanged.

The [later Drift comparison](../../../m4/drift-steps/scale/RESULTS.md)
checked both fixed and rigid-rest frames with shared and individual
steps. Each endpoint passed all 13 frozen CT128 checks. Each clock
pair also passed all 13 direct comparisons. These results address
#105 while preserving the original failures on `9770fd00`.

### Archive scope

Node labels and run roots are anonymized in the preflight, parity, execution
and resource records. Checksums in the original manifests refer to the raw
files before redaction. The comparison tables, numerical ledgers and patches
are preserved byte for byte. The [historical queue replacement](pr97/switch.sh.txt)
is preserved as disabled text. The archived batch examples require the
expected scheduler account in `OPENMHD_JOB_USER` and use `OPENMHD_PYTHON`
or the local `python3`.
To use the optional collector, set `OPENMHD_CLUSTER_HOST` to an SSH config
alias and supply the campaign directory with `--campaign`.

Build from the pinned original source using the benchmark patches in this directory. The pressure control preserves the original reconstructed states, signal-weighted face completion, averaged trace normal B and HLL fallback. The reconstruction control substitutes density, all three velocities and pressure on admissible faces. Its periodic directional stencil uses the upstream and downstream cell averages in that face's coordinate direction, with the half-cell increment from the harmonic van Leer slope. Its three magnetic traces remain the original compact traces. It keeps the original limited linear fallback pair and pressure-stencil blend. Both controls use the original vector-potential transport, curl, correction and dual-energy-free global Heun update.

Diagnostic instrumentation and the variant selector live in separate patches. Diagnostics read solved face and closed stage data without changing flux, ordering, state, default trajectory, or checkpoint data. Require an initial export equal to the original archive after normalizing the single thread-count header word. Require the baseline's stage prefix to match the archived trace and the diagnostic-on/off baseline traces and checkpoint payloads to match byte for byte. Require matching candidate prefixes across compared thread counts before changing allocation. Check face pair closure, positivity and original stage budgets before endpoint submission. The frozen table pins and 13 criteria apply exactly as archived.

Calibration is sequential within each node allocation, with one Rayon team and no nested math threads. Compare 32 and 48 threads where the queue permits, using actual solver step timing and peak memory. Job scripts save data provenance, binary and output hashes and the represented stop time. A stopped evolution leaves its raw failure evidence. Neither control requires a fresh complete baseline.

## Newton preflight

The exact archived 64³ cycle-zero cell words and eight Heun stage records
matched. With and without diagnostics, the baseline emitted byte-identical
scientific traces and checkpoint payloads. At 8³, all three cases closed
all 1,536 native shared exchanges at both stages. At 64³, the strongest
observed prefix budget error was `7.87e-14`, the strongest projection
residual was `1.47e-13`, and every measured GCL error was zero.

The first pressure-weight-one predictor made the same reconstructed jumps
as the original. Its 749,536 blended subsonic faces instead took HLLD, and
36,896 upwind faces retained that branch. For van Leer PLM, the three
magnetic jump RMS values and the stencil weight statistics match the original
at the same state, and the gas trace jump RMS values change. Each candidate
has byte-identical stage rows and checkpoint payloads at 32 and 48 threads.
Steady prefix steps at 32 threads had medians of 10.79 and 10.94 seconds,
respectively. Both candidates peaked below 8.7 GiB of process RSS. The original
solver path forecasts roughly 19 wall hours at this throughput. The later
optimized PR #98 runtime is a different executable. Slurm allocated 32 CPUs
and 20 GiB to job **1655** on `node-A` and **1656** on `node-B`.

The pinned original final checkpoint was replayed after rebinding its two
build fingerprints in a copy. Both checkpoint seals were checked and the
solver independently verified the carried derived-state witness. At the
original archived endpoint, 783,508 faces took the pressure blend, 2,918
took the upwind branch and six fell back to HLL. Two faces took the gas
reconstruction fallback. The archived replay and all prefix values are in
[preflight.json](preflight.json).

Neither preregistered induction rule held on the two archived states. At
`t=1` the raw and screened induction-rate RMS differences to the finite-volume
target were 0.35864 and 0.13162. The low-dissipation donor brought the latter to
0.1316173, a 0.0015% reduction. At `t=0` it slightly increased the screened
RMS difference. The screened residual was 17.4% and 36.7% of the raw residual
at the initial and final states, below the stronger-correction rule's 50%
cutoff. No conditional evolution was submitted.
