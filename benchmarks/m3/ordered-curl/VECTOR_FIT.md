# Fit three magnetic components from one sample list

20 December 2026 UTC · [M3](../../../docs/ROADMAP.md) · [Ordered face evaluation](PLAN.md)

The exact owner-column curl collects one vector at each ordered sample and applies each quadratic coefficient to the three components. All periodic images keep their original positions. Evaluate the displacement basis once per residual sample. For each component retain the original baseline subtraction, coefficient order, residual weights, sign of zero and error priority. Only the exact ordered owner path uses the new fit. The dense and incidence controls still use three scalar fits.

For $n$ samples with finite input this replaces three successive gathers of $n$ doubles with one gather of $n$ three-component vectors. The total nominal sample payload is unchanged. The largest live sample array per concurrent fit grows from $8n$ to $24n$ bytes. No persistent coefficient cache or inter-rank messages are added.

## Preregistered checks

- Compare the bits of values, gradients, Hessians and weighted residuals against scalar fits, including mixed periodic sample order, signed zero, non-polynomial data, large offsets and small finite values. Reject invalid lengths, wrong fit order, nonfinite inputs and overflows. Preserve first-component error precedence and retry on the same fit. Repeat the dense, incidence and two-worker field comparisons from the preceding plan.
- Run formatting, strict Clippy and the workspace and MPI preflights on REANA. Require both before the 11 coupled cases, independent timing or scientific interpretation. Compare the 4³ and 8³ Lloyd runs with c6e38c2ef7 using the same inputs, diagnostic gates, native files, pending prefixes and rollback controls. Keep every failure. No acceptance threshold changes.
- In the same single-worker release binary use a sheared stencil with 26 entries, 23 distinct input vectors, repeated indices and a fixed permutation. Warm both paths and alternate the order over 12 paired rounds of 2,048 gathers and fits each. Report each duration, the median paired change and how often the vector fit is faster. This measures a warm fit and gather. Test the full ordered curl separately. An isolated fit cannot establish MPI scaling.

```sh
OPENMHD_MEASURE_VECTOR_FIT=1 cargo test --release --locked -p moving-mesh \
  vector_fit_compares_gathered_samples_in_owner_order -- --nocapture --test-threads=1
```
