# Gas clocks in the live comparison

14 December 2026 UTC · [Original design](PLAN.md)

The original release `d3698ac43ee9398d698c67f56ac51c9bebfad82d`
failed the four-tick requirement in every 8³ gas trajectory at H.
The moving solver limits the hydro window by the cell CFL bounds
and a reserve before applying each cell cap. A cap of H does not
guarantee a hydro window of H. The recorded first level gave five
ticks, 512 mixed commits and 4,352 total face commits per gravity
interval at 8³. All twelve affected refinements stopped. Keep the
first series as a failed clock comparison even though the native
restarts matched. The 4³ gas controls retained the planned clocks.

## Second series

Keep the same release settings for the physics, the same end time
2H, both gravity timesteps, the complete 24-case matrix and every
force, work, entropy and replay tolerance. Designate the new driver
cases with the suffix `-sub2`. Limit each gas window to h/2, and
alternate gas caps h/2 and h/4. Both gas resolutions must take
two complete mixed windows per gravity interval. Leave the solver's
stability check untouched. This explicitly changes the gas schedule,
so do not pool first and second series.

Before any second-series runs, require a test on the 8³ gas and
16³ force case at H with the actual gravity and gas update. Verify
the following counts in Rust for every accepted gravity interval
in addition to the earlier numerical requirements.

- Eight ticks. Within each set of four, half of N cells in each
  of bins 0 and 1, with no deeper bins.
- At tick 2, N/2 cells and 2N faces commit. At tick 4, N cells
  and 3N faces commit. Each commit tick includes N mixed faces.
  The other two ticks do not commit. Synchronize at ticks 4 and 8.
- 4N mixed exchanges and 10N committed face transfers in total.
  Each slow face must contribute twice and every other face four
  times. Reject an incompatible clock tag on restart.

Replay the earlier direct sums with their own four-tick convention.
Independently verify the new per-face counts and reject a first-series
record presented as second series. Require the registered entropy
and restart checks before each new H/2 run. Report both outcomes.
