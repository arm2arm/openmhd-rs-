# Owner storage of cell second moments

This candidate extends the irregular, topological moving-window solver with owner slopes and limited-linear face reconstruction. The complete owner-incidence builder remains available for comparison. The new path uses the same clipping, shared-face checks, flux job assignment and domain-volume review. Only the cell's volume-integrated central second moment J stays out of the published metric block. The independent face covariance still reaches each assigned Riemann producer.

## Availability and API change

A full mesh previously exposed J as a public array. The checked accessor replaces direct field access on all meshes.

```rust
let moment = cell.central_second_moment()?;
let covariance = moment.map(|row| row.map(|v| v / cell.volume));
```

J has dimensions of length to the fifth power. It is formed by the original integration and moves to the owner together with the closed fan. Off-owner access in this mode returns `GeometryError3::InvalidLocalIndex`. A full geometry supplies every J. A reconstruction that needs cell averages selects a full cell-moment publication even on the streamed face route. A complete checkpoint comparison fails if a required tensor is absent. Native checkpoint bytes do not contain this derived tensor.

## What to verify

1. Compare `build_streamed_owner_drift_periodic` and `build_local_moment_drift_periodic` with the same cut. Every surface, face covariance delivery, clip census, closure diagnostic and locally retained moment must agree. Require exactly one resident J per cell globally, including a cut with no cells on one rank. Verify both the incoming and outgoing byte difference from the original tensor encoder.
2. Run the existing owner-slope and cap-clock mixed-window controls. Compare all accepted steps, rollback and restart images with the serial reference, including the next opening.
3. On the MPI driver, collect `CELLMOMENT rank tick cells resident omitted`. Within each active tick, sum the resident count over the communicator. It must equal the global cell count. The final column measures bytes removed from the outgoing logical blocks before fan-out. Check it against a complete publication at the same layout. Every omitted integral has a one-byte symmetry flag and either six or nine binary64 words, including distinct signed zeros. Other message sizes can vary with partition and face geometry.
4. Measure peak resident memory, allocator costs and elapsed time on the same layout. The optional moment occupies one pointer in each cell record. A full mesh now also has a separately allocated tensor for each cell. The payload calculation alone gives no speed or memory verdict.

The common surface catalogue, generator coordinates, cell volumes and centroids are still present on each rank. Keep the M3 distributed-geometry item open pending the remaining work and two-node replay.
