# Runtime amendment for the four seeded prefixes

The owner authorized more time at 23:57 UTC, 29 December 2026.
This supersedes only the no-extension clause and runtime limits in
[the original protocol](PROTOCOL.md). Retain every original launch,
receipt and history, including incomplete ones. Stop at exactly the
same first differing quarter for each γ. All other settings, builds,
targets, controls and attribution rules stay fixed. No magnetic runs.

For each of the four original REANA workflows independently, wait
for terminal status. Verify receipts and collect the specific solver's
history.tsv and restart.bin. Never resume a completed prefix. A native
STOPPED message plus a matching sealed state and the four driver
words (step, halvings, next dt, hold count) permit continuation.
Check the checkpoint's version, checksum, gamma, time, size, grid,
solver fingerprint, counters and the uninterrupted history since
zero. Compare the history bytes against the original capture.

Use a separate REANA restart preflight per stopped case. The exact
executable must load a copy at its stored time, take zero steps,
report the same counters and leave both files byte identical. Allow
900 s for this check. Then continue from untouched copies for up to
6 hours of native runtime and 22500 s process time. Require exact
earlier bytes, increasing counters, contiguous quarter rows and the
registered terminal times. Repeat only for verified incomplete cases
if needed. Each preflight and continuation uses 48 CPUs, 48 Rayon
threads, 16 GiB, no MPI and single-threaded BLAS and OpenMP. All
workflows remain independent. Checkpoint reuse across builds and
in-place job changes are forbidden. If a valid checkpoint cannot
be obtained, document the failure before a separate fresh recovery
from the same input under these budgets. Never splice a fresh run.
