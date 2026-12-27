# A cooling-time comparison after review of the quarter-time pair

Both [quarter-time contact cases](RESULTS.md#quarter-cooling-time-with-the-contact-flux)
passed all nine windows and their independent endpoint reconstructions.
Their [signed storage terms](duration/summary.json) still account for
over 60% of the cooling over the full interval. In the last unit
interval they account for more than 70% in both cases. This motivates
testing whether the storage contribution decreases or the same
residual bound fails later. No default Rusanov run is released.

## Fixed plan

Use only the [32² contact setup](CONTACT_DURATION.md), 128 steps per
unit time, one sample every eight steps and the original 10% residual
and 0.1% cooling-law bounds. Use the same binary for the following
stages. Keep the 15 minute cap per job, one CPU, one Rayon thread,
2 GiB and single-threaded BLAS and OpenMP. All work runs on REANA.
Require the earlier [instability and transport](PROTOCOL.md) controls,
the nine [contact and stress controls](contact/provenance.json) and
the complete quarter-time review. Repeat the nine unit controls on
the new locked Linux build with strict Clippy, formatting, LTO off
and 16 codegen units. Recompute from the analytic seed every time.

1. Repeat the two 640-step runs. Require all 81 sampled rows,
   all nine printed windows and all 1,024 endpoint cells to match
   the earlier pair exactly. Checkpoints include binary digests,
   so compare their bytes only within this build.
2. Only if both repeats pass, run the 1,280-step pair to Ωt = 10.
   Compare all common data including the shorter checkpoint digests.
   Require all unit windows, earlier half and full intervals and
   the new [5,10] and [0,10] intervals. Reconstruct the endpoint.
3. Only if both half-time runs pass, apply the same procedure with
   2,560 steps to Ωt = 20, adding [10,20] and [0,20] and all further
   unit intervals. End the study at this first cooling time.

Use `timeout 900 ./solver --contact-balance NAME END` with g2 and
g53 as independent concurrent workflows in each released pair.
Archive outputs and receipts as `ladder/NAME-END.txt` and
`ladder/provenance.json`. Check with
`python3 -B duration.py ladder --through END` before proceeding.
Any failed sample or window stops that run and blocks later pairs.
Retain the original logs and verdicts. There is no saturation or
shock acceptance criterion in this small transient comparison.
