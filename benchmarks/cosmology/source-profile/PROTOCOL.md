# Rank scaling controls for the active cosmological source box

Registered on 30 December 2026 after `0f694c885`. Measure the cost
of the rank-owned thermal source driver in a single REANA job per
case. The system reports one available processor in prior jobs. This
is a communication and memory study. It cannot establish multi-node
efficiency or set a speedup target.

## Measurement

Measure the peer operations issued by the calling thread only.
Each operation counts once at the peer API, including empty exchanges.
Count 64-bit words delivered to **other** ranks and accepted from them
for variable messages, length exchanges, broadcasts and gathers.
Account for a broadcast once per recipient even when MPI uses a tree.
Count one local input per reduction word separately. Exclude self
copies, protocol headers and all transport overhead. The resulting
counts describe application payload. They do not measure wire traffic.

Record local elapsed wall time and time inside peer operations
including waiting. Phases contain their children. Never sum
overlapping phases to infer a total. Use the maximum of individual
rank times and the largest Linux process high-water resident set.
Report any missing memory samples explicitly. No extra inter-rank
communication is allowed for profiling. Save all rank records.

## Checks fixed before execution

1. Test known message counts, sizes and reductions on one and three
   local peers. Cover empty messages, nested scopes and restoration on
   failure. One independent REANA job per Rust control, one CPU and
   3 GiB. Keep every solver default unchanged.
2. Repeat the [driver run](../particle-blocks/PROTOCOL.md#public-driver-inputs-fixed-before-mpi-dispatch)
   without profiling on three ranks with the same physical arguments.
   Require exact gas, dark, stellar, birth and sink results, the old
   source tolerance 10⁻¹¹ and matching joint clock reports.
3. Run the same 16³ gas and 16³ dark box from a = 0.01 to 0.010101
   with the profile on one, two, three, four and eight MPI ranks.
   Include the seed, stellar births, active accretion and thermal
   feedback. Require identical per-ID physical digests, birth and
   sink histories, and opening clock decisions across layouts with
   the same 10⁻¹¹ source limits. Compare the three-rank result with
   the unprofiled run, requiring identical checkpoint bytes and
   source, hole and birth files. Also restart the archived two-rank
   seed on three ranks under the profiler. Keep the same physical
   limits and verify the continuation input.
4. Require a complete rank set for each phase being compared. Require
   global sent and received words to agree in each of these phases,
   zero remote transfers at one rank and positive traffic at multiple
   ranks. Require nonnegative timings and counts. Check two accepted
   source intervals on direct paths, one on the restart and matching
   save counts. Report the profile even if a limit fails.

After preflight submit all independent runs concurrently on REANA.
Use the same MPI executable and MPICH package with a 900 second bound,
one CPU per rank, 8 GiB per case and one thread per library. Each rank
count has a separate workflow. Report exact commands and input digests.
A change of the partition may change the order of sums. Preserve any
failures, including the original thresholds.
