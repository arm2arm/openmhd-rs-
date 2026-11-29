# F01 · Prescribed-flow evolution

The Rust solver advances the periodic O02 vector potential for one unit of time under the constant physical velocity $(1,1/2,-1/4)$. The initial condition, harmonic background and sampling convention are in the [analytic reference](README.md). The prescribed advective gauge has $\phi=0$ and the reference frame is the physical flow. Each step accumulates the separate spatially uniform $K$ increment. Gas pressure, velocity and density have no dynamical degrees of freedom in F01.

## Numerical update

At a stage, let $b_i=\dot c_i-v$, with $c_i$ the actual volume centroid. For each component of $a$, the shared production S6 operator reconstructs the upwind potential on each face using the quadratic fit's gradient and its smooth-extrema limiter. It contracts the face least-squares gradient with $b_i$ and adds $(v-V_{\rm ref})\times B_0$. Heun evaluates these rates at the old geometry and again on the predicted endpoint values with the new geometry. The accepted point values supply the periodic shared-face Stokes curl. Its output is the volume-average magnetic field. Both the predictor and accepted fields enter the measured maximum mean error.

The transport time limit comes from the absolute derivative coefficients, including the first sample's baseline contribution, with the production factor 0.3. A steady chart uses equal steps bounded by 0.95 of that limit and lands exactly at time 1. For deformation the next proposal uses 0.90 of the last bound. The driver checks both endpoint bounds before advancing and can return a smaller bound with the old state intact. The saved trajectory includes the times, actual native responses, geometry hashes, and every rejected proposal.

## Geometries and measurements

The [machine-readable campaign](campaign.json) defines 72 physical configurations. They cross three resolutions (8³, 16³, 32³), both registered means, and three motions on each of the four original O02 families. The three noncubic families use SHA-256 jitter seeds 20261122, 2026112701 and 2026112702. The other family is Cartesian. The previous static curl study also measured three separate mix64 jitter families.

- On the fixed mesh, all three components transport across stationary cells.
- Rigid comoving cells have constant relative polygon metrics, including when their lifted centroids cross the unit-box boundaries. The driver evolves in the translating chart and reports the final lifted centroids, reduced potential, harmonic offset, and initial and final discrete magnetic fields.
- For deformation the generator speeds are the registered M02 periodic shears $0.05(\sin(2\pi y_0),\sin(2\pi z_0),\sin(2\pi x_0))$, held on the original generators. Every proposed endpoint has a fresh tessellation. The centroid velocities use the affine normal face speed and the polygon covariance term from equations S3–S4. The maximum difference between the centroid and generator velocities is recorded.

For the deformed clouds the initial covering radius is at most $0.65\sqrt{3}/N$. At time $t$ the upper and lower distance factors of the generator map are $1\pm0.1\pi t$. Thus every incident neighbour at time 1 originated within $4.32/N$ of the owner. An original coordinate index separation of five costs at least $4.7/N$ before the shear, including the original jitter. Four periodic ghost layers cover the candidate neighbour set. The archived generators stay in their original owner's lifted chart throughout the calculation.

The stored measurements include normalized vector magnetic L1, dimensional L1, centroid potential L1, the dimensional RMS of all three divergence estimators, the harmonic offset and mean drift at both Heun stages. The initial and final signed means are also summed independently with compensated arithmetic. Rigid cases compare the evolved discrete values to their own initial discrete values. The cell-average reference is evaluated on the final actual geometry, after the native endpoint has been written.

The [registered gates](../../../docs/galaxy/MESH_3D_SPEC.md) require fixed and deforming L1 order of at least 1.8 over the three levels, finest normalized error at most 0.1, rigid discrete A and B drift at most $10^{-10}$, and normalized mean drift at most $10^{-9}$. The dimensional divergence RMS is checked for strict decrease at both refinements for each independent operator. The reducer retains the three individual verdicts. Original numerical failures, including roundoff-scale observations, remain in the result. Each physical case declares two CPU threads, 8 GiB and two hours on REANA.

