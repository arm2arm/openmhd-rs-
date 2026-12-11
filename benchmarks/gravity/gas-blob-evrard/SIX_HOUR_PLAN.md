# Indexed Evrard six-hour execution plan

Execution registration `gas-blob-evrard-indexed-six-hour-v1`, frozen on 2026-12-11 UTC after owner approval on Orca item 18 (e410/e411). The pilot envelope is below the job duration already demonstrated on the site. Site deadline confirmation is still required for the conditional long case. [Machine-readable limits](six-hour.json)

## Frozen scientific scope

Use the original 100 sites, periodic PM gravity, thermodynamics, and unchanged geometry, positivity, motion, and conservation thresholds in [registration.json](registration.json) and [FREEZE.md](FREEZE.md). Keep the original variable macro-step calculation, 0.025 output spacing, rounded endpoint times, level-8 dyadic clock, topology certificate and positive physical witness checks. The only selected implementation variant is the exact indexed endpoint clipper inside the certified event branch, as exercised by the [matched first-event replay](EVENT_PROFILE.md). The retained replay uses the same 749 witnesses, 259 knots and all 258 matching physical microsteps through the archived t=0.075 frame. Preserve the smooth branch and its rejection path, kick order, face solver, ledger, and long-case profile, bounce and shock diagnostics.

Keep the original runtime decision as failed. The indexed run took 248.403 s through t=0.075, already exceeding the original 180 s ceiling for a completed t=0.2 pilot. The corresponding lower bound on the original linear t=3 estimate is 3,726 s, above the 2,700 s projection gate. The original pilot also failed to reach t=0.2 under its 900 s deadline. The new registration changes only the execution budget for the indexed cases. [Original 16-thread pilot verdict](evidence/20261211/pilot-team16/verdict.json) · [Indexed replay verdict](evidence/20261211/event-profile-verdict.json)

## Six-hour allowance and decision

Budget 21,600 seconds of aggregate REANA job wall time across one build and up to two serial science jobs. The science jobs request the replay allocation of 16 Rayon threads and 8 GiB each. This is a wall-time plan. Six CPU-hours at a continuously busy 16-thread allocation would allow only 1,350 seconds of execution. If approval instead specifies six hours of elapsed calendar time including queueing, start that clock at the first submission, account for queue and collection time, and reduce the later envelope or leave the phase unsubmitted when the remaining time is insufficient.

| Phase | Kubernetes deadline envelope | In-process simulation limit |
| --- | ---: | ---: |
| One source preparation and one immutable build/preflight | 900 s combined, split 240 + 660 | Existing build and preflight commands |
| Indexed pilot, t=0 → 0.2 | 2,400 s | 2,280 s |
| Conditional indexed long case, t=0 → 3 | 18,000 s | At most 17,880 s |
| Collection and budget reconciliation reserve | 300 s | |
| Total | 21,600 s | |

If the pilot completes, require every original scientific pilot check to pass and verify that its t≤0.075 cell, topology and budget records match the archived indexed replay. Let `P` be the measured pilot executor wall time including startup. Estimate the full cold replay at `15 × P` and allow 10% headroom for variation. Require `16.5 × P` to fit the long case's in-process allowance after reconciling actual consumption, any tighter site limit and the collection reserve. With the full 17,880 s allowance this requires `P ≤ 1,083.636 s`. Treat the estimate as a scheduling condition. Later topology complexity and smaller steps during collapse can exceed it. Use the hard limits for each phase, preserve output on a timeout or guard rejection, and keep the remaining budget uncommitted if a prerequisite fails.

The pilot ceiling leaves headroom relative to the measured first indexed event and the native observed schedule. The audited estimate uses the actual indexed 248.403 s through t=0.075, then 38.502 s of measured native smooth steps through t=0.1364411552. Substituting one measured indexed event cost (175.067 s) for each of the second and third native event windows gives 637.039 s through their estimated third-window endpoint at t≈0.147809. The native run entered that third window and stopped before accepting it. The working forecast uses seven further macros to the existing 0.15, 0.175 and 0.2 snapshots, with 6.505 s per smooth macro and 175.067 s for an event. Their count and composition are unmeasured.

| Additional event macros among the seven | Pilot estimate | Full cold-replay estimate | With 10% headroom |
| ---: | ---: | ---: | ---: |
| 0 | 683 s | 10,239 s | 11,263 s |
| 1 | 851 s | 12,767 s | 14,044 s |
| 2 | 1,020 s | 15,295 s | 16,825 s |
| 3 | 1,188 s | 17,824 s | 19,606 s |

