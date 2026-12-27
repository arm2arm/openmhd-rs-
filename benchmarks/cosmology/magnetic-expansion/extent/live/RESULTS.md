# The in-place expansion preserves all eight waveforms

The native magnetic expansion source passed the [registered
comparison](PROTOCOL.md) on the longest-side screen. The final q
and comoving field samples were identical to the [reassembled
solution](../RESULTS.md) in all eight waves. Both methods therefore
gave the same joint refinement factors at the two widths and clocks.
The original volume-screen failures and the [earlier guide
rounding failure](../../NATIVE.md) remain recorded.

The nine histories include the homogeneous 8 × 4² control and a
total of 544 accepted steps. Restoring each simulation at its
midpoint and advancing a second copy gave **272 identical closing
checkpoints**. The CFL ratios and true residuals at both stages
also matched exactly between each continued copy and its original.
The native source retained the solver clock throughout.

| Maximum over all nine histories | Value |
| --- | ---: |
| Absolute change in cumulative work per volume from reset | 6.952 × 10⁻¹⁶ |
| Absolute change in any other EXPAND column | 0 |
| Energy change minus magnetic work, relative to initial energy | 4.153 × 10⁻¹⁴ or less |
| CFL ratio | 0.729064 or less |
| Normalized cell least-squares divergence | 9.656 × 10⁻¹³ or less |
| Normalized arithmetic face divergence | 9.656 × 10⁻¹³ or less |
| Normalized limited face divergence | 2.410 × 10⁻¹² or less |

Each divergence entry uses the maximum h |div B*| / (√a Bc₀) on
the fixed cells. The nonuniform cube controls also preserved pressure,
comoving field and scalar scaling, reversed the source, rejected
incompatible states atomically and resumed after expansion. Both
corrections gave identical cube control records. Their multipliers
coincide mathematically on that geometry.

The [20 REANA receipts](rows/provenance.json) include six cube
controls, five reader controls, one homogeneous run and eight waves.
The Linux release used `c559b6e752`. Run `python3 -B live.py rows`
here to reproduce the [full comparison](results.json). These strips
have a representable comoving guide of 1/4, no self-gravity, fixed
sites and one transverse standing mode. They leave the source
convention questions and matched-box work open.
