# Moving face routes and magnetic sample requests

[Comparison plan](PLAN.md) · [Earlier motion measurements](../motion-indices/README.md) · [Reproduction script](verify_faces.py)

## One solve for each moving face

The assigned rank for a flux solve can differ from both adjacent cell owners. The direct sparse MPI path counts jobs for each lower-ID cell, computes their starting positions along the space-filling curve and visits the faces again in canonical order. This preserves the cut through a busy cell's jobs. The [route](../../../crates/mhd-parallel/src/halo/faces.rs) stores local work, local deliveries and one send or receive list per peer. A periodic self-face or two cells on one rank receive a single copy. Both incidences keep their original conservative signs.

Before solving, all ranks compare signatures covering every ordered triple of producer and endpoint ranks, including faces remote to the rank. The producer then solves with the rank's Rayon team. A common error check precedes the payload exchange. In the four-rank fault fixture, reversing just the endpoint ranks on one process forced rejection before a solve. A failed remote producer reported its global ordinal to all ranks, including two idle ranks. The original delivery succeeded on retry.

| Cells | MPI × workers | Previous minimum bytes | Local capacity bytes | Minimum reduction |
| --- | --- | ---: | ---: | ---: |
| 4³ | 4 × 2 | 17,184 | 6,848 | 60.15% |
| 8³ | 4 × 2 | 129,952 | 32,064 | 75.33% |
| 8³ | 8 × 1 | 129,952 | 19,488 | 85.00% |

The columns compare maximum per-rank storage over the 14 continuation ticks on 64-bit REANA workers. The old lower bound counts one 8-byte owner and one 24-byte receiver vector header for each global face. Receiver ordinals, clone costs and temporary buffers are excluded. The new measurement counts the actual allocated capacity of ordinal lists and both arrays of peer headers. Each record describes the last face transfer at that tick. The measurements exclude solver state, geometry, communication buffers and allocator overhead. The reductions apply only to these lists.

## Grouping the magnetic requests

The validated first-ring graph records which neighbours made up each original quadratic fit. A rank needs the centre and the real cells within that centre's accepted radius. Each bit in a word represents a requesting rank. Insert depth-three requests, advance them one edge, then add depth-two requests and advance both for two more edges. Delaying each union until the end of the round prevents a request from travelling too far. Keep the centre and add the potential and cleaning scalar for any extra gas rows. The [planner](../../../crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict/potential.rs) merges duplicate requests for transfer only. The physical fit still includes each periodic image, displacement and coefficient in order. Other stencil types keep explicit sample enumeration.

| Receiver labels | Explicit µs | Grouped µs | Median paired change |
| ---: | ---: | ---: | ---: |
| 4 | 1294.67 | 87.10 | -93.29% |
| 8 | 1288.38 | 112.99 | -91.21% |
| 96 | 2983.51 | 458.59 | -84.62% |

These are time medians per plan in microseconds on a single REANA worker. Both implementations used the same compressed, checked keys from an 8³ periodic grid with permuted identifiers. The synthetic receiver of ordinal i is i modulo the label count. Expand these targets by one ring and check the receiver lists exactly before timing. Each round measures 32 plan constructions and drops per method. Alternate which runs first across eight rounds. The final column is the median of the eight relative changes computed within rounds. The 96 labels span two words on one process. The test excludes MPI, gas reconstruction, numerical fits and the mesh advance. A single allocation gives no estimate of variation across machines.

## Coupled checks

Each revision has two serial controls, two two-rank prefixes, six continuations and one four-rank fault workflow. The irregular 4³ and 8³ Lloyd runs use mixed timesteps, the same periodic 3D geometry and the [clock comparison](../clock-caps/PLAN.md) physics. Both settings of the timestep vote and both revisions matched their corresponding serial histories and final checkpoint bytes. The two prefixes per revision leave 32 and 128 pending cells. The replay compares per-rank routes, motion indices and face assignments to the preceding build. The clock audit checks the registered physical diagnostics and compares the native final files within each build. No acceptance threshold changed.

* [Face delivery](https://github.com/arm2arm/openmhd-rs-/commit/b402cec3569513d52847e48a362574cd00e20eb0) uses [these eleven REANA workflows](../../../tests/reference/m3_peer_faces/b402cec356/mpich.zip).
* [Grouped magnetic requests](https://github.com/arm2arm/openmhd-rs-/commit/ac2f709bef49e94a3f7ceacfa247522416360cdb) use [these eleven workflows](../../../tests/reference/m3_peer_faces/ac2f709bef/mpich.zip) and [the paired timing samples](../../../tests/reference/m3_peer_faces/ac2f709bef/magnetic.json).

Eight independent [four-rank transport checks](../../../tests/reference/m3_peer_faces/ac2f709bef/controls.json) exercised both the full and sparse MPI paths. They verified delivery including an idle producer, a mismatched plan, an invalid rank and two competing producer errors. The test requires the smaller global ordinal in the error message. The two builds passed formatting, strict Clippy and the workspace and MPI library tests. The grouped build passed 1,093 active workspace tests. Ten release-scale tests were skipped.

The workflow records count completed cases once. Requests that failed before a job started were resubmitted with unchanged inputs. A pending 4³ control had no job or log when its replacement was submitted. The face-only archive uses the replacement after checking its input manifest against the original. For the grouped MPI build and the sparse routing control, the controller still displayed a queued request after the worker had finished. Worker completion, output files, digests and case identity were checked independently.

The accepted geometry catalogue, cell ownership and gas receiver graph still require global data. The direct peer path scans the global face endpoints. Completing M3 also requires the remaining distributed stages and a fresh inter-node scaling measurement.

## Reproduce the checks

Run the following commands at the repository root with Python 3.11 or newer. The archive checks use only the standard library.

```sh
python3 -B benchmarks/m3/peer-faces/verify_faces.py
python3 -B benchmarks/m3/peer-faces/test_faces.py -v
```

For the optional single-process timing sample use the grouped revision and the same test profile as the REANA build. There is no timing threshold.

```sh
OPENMHD_MEASURE_MAGNETIC_PLAN=1 RAYON_NUM_THREADS=1 OMP_NUM_THREADS=1 \
    OPENBLAS_NUM_THREADS=1 CARGO_PROFILE_TEST_OPT_LEVEL=1 CARGO_PROFILE_TEST_DEBUG=0 \
    CARGO_PROFILE_TEST_OVERFLOW_CHECKS=true CARGO_PROFILE_TEST_DEBUG_ASSERTIONS=true \
    cargo test --locked --lib -p mhd-vector-pot corner_halo_matches_dense_curl_and_omits_distant_samples \
    -- --nocapture --test-threads=1
```
