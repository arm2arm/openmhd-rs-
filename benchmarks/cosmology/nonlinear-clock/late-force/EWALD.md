# Direct periodic acceleration at the late epoch

This independent reference uses the [archived Ewald sum](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/benchmarks/cosmology/ewald_force.py)
at `3dc41ea718` and the [pinned 64³ particle input](../LATE.md) at a = 1.
The archived algorithm has SHA-256
`ce2e7d5eea480da951fa16dfcb59592ec832f007a9376dc95158c492d51b1806`.
Check the snapshot SHA-256 before parsing, its sorted IDs and the
equality of peculiar and canonical velocities. Target zero-based rows
19 + 4021 j for j = 0,…,63. Use every source.

## Direct sum

Use binary64, box length L = 100 Mpc/h, masses in 10¹⁰ solar masses/h
and G = 43.0187083681447. Divide positions by L and masses by total
mass M. The code reports physical accelerations at a = 1 in
(km/s)²/(Mpc/h), multiplying the normalized sum by G M/L².

For dimensionless split A = 4 or 6 sum all 27 image vectors about
each nearest periodic separation d = x_target − x_source, excluding
the singular self term. With r = |d|, z = A r the contribution is

    −w d [erfc(z) + 2z exp(−z²)/√π] / r³.

The nearest image alone can lie inside the compact spline radius
h = 2.8 × 0.01 Mpc/h. For u = r L/h < 1 replace the bracket by
F(u) − P(3/2,z²), where P is the regularized lower incomplete gamma
function. This subtracts the enclosed Gaussian from the enclosed spline
mass directly. Integrating the spherical shell density gives

    F(u) = u³ [32/3 − (192/5)u² + 32u³]                       for u < 1/2
         = u³ [64/3 − 48u + (192/5)u² − (32/3)u³] − 1/15    otherwise.

The correction vanishes outside h. Count every directed non-self
target–source pair within h and reject coincident distinct particles
at a target. Minimum distances are nearest-image, self-excluded.

For k = 2π n use the lexicographically positive half of the integer
cube with maximum component magnitude 9 or 13 respectively. Omit
the mean. Add the paired ±k acceleration

    −8π k exp[−|k|²/(4A²)] Im[exp(i k·x_target) Σ w exp(−i k·x)] / |k|².

Factor the three source exponentials by axis. In blocks of 4,096
sources multiply the transposed weighted xy phases by the z phases.
This evaluates the direct sum without a particle grid or FFT. The
[controls](test_ewald.py) compare against the original unfactored
wave-vector implementation at both splits and two block sizes. They
also cover pair signs, reciprocity, lattice balance, translation,
spline quadrature, the periodic seam and rejected inputs.

The [reader](ewald.py) keeps the original geometric bounds on both
omitted tails. For an image shell of index n ≥ 2, the minimum distance
is n−1/2 and the population is at most 25 n². Use the Gaussian upper
bound on erfc. For each reciprocal shell beyond the cube the bound is
50 n exp[−(π n/A)²]. The reported sum of tail bounds must be below
10⁻¹⁰ in units of G M/L². This bounds truncation only. Check agreement
between the two splits separately for floating-point sensitivity.

## REANA

Use Python 3.9 with NumPy and SciPy, one CPU, one BLAS thread, 4 GiB
and 900 s per measurement. Stage the two Python files together for
preflight. After it passes, run the two measurements in separate
workflows with the verified `initial.csv` in each working directory.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1
python3 -B -m unittest -v test_ewald
python3 -B ewald.py 4 > ewald-4.json
python3 -B ewald.py 6 > ewald-6.json
```

Each JSON record carries the actual particle ID, original position,
three acceleration components, minimum distance in Mpc/h and overlap
count. The enclosing record gives the snapshot digest, split, target
indices, normalization, tail bound, global minimum over these targets
and summed directed count. This measurement evaluates a single
snapshot and cannot establish convergence of a trajectory.
