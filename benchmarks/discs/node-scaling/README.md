# A disc of gas and dust on many processes: results

These are the results for the [protocol](PROTOCOL.md). The state is the wide dust run at the time
24 / Ω, with 518,424 cells of gas and dust and their own gravity. The time of a step is the mean over
the last 82 steps. The nodes have two Xeon Platinum 8352Y processors with 32 cores each.

## Speed

One thread per process, with the program of the second part:

<!-- replay: python3 table.py scaling -->

| processes | nodes | seconds per step | times faster than one |
| --- | --- | --- | --- |
| 1 | 1 | 26.80 | 1 |
| 4 | 1 | 7.37 | 3.64 |
| 16 | 1 | 2.24 | 11.9 |
| 64 | 1 | 0.96 | 27.9 |
| 96 | 2 | 0.78 | 34.4 |
| 256 | 4 | 0.48 | 55.9 |

**From 1 to 96 processes the disc runs 34 times faster.** Most of the loss is within one node, where the cores share the memory.

Seconds per step with all cores of the node, or 48 of 64 on each node in the row with 96 processes:

<!-- replay: python3 table.py layouts -->

| nodes | processes on each node | threads | before, 91b1f896 | first part, 647e6af1 | second part, 78d5769c |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | 64 | – | 0.99 | 1.04 |
| 1 | 2 | 32 | 1.52 | 1.30 | 0.97 |
| 1 | 8 | 8 | – | 1.26 | 0.82 |
| 1 | 64 | 1 | – | 2.85 | 0.96 |
| 2 | 48 | 1 | – | 2.56 | 0.78 |
| 4 | 8 | 8 | – | 0.70 | 0.31 |
| 4 | 64 | 1 | – | – | 0.48 |

**Eight threads per process are the best choice.** With them one node is 1.8 times faster than the
program before, and four nodes are 2.7 times faster than one. Compared with a single core they are 87 times faster.

## Limits

1. **Holds.** All ten runs of the second and third part end in the same file, byte for byte. Its digest is
   `b533841b6edee15e8c6197fe5f820fbc1f3cb4c45c2dcf0e7686b4a653281955`. The six runs of the first part agree with
   each other as well, with `a8d3f2fb…`.
2. **Holds.** The total mass, 0.9975947263, and the mass of the dust, 9.9759472625e-3, are those of the program
   before in all printed digits.

All times and digests are in [rows.tsv](rows.tsv).

## What changed

- **First part.** The processes divide the cells for the step of the gas and hold copies of the neighbours. This
  made one process with many threads faster, but not many processes.
- **Second part.** The disc stays divided between the steps. Before, each step collected the whole mesh in every process.
  The processes also divide the Fourier grid of the gravity, and the near pairs by their number. The search for
  cells of other processes uses all threads.

## What still limits it

With 256 processes a step takes 0.48 s, and the building of the mesh is the largest part of it. A process has then
about 2,000 cells of its own and must copy a layer of neighbours around them. The exchange of the Fourier grid is the
second. Fewer processes with more threads need fewer copies and messages.

Each layout ran once on one state, so differences of a few percent mean little.
