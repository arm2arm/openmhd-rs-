# Galaxies on several nodes: results

There are two parts. The [second](#second-part-the-processes-divide-the-particles) is the present
program.

## First part: every process holds the whole galaxy

These are the results for the [protocol](PROTOCOL.md). The state is the finer
merger at 0.6 billion years with 101,951 gas cells and 2,147,813 particles.
Each run makes eight steps.

| program | nodes | processes | seconds per step | digest |
| --- | --- | --- | --- | --- |
| before, 78148801 | 1 | 1 | 9.62 | `83364f47…` |
| after, b0af0c92 | 1 | 1 | 3.01 | `83364f47…` |
| after, b0af0c92 | 1 | 2 | 3.07 | `83364f47…` |
| after, b0af0c92 | 2 | 4 | 2.24 | `83364f47…` |
| after, b0af0c92 | 4 | 8 | 1.88 | `83364f47…` |
| after, b0af0c92 | 8 | 16 | 1.79 | `83364f47…` |

The digest of all bytes of the final state is the same in all runs:
`83364f470affb41de816e684c0922913bfeef13975e98cd3fe7306b927ca5b69`.
So both limits hold on 1, 2, 4 and 8 nodes.

One node is 3.2 times faster than before, two nodes 4.3 times and eight nodes 5.4 times.

**More than two to four nodes do not pay off for a galaxy of this size.** Eight nodes are
1.7 times faster than one and only 5% faster than four. The walk of the gravity tree is shared
well: it falls from 1.2 s per step on one node to 0.15 s on eight. The gas is not: it takes
1.3 s on one node and 1.1 s on eight. Every process still holds the whole galaxy, repeats a
part of the gas step, builds the whole tree and receives the results of all others.

### What changed

- Gravity handles up to 256 near particles at a time. Before, each group of
  terms was spread over the memory, which kept the cores waiting. The sums are
  the same and in the same order.
- The solver that corrects the volumes of the gas cells runs once in each step
  of the gas instead of once for each attempt.
- The compiler may use the AVX2 instructions of the processors
  (`-C target-cpu=x86-64-v3`). On one node an earlier version took 3.12 s with
  them and 3.34 s without.
- Every process holds the whole galaxy, computes its part and sends the results
  to all others. Measured costs of the tree walk set the parts.

The potential energy in `history.tsv` is now half the sum of mass times
potential. It differs from the old sum over pairs in the last digits. The motion
does not use it.

### Versions along the way

All of them gave the same digest.

| version | 1 node | 2 nodes |
| --- | --- | --- |
| 14ec4bc0 | 5.34 | 3.85 |
| 3256b40c | 3.85 | 3.98 |
| dfe85663 | 3.34 | 3.08 |
| 610b7e8b, volume solver in spatial order | 3.15 | 2.27 |

The first three were built without AVX2 instructions. The spatial order of the
last one did not help and was taken back.

## Second part: the processes divide the particles

Each process now moves its own stars and dark matter, builds its own part of the gravity tree and
borrows the nodes it needs from the others. For the gas step it holds its own cells and copies of
their neighbours. The state and the eight steps are those of the first part, but the cells are put
in order along a curve first. The nodes have two Xeon Platinum 8352Y processors with 32 cores each.

One thread per process:

<!-- replay: python3 table.py scaling -->

| processes | nodes | seconds per step | times faster than one |
| --- | --- | --- | --- |
| 1 | 1 | 47.47 | 1 |
| 4 | 1 | 13.55 | 3.5 |
| 16 | 1 | 4.28 | 11.1 |
| 64 | 1 | 2.17 | 21.9 |
| 96 | 2 | 1.76 | 26.9 |
| 128 | 2 | 1.59 | 29.8 |
| 256 | 4 | 1.45 | 32.6 |

All cores of each node, for the program before this change (d281587c) and after it (8816c067):

<!-- replay: python3 table.py layouts -->

| nodes | processes on each node | threads | before | after |
| --- | --- | --- | --- | --- |
| 1 | 1 | 64 | 1.59 | 1.64 |
| 1 | 2 | 32 | 1.60 | 1.75 |
| 1 | 8 | 8 | 1.77 | 1.58 |
| 1 | 32 | 2 | 2.84 | 1.88 |
| 4 | 8 | 8 | 1.18 | 0.74 |

Before, the fastest of these layouts on four nodes was 2 processes of 32 threads, with 0.92 s. The new
program did not run with it.

**Both limits hold.** The twelve runs of the new program end in the same bytes, with the digest
`9761ac50…`. The energy after the eight steps is −2.736064224692e6 before and after the change,
equal in all printed digits. All times and digests are in [rows.tsv](rows.tsv).

**Eight threads per process are the best choice on several nodes.** With them, four nodes are 2.1
times faster than one. With one thread per process, four nodes are only 1.5 times faster than one.

**This galaxy is small for so many processes.** At 96 processes each has about 1,000 gas cells and
22,000 particles. The time of the 256 processes goes to these parts, in seconds over the eight steps:

| part | seconds |
| --- | --- |
| gas | 5.2 |
| of this, bringing the gas together after the step | 1.8 |
| gravity | 3.8 |
| splitting and merging cells, on the whole mesh | 2.1 |

Splitting and merging still needs the whole mesh in every process. That is why the gas is brought
together after each step, and it is the next thing to divide.

### Not covered

- One state and eight steps. Each layout ran once, so differences of a few percent mean little.
- A larger galaxy was not measured.
- The first gravity after a start is not in these times. It has no measured costs to divide the work
  by and is less even.