The native build and focused controls can run while M02's topology and physical face-exchange validation is in progress. Release of the physical F01 matrix follows the registered M02 prerequisite. The native driver accepts **steady**, **end TIME**, and **finish** over standard input, and reads the next complete metric and centroid-rate epoch from **epoch.bin** on each **end** request. [Evolution code](../../../crates/mhd-vector-pot/src/moving3/kinematic.rs) · [REANA driver](../../../reana/m2c_one_box.py).

The REANA build of revision `c3ff2b0` passed formatting, strict Clippy, locked release compilation and test discovery with Rust 1.85.1. Its 862,712-byte Linux x86-64 executable is available with the original workflow records. The build used 224 files from the committed source. The index gives all four command returns and log hashes, the compressed and uncompressed executable hashes, and the build workflow ID. [Build index](../../../tests/reference/m2c_one_box_transport/c3ff2b0b26/build-index.json) · [Executable and original build records](../../../tests/reference/m2c_one_box_transport/c3ff2b0b26/one-box-build.tar.gz)

The [three-resolution reducer](reduce_evolution.py) reads `n8`, `n16` and `n32` from a single motion, mesh and background. Each directory holds its original terminal and service records and the four case outputs. It recomputes the errors from the per-cell arrays, checks the complete step history and reports strict decrease for each divergence operator separately. The [Fourier calibration](../../../reana/m2c_one_box_reference_check.py) compares the production integration against independently bounded component values for both Voronoi shapes at four times.

## Prepare the one-box workflows

From the repository root, stage the Fourier and compact-field inputs in separate new directories.

~~~sh
python3 scripts/prepare_m2c_transport.py F01 results/f01-one-box-inputs
python3 scripts/prepare_m2c_transport.py F02 results/f02-one-box-inputs
~~~

F01 yields 72 REANA workflows and F02 yields 144. To prepare a single case, add `--case f01-deforming-fresh-b-imposed-n32` or `--case f02-deforming-fresh-b-tube-z-n32` to the corresponding command. Each case has its own `reana.yaml`, named selection, input digests, and build and import workflow identities. The preparer reads the measured Linux executable and Python driver bytes from the repository's reference archives. Within a batch, immutable inputs shared by multiple cases are hard-linked. [Preparer](../../../scripts/prepare_m2c_transport.py) · [Driver source and controls](../../../tests/reference/m2c_compact_fields/3b5f79f30a/index.json)

The commands write inputs on disk. Release F01 for physical execution after its moving-target design, static operators and M02 geometric-conservation and event-exchange checks pass. F02 also requires passing F01 transport and the accepted incremental/GCL design. Each ready crossing runs as a separate workflow. [Registered dependencies and numerical gates](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies)

### Measured workflow preparation

Eight independent REANA tests passed for the preparer at `9d76c81669`. Two further REANA jobs ran the public commands above. They prepared 24 Fourier and 48 compact-field resolution ladders, each with 8³, 16³ and 32³ cells. Running the same commands in the local checkout reproduced both plan files and all 3,168 per-case files byte for byte. The two jobs ended after input preparation. [Test results and workflow IDs](../../../tests/reference/m2c_transport_preparation/9d76c81669/index.json)

| Campaign | Prepared cases | REANA plan | Input files from REANA |
| --- | ---: | --- | --- |
| Fourier field (F01) | 72 | [Case names and hashes](../../../tests/reference/m2c_transport_preparation/9d76c81669/f01-plan.json) | [Fourier inputs](../../../tests/reference/m2c_transport_preparation/9d76c81669/f01-inputs.tar.gz) |
| Compact sphere and tubes (F02) | 144 | [Case names and hashes](../../../tests/reference/m2c_transport_preparation/9d76c81669/f02-plan.json) | [Compact-field inputs](../../../tests/reference/m2c_transport_preparation/9d76c81669/f02-inputs.tar.gz) |

Each input archive stores the common executable, driver modules, campaign and REANA specification under `shared/`. Each case directory supplies its own `selection.json` and `payload.json`. The preparation commands expand these into complete case directories. [Workflow receipts](../../../tests/reference/m2c_transport_preparation/9d76c81669/preparation-workflows.tar.gz)
