# What sustains the magnetic error on the moving 8³ wave?

20 December 2026 UTC. Register before reading numerical results. Use the
original W1 opening and W108 final snapshots for both waves and all three
frames from `6fcbb950`. Retain the [physical reference](../ERROR_HISTORY.md),
the [interrupted W95 attempt](../../../../tests/reference/m2c_oblique_wave/b01-gauge-w96-20261220/README.md#restart-after-w94)
and all previous decisions. The W108 endpoints cover 84.375% of a period.

## Identity and controls

1. Replay the [gauge chain](../../../../scripts/check_b01_extension.py) and
   [physical histories](../wave_errors.py). Check each source review and
   full native stream against the accepted SHA-256. Check the W108 payload
   against its separate checkpoint snapshot digest. W1 starts at time zero
   and has no predecessor. Verify clocks, gas totals, positive density and
   pressure, cell volumes, both physical errors and all raw divergence RMS.
2. On each saved polygon mesh replay the four-width shared curl $C$ with
   the existing [independent SVD assembly](../cleaning/screen.py). Check
   opposite face ownership, constant cancellation, weighted mean and
   $r=B-(G+CA)$ in every cell with the existing 2e−12 screen tolerance.
   Reapply the [three divergence operators](../../advection/divergence_attribution.py)
   including the full component limiter. Check all signed native values.
   Use the 2e−11 endpoint replay tolerance and the registered 1e−9 magnetic
   mean and 1e−10 gas limits. These are replay checks only.
3. First test an unequal-volume synthetic wave with known amplitude,
   rotation and residual, signed cancellations, nonzero interference,
   corrupted input and the original quadratic curl controls. Stop the
   dependent work on any failure. Run on Slurm, one CPU and 2 GiB per
   independent case, with at most five CPUs in use.

## Two decompositions of the same error

Here $G$ is the constant guide field, $T$ the analytic moving-cell average
of the magnetic field and $A_*$ the analytic **point** potential at that
cell's centroid. Use exported references already checked against independent
integrals. Form $s=G+CA_*-T$ on the actual mesh and $p=C(A-A_*)$ with
the same operator. Then $e=B-T=s+p+r$. Report the volume-weighted L1
norms divided by 0.1 and the signed projections of each term on $e/|e|$
(zero at zero error). Also check the normalized squared RMS budget,
including $2\langle s,p\rangle$ and the residual terms. Store the
per-cell reconstruction residual. Replacing the evolved potential by
its reference at one instant isolates the spatial response conditional
on the measured geometry. It cannot infer an alternative time history.

Independently fit the original [helical convention](../diagnose_harmonic.py)
$z(v)=v\cdot E_2+i\,v\cdot E_1$ by volume-weighted complex least squares.
Use $B-G$ against $T-G$, the replay with $A_*$ against the same target,
and $A$ against $A_*$. Also compare the potentials after removing each
volume mean to expose any constant offset. For fitted $c=g\exp(i\theta)$
normalize squared RMS by the reference transverse energy. Resolve it into
$(g-1)^2$, $2g(1-\cos\theta)$, orthogonal transverse residual and axial
residual. Report the principal phase only for nonzero gain. Locate the
wave on each cell with its own moving reference. Do not equate phase
of a nearly absent mode with a measured propagation speed.

No fitted target enters a solver. Keep the two decompositions separate.
There is no new evolution, parameter search, adoption or resolution ladder.

## Observer correction after the first stop

Job 7600 at `21336149` stopped on the limited-face replay check before
reporting a decomposition. Observer-only job 7611 isolated the error
to the W108 standing rest snapshot. Of 512 cells, 38 exceeded the
unchanged 2e−11 bound. The maximum difference was 5.06561e−10.
Both linear diagnostics and all three opening checks were within
5.72e−15. The thinnest positive face had area 1.08e−34. A tiny area
can have negligible direct flux but its face centroid can still set
the component limiter for an entire cell.

For the divergence observer, rebuild fan weights from the
[certified dyadic geometry](../cleaning/certified_fans.py) for every
face with area at most $\sqrt{\epsilon}\,V_{left}^{2/3}$, where
$\epsilon$ is binary64 machine epsilon. At this scale an absolute area
error of order $\epsilon V_{left}^{2/3}$ costs half the relative digits.
Job 7614 tested this rule on the failed observer alone. It recovered
63 sliver fans, moved one centroid by 2.26922e−6 and reduced the
maximum signed difference to 8.682e−15. Keep the uncorrected observer
as a sensitivity control. Recheck all six paths from the original
hash-bound snapshots, including the same magnetic reconstruction and
all original thresholds. Do not remove any face or alter the solver.
