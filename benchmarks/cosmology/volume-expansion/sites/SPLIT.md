# Separating deposition from force averaging

This is a secondary arithmetic check on the [registered site
comparison](PROTOCOL.md). It was specified during the runs on
27 December 2026 UTC. Keep the primary sampling decision unchanged.
Use only the archived trajectories and the fixed 30³ grid.

At each of the five distinct states per trajectory reconstruct
the cell limits from the neighbouring generators. Independently
reconstruct the normalized cloud-in-cell (CIC) weights W for the
volume integral and V for the tetrahedra. Use the same point rows
for the particles. Retained offsets and normalized weights come
from the initial cell. All rows use the current mass. Compute
both spectral accelerations f and h on the grid, using the
[compensated potential](../ASSIGNMENT.md) with the negative
spectral gradient. Zero only the differentiated component on
its Nyquist plane. The short forces are identical at a fixed state
and cancel in the acceleration difference.

For each owner resolve the difference Vh − Wf into

    deposition D = (V + W)(h − f)/2
    gathering  H = (V − W)(h + f)/2.

This is the average of both orders of changing the two operators.
Keep the cross term in the norm. Report each mass-weighted RMS
and the signed inner product of D with D + H divided by the squared
norm of D + H when nonzero. This fraction can leave [0,1] under
cancellation. H must vanish for particles. Reconstruct the measured
vector differences to 10⁻¹² absolute for every owner. Check the
direct and split sums separately. Include six passive choices and
one per live history. The primary reader checks the other three
shared kick states for exact repetition.

Use the analytic single-mode, Nyquist, mixed-stencil, mass-weight
and cell-fan controls before replay. Run each Python test method in
its own REANA workflow with one CPU, one thread and 1 GiB. Keep
the full reconstruction separate from any physical acceptance.

The [ten controls](split-controls/provenance.json) passed on REANA.
Stage fan.py for the six methods of Fan. For the four methods of
Split stage split.py, compare_sites.py, assignment.py and review.py
in the same directory as the test. The commands take the form

```sh
python3 -B test_fan.py Fan.test_NAME -v
python3 -B test_split.py Split.test_NAME -v
```

In the repository, with NumPy installed, reconstruct the fields
from the compressed outputs using

```sh
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3 -B split.py rows
```
