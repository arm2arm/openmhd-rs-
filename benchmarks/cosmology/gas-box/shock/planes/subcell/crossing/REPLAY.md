# Replay the two-crossing audit

The [protocol](PROTOCOL.md) was registered at `b9f2b1c55`. The inputs are
the [six Mach-two histories](../../../../../coupled-box/material/collision/strain/velocity/RESULTS.md)
also used for the [earlier observation](../REPLAY.md). Their
[original receipts](../../../../../coupled-box/material/collision/strain/velocity/rows/provenance.json)
identify the binary, workflow IDs and compressed and raw hashes. The six
files were available already. For a fresh replay restore the files from
[raw-cosmology-strain-velocity.tar](../../../../../../RAW_OUTPUTS.md)
with a remote extraction step and supply the folder with `--archives`.

## Workflows

The [build](rows/build.json) in the [build workflow](rows/build-workflow.json) uses the source revision, Rust tools,
resource readings and SHA-256 digests in that receipt. The
[temporary Rust test](window.rs) is appended to the collision module
only in the worker's temporary checkout. It reconstructs the original
grid and total energy from the registered initial conditions. It then
restores the measured positions, velocities and heat at the start of
the window and calls the existing `Grid::advance` on each original
time step. Its output has the original STEP, FRAME and CELL formats.
The production module is unchanged.

* [Algebra controls](rows/controls.json) include the previous four
  controls plus the sharp trajectory, velocity translations and fallback
  checks. They run independently of the observer build.
* [Rust tests](rows/methods.json) select the grid, impulse and boost
  checks individually from that release executable.
* [Window replays](rows/cases.json) each read and verify one complete
  old archive, run one restart, verify its overlap and balances, and
  measure both sides. The observer never receives a modified pressure.
  The stepwise material records and full frames remain in the six
  REANA workspaces as `trace.json.gz` and `observed.txt.gz`. The
  receipts record their digests. The summaries in this folder retain
  all phase bins, each failure reason and each side separately.
* The [decision](rows/decision.json) checks its source summaries against
  the receipts, then scores every side and every interval. A successful
  workflow may report `advance = false` in [the verdict](rows/verdict.json).

## Commands

From the repository root, stage only raw build inputs and existing
archives locally. Every generated directory containing `reana.yaml`
is one independent REANA workflow. Run each with
`reana-client run -w UNIQUE-NAME -o CACHE=off` in that directory.
Submit ready siblings concurrently. Use four CPUs, 16 GiB and at most
four Cargo workers for the build. Each other job requests one CPU and
2 GiB and limits threading to one. The pinned image comes from
`reana/remote.py`.

```sh
u=benchmarks/cosmology/gas-box/shock/planes/subcell/crossing
out=results/crossing-replay
python3 -B "$u/prepare.py" "$out/build"
python3 -B "$u/jobs.py" controls "$out/controls"

# Run build and controls. Collect build.json, build.log and unit.gz in $out/bin.
python3 -B "$u/jobs.py" methods "$out/methods" --binary "$out/bin"

# Require seven successful algebra controls and three exact Rust test results.
python3 -B "$u/jobs.py" cases "$out/cases" --binary "$out/bin"

# Collect each summary.json as $out/records/TAG.json under its case tag.
mkdir -p "$out/records"
cp "$u/rows/controls.json" "$u/rows/methods.json" "$u/rows/cases.json" "$out/records/"
python3 -B "$u/jobs.py" decision "$out/decision" --records "$out/records"
```

Check each child receipt against the command and output hashes and
require a successful return before staging its dependents. The decision
above checks identical replay against the archived receipts. Keep fresh
receipts separately. For a direct replay of just the published decision
use the committed rows with the default `--records` location.

The initial boost-test upload returned a 400 response for `unit.gz`.
The workflow still had status `created`. Uploading that one file again
and starting the same workflow succeeded. For the larger concurrent
case wave the same compressed executable is transferred in 2 MB pieces.
The worker checks both its joined and uncompressed SHA-256 values.

Both full input-transfer attempts for the six case workflows exceeded
the local client's 250 s command timeout. All six workflows remained
in the created state. Recovery used `reana-client ls --json -w NAME.1`
to compare filenames and byte counts with the staged inputs and
`reana-client upload -w NAME.1 FILE...` to retry incomplete files in
groups of at most three. Each verified inventory was released with
`reana-client start -w NAME.1 -o CACHE=off`. The workers independently
verify the complete input digests before any physics. The decision stage
uses a single uncompressed tar packet of summary records and scripts.
