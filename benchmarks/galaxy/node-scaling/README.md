# Galaxies on several nodes: results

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

The digest of all bytes of the final state is the same in all runs:
`83364f470affb41de816e684c0922913bfeef13975e98cd3fe7306b927ca5b69`.
So both limits hold on one, two and four nodes. The run on 8 nodes is still in the
queue.

One node is 3.2 times faster than before, and two nodes are 4.3 times faster.
The second node alone gives a factor of 1.3 only, and four nodes are 1.6 times
faster than one. On two nodes a step spends
0.6 s on the walk of the gravity tree, which is shared well. The rest is gas on
all cores, building the tree, and messages.

## What changed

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

## Versions along the way

All of them gave the same digest.

| version | 1 node | 2 nodes |
| --- | --- | --- |
| 14ec4bc0 | 5.34 | 3.85 |
| 3256b40c | 3.85 | 3.98 |
| dfe85663 | 3.34 | 3.08 |
| 610b7e8b, volume solver in spatial order | 3.15 | 2.27 |

The first three were built without AVX2 instructions. The spatial order of the
last one did not help and was taken back.
