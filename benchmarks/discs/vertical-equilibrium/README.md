# How closely can we reproduce the vertical equilibrium in Figure 4?

We integrated the one-dimensional equations of Rendon Restrepo et al.
([2025, §§4.1–4.2](https://arxiv.org/pdf/2503.13136#page=7)) and evaluated
the approximate gas profile over the full range of their
[Figure 4](https://arxiv.org/pdf/2503.13136#page=9). The two numerical
integrators agree. Our direct reading of the printed equations gives
narrower layers in the self-gravitating cases and much larger errors in
the weak-gravity corner than the figure shows.

## Results

The first height is the numerical half-density point in units of $H_g$
for $\tilde\xi=1$ and both $Q^{3D}=0.05$. We measure about 0.2435 in
the preprint. The next columns compare our numerical solutions with
13 measurable circle crossings and our error maps with 69 colour
samples. Heights use absolute relative differences. Map differences
use absolute differences of base-ten logarithms (dex).

<!-- replay: python3 check.py -->
Calculation | First height | Median height difference | Largest | Median map difference | Largest
--- | ---: | ---: | ---: | ---: | ---:
printed | 0.15465 | 25.74% | 36.49% | 1.164 | 2.824
comparison | 0.24171 | 0.38% | 0.73% | 0.069 | 0.628

**The alternative is exploratory.** After seeing the mismatch we tried
scaling both Q values by $\sqrt{2\pi}$ and retaining the full Poisson
curvature in the model amplitude. The [two changes](COMPARISON.md)
together reproduce the measured widths closely. They leave differences
of up to a factor of about 4.25 in the error. The plotted points have
finite size and the colours are quantized. Agreement with them cannot
identify the authors' implementation. This comparison carries no
acceptance decision for the 3D disc solver.

### Equations as printed

![Printed equations, three rows of vertical profiles and error maps](printed.png)

### Exploratory change to the normalization

![Changed Q scale and curvature, with the same axes and colour limits](comparison.png)

Circles show the numerical solution and crosses the approximation.
The green and purple profiles coincide at $\tilde\xi=1$ by exchange
symmetry. The right panels use the error in Eq. 25, with division by the
number of samples outside the square root. They compare the approximation
with integration **within each calculation**. Red curves mark integer
levels in log error. Both versions use one colour scale extended at the
high end to show the full calculated range. The effective gas scale height
$H_g$ here includes turbulent support. Our 3D [dust boxes](../dust-layers/)
use the initial isothermal unit $H_0$.

## Reproduction

The [protocol](PROTOCOL.md) specifies the independent grids and equations.
Each variant ran on REANA with one preflight followed by separate jobs
for the three ratios. Preflight checks the Gaussian, the isothermal
sheet, exchange symmetry and agreement of DOP853 and RK45 on 15 cases.
Only the 15 checks use both integrators. The maps use DOP853. The first
variant used source `f1aebdfd`, the second `726e423b`.

To replay the table from the committed rows run `python3 check.py`
(standard library). To draw the panels run `python3 plot.py` with
NumPy and Matplotlib. The solver also needs SciPy. Each command below
prints one file in the corresponding subdirectory of `rows/`. Substitute
`comparison` for `printed` to run the second calculation.

```sh
python3 solve.py preflight printed
python3 solve.py 1 printed
python3 solve.py 10 printed
python3 solve.py 100 printed
```

To repeat the marker measurements run `python3 read_figure.py PAPER.pdf`
with PyMuPDF, NumPy and SciPy on the PDF with the registered hash.
The script fits the positions of unobscured open circles near half
density, then compares colour patches at fixed map coordinates with
the figure's own colour bar. It excludes unreadable and clipped samples.
The resulting [marker list](rows/markers.txt) contains only measurements.
Grid indices start at zero, gas first. The replay linearly interpolates
our numerical heights between the two adjacent samples.
