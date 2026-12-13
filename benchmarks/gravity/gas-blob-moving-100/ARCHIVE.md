# Historical 100-cell moving gas benchmark

The original [pressure-blend](evidence/20261211/verdict.json) and
[HLLD](evidence/20261211-hlld/verdict.json) runs failed the density gate at
half a free-fall time. The later [one-free-fall-time HLLD extension](ONE_TFF.md)
passed its own 32 checks. The first two verdicts stand. The experiment
used a fixed cell count and cannot establish convergence of adaptive collapse.

## Recover the historical solver

The [source patch](historical-crates.patch) contains the five Rust file
changes relative to the merge of #106. It includes a research flux option
and checkpoint handling that predate the current topology and timestep work.
Apply it only to the matching base in a separate checkout. From this
archive's repository root, use a fresh destination directory.

```sh
packet=benchmarks/gravity/gas-blob-moving-100
git worktree add --detach ../cloud-replay 4b28fa13ce6e40949d78d58c4911cbbcb298ae51
git -C ../cloud-replay apply --check "$PWD/$packet/historical-crates.patch"
git -C ../cloud-replay apply "$PWD/$packet/historical-crates.patch"
cp -R "$packet" "../cloud-replay/$packet"
```

Applying the patch reproduced all five changed files byte for byte from the
local research snapshot `cef1e942`. That identifier labels the original
snapshot and need not be available on the remote. The patch SHA-256 is
`c5c6e7af770512c4b42638c1abf6201a9f9e7ac35f125fe47c35701edc6bf792`.

The registrations, scientific outputs, reducers and verdicts are preserved.
The public workflow and log copies use anonymized service identifiers,
paths and image names. See the [archive checksum notes](../../../docs/archive/2026-12-13/README.md).
The historical workflow instructions describe the original runs. Restoring
the source does not submit a workflow.
