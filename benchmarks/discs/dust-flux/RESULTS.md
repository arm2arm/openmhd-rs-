# The dust observer preserves the stepper and reveals a singular flux ratio

All five Rust and five analytic Python controls passed on REANA.
Both stopping parameters ran on three paths, each with 2,806 initial
cells and 16 steps. For each parameter, the plain, observed and
restarted runs produced **identical final checkpoint bytes** and
initial picture hashes. The physical history columns matched exactly.
The ten observed profiles repeated byte for byte after stopping and
resuming at Ωt = 0.2. The [receipts](logs/provenance.json) include
each full history, moment table and native digest in the run's
corresponding text file. The MPI example also compiled on Linux with
Open MPI 4.1.1 at `1ffc5b2a5a`. These trajectories used one process.

At all five epochs the reconstructed volume was 96. The summed gas
and dust masses did not change at the precision of the reduction.
Every bin had positive represented volume. The smallest was 72%
of its nominal geometric volume. Cell heights come from an approximate
vertical extent. Finer binning alone cannot improve spatial resolution.

| Input stopping parameter | Mean Hd | Mean fitted Hg | Mean of Hd/Hg | Ratio of means | Ratio from mean profiles |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0.006 | 0.53345 | 0.54936 | 0.97123 | 0.97103 | 0.97135 |
| 0.016 | 0.53389 | 0.54936 | 0.97202 | 0.97183 | 0.97206 |

These heights describe the short initial transient Ωt = 0 to 0.4.
They cannot test the grain-size ordering in settled turbulence.
In each case 39 of 305 bin–epoch diffusivity estimates were
undefined. Ten were at the two boundaries. Another 29 had zero
concentration gradient. The initial dust fraction is uniform, so
even the small nonzero differences in its initial sampled values
cannot resolve a physical gradient. Dividing by those differences
produced mean ratios as large as 1.16 × 10¹² in magnitude.

The instantaneous ratio at the midplane was undefined on one
frame in each run, so both full-window means there are null.
Dividing the negative mean covariance by the mean denominator
instead gave −0.04687 and −0.05170. These numbers illustrate the
conditioning problem. Neither estimates a turbulent diffusion
coefficient or qualifies a comparison to Riols et al. The
[complete reduction](results.json) retains signed values and missing
counts without a cutoff chosen after viewing the measurements.

## Replay

From this directory follow the [protocol](PROTOCOL.md) or replay
the six captures directly. The reader verifies the executable,
command and output hashes and unpacks the five frames in a temporary
directory for each observed run.

```sh
python3 -B replay.py logs | diff -u results.json -
```

For a new saved directory use `python3 -B reduce_flux.py run 0 4`.
Keep the legacy disc history for comparisons that do not need the
vertical flux.
