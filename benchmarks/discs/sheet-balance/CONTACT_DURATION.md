# A quarter cooling time with the contact flux

The [short paired study](RESULTS.md#contact-resolving-low-order-flux)
passed all 16 windows with the contact flux and retained one failed
window with Rusanov. This new experiment asks whether the alternative
holds through the end of the first **five** time units on 32² cells.
It leaves the original default ladder stopped. It excludes later
durations, shocks as a general class, magnetic fields and saturation.

Use the [original time-window and endpoint protocol](PROTOCOL.md),
including every bound, analytical seed, thermodynamics, physical
transport, gravity, units and sampling cadence. Apply the
[contact rule](CONTACT.md) with 128 equal steps per Ω⁻¹, sampling
every eight steps. Keep all 65 previously measured rows through
Ωt = 4 as the comparison prefix, checking each value to 10⁻¹¹.
Check all five unit intervals, [0,2], [0,2.5], [2.5,5] and [0,5].
Stop on the first failure, including a stress residual magnitude
at least 10% of cooling, and retain every completed sample. On
success independently reconstruct pressure, Q, energies and stresses
from the 1,024 endpoint cells as before. Report the two halves and
the net stored energy contribution. A failed interval remains a
failure even if a longer window would pass.

Replay the earlier transport, instability and stress prerequisites
and the entire contact comparison before submitting the pair.
Use one locked Linux release after formatting and strict Clippy,
LTO off, 16 codegen units. On that binary rerun the six exact contact
controls and three stress tests separately on REANA. Then start two
independent concurrent REANA workflows, one per NAME (g2 or g53),
each with 1 CPU, 1 Rayon thread, 2 GiB and single-threaded BLAS
and OpenMP. Use the same allocations for the preflights.

    timeout 900 ./solver --contact-balance NAME 5

Archive the original command, process status and output at
`duration/NAME-5.txt` with receipts. Use
`python3 -B duration.py duration` to replay the outcome, including
any earlier stop. There is no automatic release of any later run.
