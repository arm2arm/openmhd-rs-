# Does changing the partition change the K08 measurement?

1 January 2027, after the [original comparison](PROTOCOL.md).
The [true serial](evidence/serial/carbon-16-4-1.json) and
[three-rank](evidence/serial/carbon-16-4-3.json) cases passed their
individual budgets but **failed exact agreement** in the radiation
totals. The cooled energies were 231309.4969320405 and 231309.4969320391.
The corresponding scaled transfers were −14600.99150358601 and
−14600.991503585923. All other reported values agreed, including
the gas state summaries, temperatures, rates and sink measurements.
The original comparison stopped there. Its [failure](evidence/serial/receipts.json)
and the serial accumulation order stand.

The serial source adds each cell transfer to an f64 running sum.
The divided source in `cosmic/stars/sum.rs` adds exact binary64
contributions as integers before rounding the combined value.
The loss also enters the scaled transfer. Changing both the
accumulation method and the partition obscures a test of rank count.

## Isolating the rank count

Use a separate comparison with the divided solver on **every**
rank count, including one. Retain the same physics, grids, inputs,
resources, checks, absolute and relative limits, and exact comparison
of every reported value. Require the new one- and three-process
16³ carbon results with four intervals to match each other and the
original three-process measurement exactly, including both transfers.
Only then run the remaining 14 independent jobs from the original
design with divided ownership throughout. Keep all four one-versus-three
comparisons exact. This isolates process count. Even complete success
here leaves the original serial versus divided result failed.
