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