Recompute the launch decision from the measured complete pilot rather than selecting a scenario to qualify the long run. [Native macro sequence](evidence/20261211/pilot-team16/timing.json) · [Indexed event timings](evidence/20261211/event-profile-verdict.json)

## Backend limits and restart choice

Upstream REANA 0.9.4 forwards the integer `kubernetes_job_timeout` in a serial step, validates it against the deployment's `REANA_KUBERNETES_JOBS_MAX_USER_TIMEOUT_LIMIT`, and puts it in the pod template's `activeDeadlineSeconds`. The shipped Helm defaults are seven days when the step omits a deadline and 14 days for the maximum user override. Production values and admission policy can differ. The archived workspace workflow establishes that this site ran a single check job for 3,078 s. It does not establish an 18,000 s site maximum or guarantee five-hour pod residency. Confirm the effective site override and any shorter namespace or queue limit for the proposed 18,000 s job before committing the long slot. Also confirm available CPU capacity for the 16-thread replay allocation. The upstream 0.9.4 serial path forwards memory and the deadline, while the repository documents the deployed CPU request/limit forwarding limitation. The prior 16-thread receipt establishes the Rayon team and 8 GiB memory cgroup on the measured run. [Serial engine source](https://github.com/reanahub/reana-workflow-engine-serial/blob/0.9.4/reana_workflow_engine_serial/tasks.py#L99-L120) · [Timeout schema](https://github.com/reanahub/reana-job-controller/blob/0.9.4/reana_job_controller/schemas.py#L59-L104) · [Pod deadline](https://github.com/reanahub/reana-job-controller/blob/0.9.4/reana_job_controller/kubernetes_job_manager.py#L342-L347) · [Helm defaults](https://github.com/reanahub/reana/blob/0.9.4/helm/reana/templates/reana-workflow-controller.yaml#L139-L142) · [Archived workspace receipt](evidence/20261211/profile-checks/workspace-checks.json) · [REANA deployment notes](../../../docs/REANA.md#freeze-and-submit-the-current-source) · [Indexed replay receipt](evidence/20261211/profile-indexed/run.json)

The existing archive has analysis snapshots through t=0.125 and a log of an accepted macro at t=0.1364411552. The executable emits neither a native checkpoint nor a driver restart record. There is also no validated t=0.2 state yet. The solver checkpoint API seals the executable fingerprint, cell integrals and lift, prescribed generator velocity, auxiliary origin, conservation target and a derived-state witness. Exact restart for this driver additionally needs the full gravity/source budget, counters, frame index, acceleration or proven bitwise recomputation, and diagnostic history. A checkpoint emitted after the second kick at a completed output boundary would still need an uninterrupted-versus-resumed comparison across an indexed event. The current plan therefore starts the t=3 case at the original initial state, charges the full replay to its envelope, and checks its prefix through t=0.2 against the accepted new pilot before advancing beyond it. If the site only permits shorter jobs, an exact checkpoint/resume comparison on the same rebuilt executable is a prerequisite for a segmented plan. [Benchmark driver](../../../crates/cosmology/examples/gas-blob-evrard.rs) · [Native checkpoint codec](../../../crates/mhd-vector-pot/src/moving3/checkpoint.rs)

## Execution commands

The retained indexed ELF, SHA-256 `722a1c12ba0cc12fb1804da883be6b678437c9ad75f41ecce671c97bfd9a5d70`, stops at t=0.075 in its `profile-indexed` entry point. The new explicitly named indexed pilot and long modes need one source build. Both use that same executable, the initial-state preflight and immutable receipts. The long driver pauses after its t=0.2 snapshot until the wrapper has compared its replayed prefix against the independently accepted pilot.

```sh
packet=benchmarks/gravity/gas-blob-evrard
dir=/tmp/openmhd-evrard-six-hour-20261211
stem=gas-blob-evrard-six-hour-20261211
python3 "$packet/reana.py" "$dir" "$stem" six-hour-build
python3 "$packet/reana.py" "$dir" "$stem" pilot-indexed-six-hour --resources "$packet/team16.json"
python3 "$packet/check.py" "$dir/pilot-indexed-six-hour/outputs/stdout.txt"
# Set site_limit to the site-confirmed maximum pod deadline in seconds.
python3 "$packet/reana.py" "$dir" "$stem" long-indexed-six-hour --resources "$packet/team16.json" --site-job-limit "$site_limit"
```

Leave the long job unsubmitted if the site deadline, pilot scientific result, indexed reference prefix, matched binary, or measured runtime criterion fails. The original commands retain their existing defaults and performance gate. [Reference build receipt](evidence/20261211/profile-build/build.json) · [REANA launcher](reana.py)
