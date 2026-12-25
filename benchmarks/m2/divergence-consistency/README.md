# How should M2 test divergence on irregular meshes?

**Require the error in each divergence diagnostic to fall at order 0.8 or
better, together with the existing magnetic accuracy test.** Keep reporting
raw divergence. This is a recommendation from a synthetic test. It changes
no threshold, verdict or default, and the strict M2 failures stand.

[Protocol, including the withdrawn first version](PROTOCOL.md) ·
[First run](v1.json) · [Second run](v2.json)

## Why falling raw divergence is the wrong question

The arithmetic-face diagnostic averages two cell samples and assumes the
result sits at the face centroid. On an irregular mesh it is displaced by a
fixed fraction of a cell. The resulting divergence error does not shrink.

<!-- replay: python3 tables.py exact -->

| Exact smooth field, seed 20261122 | 8³ | 16³ | 32³ | 64³ | Last order |
| --- | ---: | ---: | ---: | ---: | ---: |
| Arithmetic face | 2.359 | 1.802 | 1.609 | 1.561 | 0.04 |
| Cell fit | 1.546 | 0.803 | 0.402 | 0.202 | 1.00 |
| Affine face, no limiter | 1.015 | 0.383 | 0.174 | 0.086 | 1.02 |
| Limited face | 6.565 | 1.420 | 0.320 | 0.099 | 1.69 |

Values are volume-weighted RMS in field per length. Two more seeds agree,
and a second field on three new seeds gave arithmetic orders of 0.063 to
0.084. The magnetic input is exact, so no curl reconstruction can remove
this term. On these smooth fields the raw values still fall, slowly, toward
the constant. On the localized fields the exact response itself
[rises between 8³ and 16³](../quintic-stokes/README.md#the-six-comparisons).

Raw values can also be low because a field is wrong. The localized cubic xyz
field at 8³ has a 53% magnetic error and an arithmetic RMS of 0.107,
below the exact field's 0.202.

## The recommended test

Let D(B) be a diagnostic on the computed field and D(T) the same diagnostic
on exact samples of the same mesh. `paired-divergence-residual-v2` requires,
over three successive grids:

* the registered accuracy test, order at least 1.8 and at most 10% error;
* for all three operators, an RMS of D(B) − D(T) that falls at both
  refinements with order at least 0.8.

One derivative costs one order, so 0.8 follows from 1.8. Neither part is
enough alone. The table counts correct joint decisions on
three new seeds.

<!-- replay: python3 tables.py decisions -->

| Known field error | Should pass | Paired rule | Raw rule |
| --- | --- | --- | --- |
| Rough, second order | Yes | 3 of 3 | 3 of 3 |
| Amplitude recovering at second order | Yes | 3 of 3 | **0 of 3** |
| Rough, order 1.5 | No | 3 of 3 | 3 of 3 |
| Smooth, first order | No | 3 of 3 | 3 of 3 |
| Sparse spikes with second-order L1 | No | 3 of 3 | **1 of 3** |
| Decaying amplitude | No | 3 of 3 | 3 of 3 |

The accuracy part alone rejects the smooth first-order field. The
divergence part alone rejects the spikes.

The first version required only a decrease. It **failed** by accepting a
first-order error on all three seeds and was withdrawn.

## What this does and does not show

The [retained 16³–64³ ladders](../../../tests/reference/m2c_shared_face_localized/paired-divergence-residuals/extended/verification.json)
give paired orders of 0.816 to 0.915 for the shared-face cubic curl, whose
accuracy orders are 2.084 and 2.056. They would pass. Those numbers were
known when 0.8 was chosen, so they are not independent evidence. The
original 8³–32³ ladder still fails on accuracy as well as raw divergence.

**The Rust cubic curl passed on three new seeds** with the limits fixed in
advance. All six 16³–64³ ladders satisfy the joint rule
([measurements](rust_curl.json)). For the O02 field the three-grid
accuracy orders are 3.12 and the paired orders 1.97 to 2.01. For the oblique wave
they are 3.55 to 3.56 and 1.88 to 2.06. The raw strict rule passes on these
six smooth ladders too, so they do not separate the two rules. The
synthetic errors above do. The localized fields still need new seeds.

The test needs a known solution,
so it applies to waves and advection. Shocks and collapse need the existing
scaled divergence limits. It says nothing about time evolution yet.

The samples here are exact at cell centroids. The errors are synthetic. The
first run's reducer recorded `regular_second_order` as false because it
omitted the registered roundoff clause. The largest linear regular-grid
RMS was 1.3e−13.

## Replay

Slurm arrays 8002 and 8020 ran one thread per mesh with 14 GiB. Reductions
were 8003 and 8021. The Rust curl ran in array 8032, reduced by 8033. Protocols `42392457` and `692cd6bb` preceded them.

```sh
export PYTHONPATH="$PWD/reana:$PWD/benchmarks/m2/irregular-quartic:$PWD/benchmarks/m2/irregular-quartic-fields:$PWD/benchmarks/m2/alfven:$PWD/benchmarks/m2/quintic-stokes"
export OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
d=benchmarks/m2/divergence-consistency
python3 -B "$d/criterion.py" n16-2026122101.json --case 16 2026122101
python3 -B "$d/test_criterion.py" -v
```
