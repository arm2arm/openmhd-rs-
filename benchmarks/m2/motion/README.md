# Prescribed 3D motion and geometric conservation

M01 tests the motion of periodic and bounded Voronoi cells. The smooth part of M02 measures whether a deforming finite volume preserves a uniform magnetized fluid. These experiments use the registered $N=4,8$ grids in a unit cube, with one compute thread per REANA case. Time, mass, length and magnetic field are in ideal-MHD code units. [Registered motion and field gates](../../../docs/galaxy/MESH_3D_SPEC.md#9-prospective-reana-fixtures-gates-and-dependencies).

## M01 motion references

The published M01 campaign passed all 26 workflows. The 64- and 512-cell rigid translations conserved total volume exactly in the recorded outputs. The three successive refinements of each stationary-wall and periodic volume derivative gave order 2.00. Those results satisfy the prescribed-motion prerequisite for M02. The twenty additional M01 cases here retain per-owner measurements for unequal lattices and additional crossing times. [Original measurements and workflow archive](../../../docs/galaxy/DYNAMIC_TESSELLATION_3D.md#measured-results).

All twenty additional cases passed an independent replay of the original measurements. Four tracked complete rigid translations and sixteen measured periodic and bounded volume derivatives. The twelve adjacent refinement orders ranged from 1.999966 to 2.001559. [Workflow identities, input checksums and measurements](../../../tests/reference/m2_prescribed_motion/efb8606826-fb79daba86/m01/index.json) · [Independent replay and per-ladder orders](../../../tests/reference/m2_prescribed_motion/efb8606826-fb79daba86/m01/review.json)

Twenty independent cases cover rigid motion and instantaneous rates. For each resolution the rigid cases use the equally spaced lattice and an unequal Cartesian product. A generator on plane $j$ of axis $k$ starts at $(j+1/2+\delta_{kj})/N$. The regular lattice has $\delta=0$. The unequal product uses $\delta_{kj}=(((3j+k+1)\bmod 5)-2)/32$. Owners are numbered with $x$ varying fastest. The translation $(2,-1,1/2)$ is sampled at times $0,5/8,11/8,21/4$. Even its slowest component crosses more than two periods. The independent calculation checks every owner's winding and lifted centroid, each shared-face key, area, offset and oriented speed.

The remaining sixteen cases use the unequal product in a bounded or periodic cube. To separate a smooth derivative from a topology event, all generators on plane $j$ share its axial velocity $u_{kj}=\alpha_k\sin(2\pi x_{kj}(0))$, with $\alpha=(0.05,0.04,0.03)$. The motion is linear in time and ordered throughout the observation interval. Halfway planes between consecutive generators give the true cell limits. The outer faces of a bounded box are fixed. In the periodic box the seam uses the adjacent translated plane.

Let $l_k$ be a cell's width and $\dot l_k$ the difference of its two bounding face speeds. Its volume is the product of the three widths. Its centroid is the midpoint of each pair of limiting planes. For $h=1/256,1/512,1/1024,1/2048$, the native builder produces fresh geometries at $-h,0,+h$. The signed truncation error of the centered volume derivative is exactly $h^2\dot l_x\dot l_y\dot l_z$ in real arithmetic. The maximum derivative error is normalized by each cell's initial volume and unit reference time. Each successive halving must give order between 1.8 and 2.2, with finest error at most $10^{-7}$. The centroid path is linear on this family. Its measured velocity is compared directly to the analytic velocity. Rotating non-axis-aligned faces have separate measured controls. [Centroid-rate measurements](../../../docs/galaxy/M2C_CENTROID_RATES.md).

### Release tests in the Rust suite

The standard workspace run skips ten tagged M01 tests in
[dynamic_tessellation3.rs](../../../crates/moving-mesh/tests/dynamic_tessellation3.rs).
Run them separately from the repository root with

```sh
cargo test --locked --release -p moving-mesh --test dynamic_tessellation3 -- --ignored --nocapture
```

On 15 December 2026 the REANA workspace run on `508ca553` passed
954 tests and ignored these ten. Slurm build 3110 compiled the
same source with locked dependencies and Rust 1.85.1. Jobs 3111–3120
ran one exact selection each with one CPU and 4 GiB. [All ten
passed](../../../tests/reference/m2_prescribed_motion/release-508ca553/verification.json).
The file hashes cover the uncompressed test output.
The bounded and periodic 64-cell tests use time offsets 1/128,
1/256, 1/512 and 1/1024. The volume-rate errors fell by a factor
of four on every halving and reached 5.961e−8 or less. The rigid
64- and 512-cell translations matched the expected wrapped positions
and integer turns and reported zero total-volume error. These are
prescribed mesh-motion tests. Coupled field accuracy is a separate gate.

The [integer-bound comparison](../alfven/INTEGER_BOUNDS.md) on
`31370414` repeated all ten release cases in independent REANA workflows
with one CPU and 3 GiB each. The [measured values and workflow
identities](../../../tests/reference/m2_prescribed_motion/release-31370414/verification.json)
are accompanied by compressed output from each exact selection.
Every test line through the pass counts agreed with `508ca553`.
The two derivative series again gave order 2.00 on every refinement,
and both translations had zero volume closure error.

## M02 periodic shear

Six trajectories cover $4^3$ and $8^3$ cells with 10, 20 and 40 intervals through $t=0.1$. Each initially regular generator keeps its original velocity $0.05(\sin 2\pi y_0,\sin 2\pi z_0,\sin 2\pi x_0)$. The native uses the symmetrically rounded sine values of the cell-center planes. Endpoints are formed from the same original positions at $t_j=j/(10\,n_{\rm steps})$. Equal times on different ladders therefore select the same original trajectory. Every endpoint rebuilds the native periodic tessellation.

The original all-pairs build passed the per-case checks on all three 64-cell trajectories. On all three 512-cell trajectories it reached the predicate-operation limit during the first deformed rebuild. Each run retained its initial 65,669-byte measurement and returned exit 1. [Original outcomes and measurements](../../../tests/reference/m2_prescribed_motion/efb8606826-fb79daba86/original-shear/outcomes.json) · [Independent six-trajectory verdict](../../../tests/reference/m2_prescribed_motion/efb8606826-fb79daba86/m02/review.json).

The indexed candidate uses the periodic covering radius $R$ to enumerate possible neighbours. A generator image farther than $2R$ cannot cut the owner cell. The geometry builder retains equality, checks each clipped vertex against the radius and matches each face in both owner charts. The shear driver requests the cell and face geometry used by the volume and flux calculations. The registered trajectories, per-job resources and acceptance thresholds apply to this candidate.

The uniform gas has $\rho=p=1$, $\gamma=5/3$, $\boldsymbol v=(0.3,-0.2,0.4)$ and $\boldsymbol B=(0.2,0.1,-0.3)$. The Rust driver carries the integrals of mass, three momenta, total energy and three induction components through every step. It recovers the actual provisional pressure, density, velocity and magnetic field before the second Riemann evaluation. The production laboratory-frame pressure-weighted HLLD flux uses the full generator-average tangential velocity and the actual normal face speed. For this constant-state experiment the pressure weight uses the two face states. Both original owners receive the same physical exchange with opposite signs. The volume correction is applied by the production shared-sweep routine.

The binary output retains each endpoint volume, wrapped position, provisional and accepted integrals, and every canonical face/image on the union. Each face carries both endpoint areas, signed volume fluxes, eight physical fluxes and both raw sweep/correction pairs. The independent reducer scatters these records afresh, reconstructs all eight per-cell updates and checks the original periodic budgets. It measures $\left|\Delta V_i-\sum_f s_{if} S_f\right|/\max(V_i^0,V_i^1)$ before and after correction, and $|\delta S_f|$ divided by the smallest adjacent volume over both endpoints. Each halving must give order at least 2.8 for the raw Heun defect and Heun correction, and 1.8 for the Euler correction. The finest Heun correction must be at most $10^{-4}$. Corrected local volume residuals must stay below $10^{-12}$ and conservative state and budget errors below $10^{-10}$.

All six indexed shear trajectories reached $t=0.1$ and passed the independent per-cell replay. The 512-cell trajectories completed at all three step sizes. The table gives the smaller of the two measured refinement orders on each mesh. [Per-ladder measurements](../../../tests/reference/m2_prescribed_motion/8477d9f19c-fb79daba86/m02/review.json)

| Cells | Raw Heun volume defect | Heun sweep correction | Euler sweep correction |
| ---: | ---: | ---: | ---: |
| 64 | 2.9983 | 2.9979 | 1.9510 |
| 512 | 2.9994 | 2.9987 | 1.9514 |

Across the six runs, the largest corrected relative volume defect was $3.90\times10^{-14}$, the largest uniform-state error was $4.40\times10^{-14}$ and the largest gas or induction budget error was $1.86\times10^{-16}$. The largest normalized Heun correction on the finest step was $7.48\times10^{-11}$. The build, its 11 native controls, the six trajectories and the independent replay have separate REANA identities. [Workflow index and original measurement parts](../../../tests/reference/m2_prescribed_motion/8477d9f19c-fb79daba86/m02/index.json)

The registered periodic M02 prerequisite passed. In addition to the six smooth shear runs, 162 prescribed-exchange trajectories covered all 54 shifted and permuted 69-site paths at three time resolutions. Independent replays checked the actual stages and all 130 time bins on each run. On the finest steps the largest relative error bounds were 0.000120% for area exposure and 0.0350% for absolute centroid-rule mass exchange, against a 1% limit for each. The largest fixed-scale surface-flux error bound was $4.53\times10^{-15}$ against a $10^{-3}$ limit. Both refinement pairs decreased strictly on every path. The F01 and F02 experiments use that prerequisite to test field transport over a full box crossing. [Registered M02 results and workflow identities](../../../tests/reference/m2_prescribed_motion/20261129-m02.json) · [Transient-face comparisons and underresolved controls](../events/EXCHANGE.md)

## Executing and reading a case

The release example is named `m2-motion-gcl`. Its arguments select one case and a new binary output path.

~~~text
m2-motion-gcl rigid 4 product measurement.bin
m2-motion-gcl rates 8 bounded 2048 measurement.bin
m2-motion-gcl shear 8 40 measurement.bin
~~~

Real workflow downloads use the same binary format in gzip. The following command repeats the per-cell measurement with the [independent reader](evaluate.py).

~~~sh
python3 benchmarks/m2/motion/evaluate.py measurements.gz shear 8 40
~~~

Each M01 case requests one CPU, 4 GiB and ten minutes. Each M02 case requests one CPU, 4 GiB and fifteen minutes. The native child has 565 or 845 seconds respectively, leaving time to record partial output and the exit status. The original build, exact selector, input hashes, backend and raw measurement are retained with every workflow. [Release registry and temporal reduction](ladders.py) · [Rust entry point](../../../crates/mhd-vector-pot/examples/m2-motion-gcl.rs).
