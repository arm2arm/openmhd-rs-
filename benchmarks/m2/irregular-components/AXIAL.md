# Is there a three-cap witness with a z-only potential trace?

## Protocol of 20 December 2026 UTC

The two original periodic potentials have $A_x=A_y=0$. A correction
of the form $F=(0,0,f)$ on each shared polygon gives zero z component
in $S_f n_f\times F$ identically. The [component audit](README.md)
showed that the earlier two-cap witnesses lost all four linear passes
when the x and y magnetic components were held fixed and the physical
z value was restored. Can a fresh, **z-only trace** meet all three
original 8³ cubic caps on the saved 16³ fields, preserving that
constant and the original physical L1 budget?

Use the [three-cap protocol](../irregular-nonlinear/PROTOCOL.md) and
its binary64 code units, signed flux and mean checks, reference
integration allowances, full native limiter, target, controls, solver
options and one zero start per family. No EOS or time integration
enters. Project each optimizer input and gradient onto the allowed
trace component. Require both excluded components to be zero in
every saved trace, and the original and delivered $B_z=0.4$ words
to be identical in all cells. Compare directional derivatives on
the restricted subspace and test false constant and altered trace
rejection before launching. Rebuild the field and the three RMS
values independently from the archived trace and the native output.

Stop after these two cases, including on failure. One unsuccessful
search cannot prove infeasibility. A successful construction would
still use the independently integrated field in the objective and
one scalar per face. It would establish neither a reconstruction
from cell potentials nor a change in the registered spatial verdict.
No tuning, additional resolution or change to a physical solver.

## Results

**Both fine-grid fields met all three fixed caps with the z component
unchanged.** The [recorded outputs](axial/audit.json) include one shared
scalar correction per face, the two inactive trace components, signed
budgets and all six unrounded differences. The numbers below give the
16³ constructed RMS followed by the unmodified cubic 8³ comparator.

| Potential | Cell fit / cap | Arithmetic / cap | Limited / cap | Relative magnetic L1 at 16³, cubic → constructed |
| --- | ---: | ---: | ---: | ---: |
| xy | 0.308704 / 0.332200 | 0.380288 / 0.380463 | 0.409112 / 0.412278 | 19.0954% → 19.0781% |
| xyz | 0.085755 / 0.092163 | 0.106787 / 0.106859 | 0.140763 / 0.155077 | 20.4265% → 20.4217% |

The smallest RMS margin was 0.00007224 for the xyz arithmetic face.
The physical L1 changes were −3.012e−5 and −2.253e−6, with respective
integration allowances below 4.81e−10 and 4.49e−10. The original and
delivered z arrays were byte-identical across all 4,096 cells of
each family. The maximum scaled signed paired-exchange error was
below 5.93e−20. The largest scaled discrepancy between the independently
re-limited and native responses on the delivered fields was below
7.47e−15.

This establishes that the local z error in the unrestricted witnesses
is avoidable on these two fixtures. It does **not** close the divergence
criterion. The 32,229 trace values per fixture depend on the analytic
target and on the coarse caps. There is no demonstrated rule for
computing them from 4,096 cell potentials, and no single method evaluated
across resolutions. Neither the existing cubic failures nor the
three-level order and finest accuracy criteria have changed.

## Evidence and replay

Protocol `2bdeb0ce` preceded [the calculation](axial.py) at `811a7b44`.
Job 7496 passed all 21 controls. Slurm array 7497 used one CPU and
4 GiB per case on nnewl2. The xy and xyz searches took 13 and 9
iterations. Case times including geometry and native measurements were
5.53 and 5.01 seconds with peak process RSS 142,396 and 136,252 KiB.
Job 7498 verified the [xy](axial/xy.tar.gz) and [xyz](axial/xyz.tar.gz)
traces and repeated the native observations. The offline replay produced
the same JSON. The three-component calculation remains the default
in its own benchmark. There is no solver option.

Use the [same environment](../irregular-nonlinear/README.md) with
Python 3.9.25, NumPy 1.26.4 and SciPy 1.11.3. From the repository root
on a compute node, use the following to verify the evidence without
another search.

```sh
set -eu
d="$PWD/benchmarks/m2"
j="$d/irregular-joint-trace"
l="$d/irregular-feasibility"
n="$d/irregular-nonlinear"
c="$d/irregular-components"
export PYTHONPATH="$PWD/reana:$j:$l:$n"
export OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1
for t in "$j/test_joint.py" "$j/test_review.py" "$l/test_feasibility.py" \
         "$n/test_nonlinear.py" "$c/test_audit.py" "$c/test_axial.py"
do
    python3 -B "$t" -v
done
python3 -B "$c/axial.py" --replay "$c/axial" > reproduced.json
cmp reproduced.json "$c/axial/audit.json"
```

Add `--program /absolute/path/to/m2c-curl-profiles` to the replay
command for fresh Rust observations. To regenerate after the checks,
use `python3 -B "$c/axial.py" --family "$family" --program "$program" > result.json`
in an empty directory for each family and retain `result.json`,
`traces.bin` and `witness-native.bin` together.
