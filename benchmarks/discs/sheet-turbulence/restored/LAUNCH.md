# Restored 512² sheet reruns

On 30 December 2026 UTC, both independent [preflights](preflight.json)
passed. At Ωt = 0.25, γ = 2 took 64 steps and γ = 5/3 took 60.
Both halved twice. Every non-wall-clock value matched its restored
comparison prefix. Separate downloads of the full checkpoint including
the timestep and hold counter matched the recorded SHA-256 in each case.

All five full histories started at zero with seed 1. The target is
Ωt = 600 and the measurement window is 200–600.

| γ | Ωτ | REANA workflow | Started UTC |
|---|---:|---|---|
| 2 | 10 | sh30restore1-full-2-10-512-1.1 | 01:12:40 |
| 2 | 20 | sh30restore1-full-2-20-512-1.1 | 01:13:17 |
| 2 | 50 | sh30restore1-full-2-50-512-1.1 | 01:12:45 |
| 5/3 | 20 | sh30restore1-full-53-20-512-1.1 | 01:12:47 |
| 5/3 | 50 | sh30restore1-full-53-50-512-1.1 | 01:12:42 |

The simultaneous submissions created all five workflows at 01:12:23.
For γ = 2 and Ωτ = 20 the connection dropped during the solver
upload. Verified created state and four other inputs plus the workflow
specification, uploaded only the absent file, verified sizes and
started that same workflow. The [live receipts](launch.json) show 16
visible CPUs and 16 GiB each. All five produced positive gas states
with zero magnetic diagnostics, matching step and halving counts and
no physical split in their first 4–6 rows by 01:16:22. This is launch
evidence. The full common histories and the averages remain pending.

## Reproduction and restart

Source f50cdcd3e, based on 1705bdaec, restores the unconditional
guard in crates/mhd-vector-pot/src/shearing.rs. The independent
decision example and the sheet example use identical sources to the
verified builds from the guard study. Keep the release ABI, Rust
toolchain and binary fixed for all restarts. To build for a new
campaign, use a locked Linux release with
`CARGO_PROFILE_RELEASE_LTO=off CARGO_PROFILE_RELEASE_CODEGEN_UNITS=16 cargo build --locked --release --target x86_64-unknown-linux-gnu -p mhd-vector-pot --example sheet-turbulence`.
Check the binary hash against the [plan](PLAN.md) before reuse. An
unmatched executable requires a fresh validation and new histories.

The per-job runner uses Python 3 and the two exact recorder dependencies
from the local audit branch. Retrieve the latter alongside run.py.

```sh
rev=4c17caf5593bb6c0559367007e308880701271fb
base=benchmarks/discs/matched-width
git show "$rev:$base/guard/checkpoints.py" > checkpoints.py
git show "$rev:$base/sheet.py" > sheet.py
```

On REANA only, use the pinned image and input digests in launch.json.
Each fresh workspace has the verified executable named solver.
Set RAYON_NUM_THREADS=16, OMP_NUM_THREADS=1, OPENBLAS_NUM_THREADS=1
and MKL_NUM_THREADS=1. Use one independent workflow per case with
16 CPUs and 16 GiB and caching off. Invoke
`python3 -B run.py pre CASE` for the two Ωτ = 20 cases and after
both pass use `python3 -B run.py full CASE` concurrently for the
five case names in launch.json. Save start.json, stdout as progress,
the inputs, checksums, and the entire run directory. The native
commands are in the receipts, with hours followed by threads.

A local monitor collects each terminal state and checks its entire
file including the four driver words and the history. Only a native,
verified STOPPED outcome below 600 with no failed replay or physical
check can continue. For the same case, use separate REANA workflows
for `python3 -B continue_case.py check CASE` then
`python3 -B continue_case.py next CASE`. Supply the previous progress,
run/restart.bin and run/history.tsv as parent, saved and rows.
Supply the zero-step output as probe for the continuation. Each
continuation appends to the exact previous table. Earlier maps stay
in the corresponding previous workflow. The monitor allows at most
seven segments per case and requires an available client host.
It stops on a failed check or an ambiguous submission. Session
shutdown may interrupt local monitoring. REANA jobs run remotely.

The local campaign directory is results/sheet-replay30 in the
isolated-sph-lloyd workspace. From that workspace,
`python3 -B results/sheet-replay30/progress.py` collects a fresh
read-only sample. The local service org.openmhd.sh30restore1 runs
`python3 -u -B results/sheet-replay30/follow.py`. This same command
resumes collection after an interruption with a single-instance lock.
The monitor records its activity in controller.log and controller.err.
For the archive comparison, use five.py from the audit commit above,
with the collected case directories as the first argument and the
pinned 533b933fe reference directories as --reference.
