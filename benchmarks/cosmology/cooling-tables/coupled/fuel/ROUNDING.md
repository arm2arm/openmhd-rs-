# Can the two budgets be reconstructed from identical cell losses?

Follow-up registered 1 January 2027 after the
[failed serial comparison](PARTITION.md). Use source `65f2ce733` in
a disposable copy. Insert a write of the scale factor, global cell
index and binary64 loss per gas cell before the existing addition.
Use separate files for each process. Keep all arithmetic, model
parameters and solver branches unchanged. Use the same REANA
build and job resources as in [the original protocol](PROTOCOL.md).

Run the original 16³ four-interval carbon test in independent
one- and three-process jobs. Require each to reproduce its original
report values exactly. Reassemble global cell order and require
4 × 4096 unique positive losses, including every index at each
of the four endpoints. Independently form the left-to-right f64
sum and the correctly rounded sum of exact rational numbers per
step. Reconstruct the scaled transfers at each endpoint and add
each history in time order. Require that **each** job predicts
both original budgets exactly, and that the ordered loss records
agree byte for byte across jobs. A passing result diagnoses this
case only. It cannot change the original verdict.

## Result

Both [one process](evidence/rounding/carbon-16-4-1.json) and
[three processes](evidence/rounding/carbon-16-4-3.json) reproduced
the original measurements. Their 16,384 ordered contributions have
the [same SHA-256 digest](evidence/rounding/receipts.json). Each stream
predicts both observed budgets exactly.

| End a | Contributions | Left-to-right f64 | Exact sum rounded once |
|---|---:|---:|---:|
| 0.2505 | 4,096 | 58852.087012050484 | 58852.08701204561 |
| 0.2510 | 4,096 | 58162.566825605296 | 58162.56682560941 |
| 0.2515 | 4,096 | 57482.65297984867 | 57482.652979844104 |
| 0.2520 | 4,096 | 56812.19011453603 | 56812.19011453999 |
| History | 16,384 | 231309.4969320405 | 231309.4969320391 |

[The reconstruction](rounding.py) converts each loss to its exact
rational representation before summing in the last column. Both
columns use f64 addition in time order across the four intervals.
Multiplication by −a² at each endpoint and summation in time order
also recovered the two original scaled transfers. The full difference
in this pair follows from the accumulation method alone.

The initial diagnostic build `om26-uv-d46cb32fb5-mpi.1.18` attempted
instrumentation before source extraction and stopped before compiling.
The corrected build `1.19` applied it once after extraction. Neither
the production solver nor the acceptance rule changed.
