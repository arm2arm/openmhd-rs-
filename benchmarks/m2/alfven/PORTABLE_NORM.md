# Cross-runtime norm experiment for moving 3D MHD

15 December 2026 UTC. Reference source
`1b0d2733ec5b81f881d4d03d7c879a5015585cd0` and trial based on
`5f0d6df7ba8851dfa121d7d585b7efa8e6dee111`. The two trees must have
identical Rust, dependency and manifest inputs before the experiment.
Keep the default solver and signed B01 campaigns unchanged.

## Observation

One identical native executable started from the same regular 8³
catalogue and ran one standing-wave step in both environments. Initial
cells, both polygon snapshots, volumes, endpoint gas and magnetic field
matched. Face exchanges, stage solve residuals and some potential and
cleaning values differed. Both endpoints together contained 1,024
cell volumes, with identical platform cbrt, sqrt, sin and cos samples
on those particular inputs. This test does not characterize those
functions on other arguments.

Reconstruct the endpoint generator separations with the recorded
periodic images and exact rational subtraction. Normalize each triple
by its largest absolute component. The two implementations of
`hypot(hypot(x, y), z)` saw the same 3,087 triples, input SHA-256
`eb1cc8eaae32352caecec53532d34e2421c877730dd5f5adac8f5998db15f105`.
Their first results differed on 84 faces and the final values differed
on 123. Of 104 unequal predicted areas, 72 had different sampled norms.
This is a diagnostic on the exported coordinates. The internal chart
also uses exact constructed planes. This overlap alone cannot establish
causation.

## Trial and stopping criteria

Use the already locked MIT-licensed `libm` 0.2.16 hypotenuse function
as an optional arithmetic path for 3D geometry and the ideal-gas
magnetosonic speed. Preserve the order of the two norms, scaling and
special cases. Keep the existing operating-system implementation by
default. Record the trial selection in the restart build identity.
Do not rewrite historical state witnesses or skip the bitwise checks.

1. Test the default and optional paths for small and large inputs,
   signed zero and the analytic fast mode, including all existing
   geometry and core checks. Use Rust 1.85.1, the release profile
   and the same locked configuration on the native build host.
2. Run the exact same trial executable on both systems with four
   CPU threads, no nested BLAS parallelism, binary64 and the periodic
   unit cube, γ = 5/3. Use B01 catalogue SHA-256
   `f31243c3888da60ca66d3b401da2bedde8a444bd6b4cab7d0c1cdf1068e4ffc3`.
   Use the command below for each standing and travelling wave at
   boost indices 0 and 2. Require the complete raw outputs to match
   byte for byte per case, including the face ledger, both stages and
   the final snapshot. Report changes relative to the old executable
   separately. Stop promotion at any disagreement.
3. Only if step 2 passes, use an independent fresh checkpoint to test
   cross-system continuation. The trial does not qualify older
   checkpoints or authorize changes to an ongoing trajectory.

```sh
cargo build --locked --release -p mhd-vector-pot --example m2c-alfven \
    --features rounded-unit-periodic-chart,portable-norm
./m2c-alfven metric-event-split-resolved-limiters-step "$wave" catalog.txt 4 128 8 "$boost"
```

## First result and follow-up

The norm-only trial `ec1d9217c16924d22144b6d2594388970e9c04b3`
used the same executable on both systems. Three complete streams
matched. In the unboosted travelling case the only differences were
four analytic reference values across three final cells. Three were
reference momentum components with maximum absolute difference below
2.712 × 10⁻²⁰. One was a reference potential component differing by
one binary64 step. All evolved state and face ledger words matched.
The complete-output criterion failed, so this build did not advance
to the checkpoint comparison.

Repeat all four cases with `rounded-unit-periodic-chart,portable-wave`.
The additional opt-in feature selects the same pinned library for
the sine and cosine of a periodic phase, both at the cell centroid
and in the Fourier integral. It includes `portable-norm`. Retain
the same phases, coefficients, tetrahedron quadrature and initial
conditions. Check constant phases, negative turns, periodic offsets
and the existing independent oblique-wave tests. Keep the identical
complete-output criterion and every original result. A new successful
run qualifies only this arithmetic configuration for the subsequent
checkpoint test.

## Fresh continuation protocol

Register before the second four-way comparison. Proceed only after
all four complete streams agree. Use the same binary for every
operation. Select the previously discrepant unboosted travelling
wave and the fastest translated standing wave. Generate a fresh W1
checkpoint on nnewl2 for each. Require an exact rebuild including
the source and executable fields, the stored derived-state witness
and the envelope. Keep both W1 checkpoints separate from the
production history. Use each original W1 file, byte for byte,
as the parent for W2 on nnewl2 and REANA. Require an exact rebuild
before resuming and at the end of W2 on each host. Compare the
whole W2 stream by byte count and SHA-256, including every exchange,
and compare the sealed terminal files directly. Stop at W2 on success
or at the first discrepancy. No comparison-only digest or historical
migration is permitted as input.

Use four CPUs, 16 GiB, and one thread per BLAS library for each
independent run. The two short paths test restart reproducibility
across these runtimes. They cannot establish accuracy or qualify
the six-frame wave experiment. Use the same units, profiles, clock
and catalogue as in the one-step checks.

```sh
d=benchmarks/m2/alfven/cleaning
python3 -B "$d/test_runtime_window.py"
python3 -B "$d/runtime_window.py" "$driver" "$binary" catalog.txt "$label" w1
python3 -B "$d/runtime_window.py" "$driver" "$binary" catalog.txt "$label" w2 \
    --parent w1/checkpoint.bin --parent-sha "$parent_sha"
```
