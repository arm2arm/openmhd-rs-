# Is the source traffic repeatable with a fixed binary?

30 December 2026. A post hoc diagnostic after the [threaded comparison](PROTOCOL.md).
The unchanged source-step word limit failed on all four layouts with
remote peers. The excess or deficit was entirely inside the gravity
refresh. The four-rank, one-thread repeat also differs from the parent.
Preserve the original verdict even if repeated controls vary.

Repeat each of the two one-thread, four-rank cases twice more in
independent REANA workflows. Use the exact same executable bytes for
each pair as in the original job, with identical arguments, launcher,
libraries, CPU request (4), memory (8 GiB), timeout (900 s) and thread
counts. Require identical non-timing files, bins, input hashes and
balanced traffic as before. Report the full source-step and gravity
refresh payloads separately for each run. Check whether each binary
by itself gives multiple payload sizes. Check whether the remainder
outside the refresh stays fixed. Do not select a preferred repetition.
