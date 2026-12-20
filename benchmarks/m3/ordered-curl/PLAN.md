# Ordered reconstruction on the magnetic owner cut

20 December 2026 UTC · [M3](../../../docs/ROADMAP.md) · [preceding MPI control](../trajectory-halo/README.md)

For a quadratic shared-face curl, the old rank-local evaluation already fits each endpoint once per call. It evaluates a face twice when both cells belong to the same rank. Use the verified incident surface moments in their canonical order when the requested cells are exactly the owner-column targets. Compute independent jets and fluxes with the current Rayon team. Accumulate fluxes in face order, with the original opposite signs. Skip self-pairs and keep distinct periodic images. Other subsets retain the cell-by-cell path.

Only the map from retained fits to jet and output positions and the ordered endpoint IDs survive between calls on one immutable operator. Record its additional heap bytes. Refit all values after a change of state. The ordered batches have at most 256 jets and 1,024 fluxes. A rank boundary still requires a local evaluation on each side.

## Checks specified before running

1. Run formatting, strict Clippy, workspace and MPI preflights on REANA. Compare the bits of all three components with the dense curl and the previous incidence loop. Cover a single periodic cell, repeated images, an empty rank, irregular 4³ and regular 8³ meshes, irregular subsets, signed zeros, reordered rows, changed potentials and two workers. Reject missing slots, truncated data and nonfinite samples. Require a successful retry and the exact count of distinct non-self face ordinals and fit centres.
2. After both preflights pass, repeat the eleven coupled [trajectory-halo cases](../trajectory-halo/case.py) with their established resources, restart prefixes and failure stops. Check every tick and checkpoint against serial within the build. Compare the physical data across builds to 7ddb26ba78, including the two restart layouts at 8³. Retain the four-rank rollback test. No physical tolerance or acceptance criterion changes.
3. Separately time the two implementations with the same release binary on 8³, for all 512 cells and every eighth cell in ID order. Use one and two Rayon workers, one untimed call per path, then eight rounds with alternating order and eight reconstructions per sample. Report the individual durations, median paired relative change, face counts, number of fitted centres and retained map bytes. Keep any regressions. These are warm operator times on one allocation. They exclude geometry construction, MPI, and the remaining MHD stages.

```sh
OPENMHD_MEASURE_OWNER_CURL=1 cargo test --release --locked -p mhd-vector-pot \
  exact_owner_curl_crosses_jet_and_face_batches -- --nocapture --test-threads=1
```
