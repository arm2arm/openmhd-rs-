# Static separation of the two effects

1 January 2027. Supplement to the registered admission checks after the
archive trace, affine control and start of the wave tests, before the
candidate box. No change to the candidate or any decision rule.

At each archived 32³ epoch rebuild the native mesh and replay both
the historical and candidate fits from the same A, mean, masses and
volumes. Report the two mass medians in each populated sub-mean bin,
sample counts, and the maximum vector residual between the replayed
historical field and the saved field, in seed units. Account for
linear-fallback cells exactly as in field output. Do not warm, push
or evolve the gas. Compare with the new evolution only if admitted.
The difference at fixed A isolates the spatial fit. The further change
in a new history includes transport, gas feedback and changes in bin
membership. Neither is an exact measure of the gas trajectory.
Estimate one minute, cap five minutes on eight pilot CPUs and 12 GiB.

## Result

Job 8167, [rows](refit.tsv) in order of a, bin (0–2), count,
historical median, local median, maximum historical residual, number
of omitted linear fits in each reconstruction. Recovered all 13
historical fields within 7.5e-13 seed units with the old operator.
Both fits omit the same count at each epoch. Holding A fixed changes
the second bin from 0.619 to 0.523 at z = 3. At z = 0 it takes
0.492, 0.671 and 1.075 to 0.272, 0.554 and 1.183. Thus the local
fit helps in the two thinnest bins but worsens the third in this
static control. The admission decision uses the full evolution.

In the isolated build tree after building the main executable,
using the same environment as [REPLAY.md](REPLAY.md), run

```sh
cp "$D/refit.rs" crates/galaxy-sim/examples/
cargo build --offline --locked --release -p galaxy-sim --example refit
"$CARGO_TARGET_DIR/release/examples/refit" "$DATA"/native32/a-*.bin > "$DATA/refit.tsv"
```
