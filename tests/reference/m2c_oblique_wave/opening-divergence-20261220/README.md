# B01 opening field accuracy and the divergence of a sampled wave

20 December 2026 UTC · [Protocol](../../../../benchmarks/m2/alfven/OPENING_DIVERGENCE.md) · [Measurements](diagnosis.json) · [Replay](../../../../benchmarks/m2/alfven/opening_divergence.py)

**On these 8³ cubes, no magnetic field can retain both the compact
method’s 12.93% error and the earlier projected method’s arithmetic-face
divergence.** Matching the earlier RMS requires at least 14.85% error.
Matching or improving on the compact accuracy requires an RMS of at
least 0.0292 in field units per box length.
The measured compact RMS is 0.08726. The bound leaves room to improve it.

## What happens at time zero

The original B01 trajectory uses the sampled centroid potential. The
[four-width quadratic curl](../split-symbol-20261215/README.md) nearly
erases its oblique mode on the initial Cartesian cells. Its derivative
has 0.4544% of the continuum magnitude and points 176.40° from the wave
vector. The 69.26% magnetic error therefore precedes both time stepping
and shear. The [projected](../split-projection-20261215/README.md) and
[compact](../compact-split-20261215/README.md) comparisons each apply
two screened corrections to the potential. The latter shortens the
curl support from four cell widths to 2.5.

Magnetic L1 is the volume mean of the Euclidean vector error
divided by the wave amplitude 0.1. The target $T$ is the analytic
cell-average field. Each divergence column gives the RMS over cells.
The difference columns give $\|D(B)-D(T)\|_2$ with the same operator
applied separately to each field.

| 8³ field | Magnetic L1 | Centered | Centered difference | Limited | Limited difference |
| --- | ---: | ---: | ---: | ---: | ---: |
| Analytic averages | 0 | 0.225183 | 0 | 0.242577 | 0 |
| Original | 69.2567% | 0.00169240 | 0.226875 | 0.00189492 | 0.244468 |
| Projected | 68.8079% | 0.00002046 | 0.225203 | 0.00002182 | 0.242598 |
| Compact | 12.9292% | 0.0872616 | 0.137930 | 0.0834979 | 0.195404 |

The projected field has tiny raw divergence because it contains almost
none of the wave. The compact field reproduces more of the wave and
moves **both** diagnostics closer to their values on the analytic cell
averages. The signed differences and analytic responses partly cancel.
The JSON records twice their mean product, which completes the squared
RMS identity. The raw diagnostics and all physical gates still apply.

## Why this limits every field on the grid

On these cubes the linear least-squares trace and the arithmetic mean
of adjacent cells at each face both give the centered derivative.
Its Fourier vector has components $q_j=N\sin(2\pi k_j/N)$. For the
registered $k=(1,2,3)$ it is oblique to $k$, so even the exact cell
averages have nonzero centered divergence $DT$. The third operator
limits each field component against all six neighbours before averaging
the two face reconstructions. The replay evaluates this limiter in
real space. The following bound applies to the two centered operators.

Use the unit RMS scalar $\phi=DT/\|DT\|_2$. With periodic boundaries,
the adjoint $D^*$ is the negative centered gradient. For any field $B$,
Cauchy–Schwarz and summation by parts give

$$
\|DT\|_2-\|DB\|_2
\le \langle D^*\phi,T-B\rangle
\le \max_i |(D^*\phi)_i|\,\|T-B\|_1 .
$$

At 8³ the maximum is 15.15773. The table uses the projected RMS as
the upper bound on $\|DB\|_2$ at each resolution. This is a comparison
between two archived methods. It introduces no new acceptance limit.

| Grid | Projected centered RMS | Compact centered RMS | Lower bound on L1 at projected RMS | Compact L1 |
| --- | ---: | ---: | ---: | ---: |
| 8³ | 0.00002046 | 0.087262 | 14.8546% | 12.9292% |
| 16³ | 0.045907 | 0.074253 | 1.9282% | 1.1944% |
| 32³ | 0.022179 | 0.026043 | 0.19494% | 0.15526% |
| 64³ | 0.006856 | 0.007172 | 0.01454% | 0.02505% |

**Only the 8³ opening has native replay here.** Finer rows use the
same Cartesian symbol. Each of the $N$ sampled phases occurs $N^2$
times. The bound excludes the combined result through 32³. At 64³
the replay constructs a field with the projected RMS and normalized
magnetic L2 of 0.02055%, which also bounds its L1 from above. It
subtracts a multiple of $D^*\phi$ from $T$, using
$DD^*\phi=|q|^2\phi$. That field need not be representable by the
shared-face curl. No conclusion extends to deformed cells or evolved
wave convergence.

## Reproduction and scope

The original pilots use a periodic unit cube, prescribed generator
shear, both waves, three frames, binary64 ideal MHD with γ = 5/3 and
permeability one. The replay verifies both pilot summary digests and
all 24 raw stream digests. Six projected streams repeat. For the 12,288
opening records, signed discrepancies were below 2.89e−15 for the linear
fit, 4.45e−15 for the arithmetic mean and 7.38e−14 for the limited
faces. The [native writer](../../../../crates/mhd-vector-pot/examples/m2c-alfven.rs)
uses that column order. The original projected comparison's Markdown
table transposed the face labels. The corrected table retains the
original measurements.

Run the portable checks from the repository root. They regenerate the
predictions, compare both archived summaries and exercise damaged rows
without needing the cluster files.

~~~sh
d=benchmarks/m2/alfven
python3 -B "$d/test_opening_divergence.py" -v
~~~

For the signed comparison use the original pilot directories, each
containing one `stdout.raw` per method, wave and frame. The pilot guides
above include commands for regenerating each set.

~~~sh
python3.12 -B "$d/opening_divergence.py" "$PROJECTED_PILOT" "$COMPACT_PILOT" diagnosis.json
~~~

Slurm job 7146 ran the signed replay at `60110a8301` on nnew001. A later
archive test stopped because the staging bundle omitted the W36 catalog.
Job 7152 included the original catalog at `830ae4aa79` and passed all
29 split-initialization checks on Python 3.12.16 and 3.9.25. With one
CPU and 2 GiB allocated, the replays took 1.20 and 1.21 s and peaked
at 50,940 and 48,064 KiB RSS. Python 3.12 reproduced the archived JSON
byte for byte. Across interpreters the largest numeric difference
was below 3.56e−15. No solver configuration or historical decision changed.
