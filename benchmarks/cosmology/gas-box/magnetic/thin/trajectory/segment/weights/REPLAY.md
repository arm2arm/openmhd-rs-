# Reproducing the two-stencil audit

Use the files here together with the existing ../substeps.txt.
The local checks used Python 3.9.6 and NumPy 2.0.2 with single-threaded
linear algebra. No new snapshots, geometry construction, solver build
or evolution are needed.

```sh
export OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 OMP_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3 -B -W error compare.py
python3 -B -W error predict.py | cmp - held-out.json
```

[compare.py](compare.py) checks [comparison.json](comparison.json)
and [weights.txt](weights.txt) byte for byte. [predict.py](predict.py)
prints [held-out.json](held-out.json). These exact comparisons target
the recording environment. Linear algebra backends can differ in low
digits. To inspect differences elsewhere, run compare.py with --write
only on a disposable copy. The independent moment, saved vector and
decomposition checks still apply at the registered 1e-10 local scale.

## Inputs

[sample.json](sample.json) contains the three SHA-256 digests, width,
step, code-unit mean z field, two saved near vectors in seed units,
and only the rows in the two step 130 stencils. Each row gives the
wrapped centroid x, y, z, volume and three components of A divided by
the stored mean. TARGET indices are zero based. The saved ordered
stencil lists and reference vectors come from the earlier segment.
The smallest archive sufficient to extract this subset is the three
8168 files a-0.1250.bin, a-0.1250.field and b-0.1250.bin. To check
the extraction with those original files in DATA, run

```sh
python3 -B state.py "$DATA" | cmp - sample.json
```

[state.py](state.py) checks the three digests against the pre-existing
[8168 manifest](../../../local-trace.json), state binding, header,
field checksum and cell count. The archive was read as existing data
only. Gas records have 16 little-endian doubles after a six-double
header. Centroid and volume are at offsets 12 through 15 in each row.
The carryA07 mean starts at byte 112, A at byte 152. The comoving field
file contains three doubles per row in h gauss, divided by 1e-14.
The initial peak identity and ring checks run again when using the
compact extract. Exact source conventions are in the serial revision
2b2b74b8087cd685b87c49c2ffe336d149a3d725, under crates/galaxy-sim in
examples/cosmic-box.rs, src/gas/divided.rs, src/magnetic/carried.rs
and src/magnetic/resolution.rs.

## Numerical checks

For each multiplier w and dimensionless polynomial matrix P, form
Q R = diag(w) P. Rows 1 through 3 of R⁻¹ Qᵀ diag(w) are h times the
gradient weights. The W and N coefficient columns in weights.txt divide
them by h to give inverse Mpc/h. gap_x, gap_y and gap_z are individual
contributions in seeds after subtracting the common unweighted
quadratic. along_gap is their signed projection. The control file
reports the smallest absolute QR diagonal and design singular-value
ratio. The independent least-squares SVD and QR weights differ by
at most 1.36e-14 in Frobenius norm. Constant and quadratic reproduction
errors are below 6e-16. The near field agrees with the saved vectors
within 1.04e-14 seeds. The wide vector at 15822 and the wide peak
magnitude at 6761 also pass. The original trace carries no full
wide vector at 6761.

For the held-out check, the first local NumPy matrix products emitted
floating-point warnings despite finite output. Explicit index
contractions replaced the affected products. The retained finite
prediction and response checks and the rerun with warnings promoted
to errors passed. The two evaluations differed by less than 1e-15
in any printed metric. The largest condition number across the held-out
systems was 42.21 or less. Neither the primary rule nor the prediction
model changed. The error bars of a physical field estimate cannot be
deduced from these deterministic consistency checks.
