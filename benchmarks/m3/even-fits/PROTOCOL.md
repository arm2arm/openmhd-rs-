# Even shares of the curl fits: protocol

Written on 25 December 2026, before any run of the new program at 64³.

In the [runs with the faces of own cells](../own-faces/README.md) two parts of an interval gained little or nothing from more nodes: the
fits of the curl and the graph that balances the swept volumes. A run with finer timers (8 processes of 11 threads, deforming cells) found this:

- **Fits.** 69 of the 94 s of the curl fits were spent where each process builds the fits of its own cells. The threads were given equal
  parts of all cells, but only the own cells and their neighbours need a fit. Single threads then had thousands of fits
  while others had none.
- **Graph.** 50 of the 69 s of the sweeps went into the graph. Half of its first solves only estimate the condition number of the graph, which no step reads.

The new program hands out only the cells that need a fit. A step no longer estimates the condition number, and the graph
keeps its edges in one array. No sum changes its order.

## Runs and checks

One interval of the 64³ standing wave on irregular cells, fixed and deforming, on 2 and 8 nodes with 2 processes of 23 threads per node. The old
program is the second version of the own faces (`faef297d`). Both programs run one after the other in the same job.

1. The state after the interval is the same to the last bit with both programs and on both node counts.
2. The unit tests pass.
3. With deforming cells on 8 nodes the interval takes less time than with the old program.

Reported whatever they are: wall times, the split of the first process and the largest memory. One run per layout shows no scatter.
