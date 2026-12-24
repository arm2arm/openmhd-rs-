# Scaling over 1–8 nodes

Measured on 23–24 December 2026 under the [protocol](PROTOCOL.md) registered
before the first run. Nodes have two sockets of 24 cores. Every layout ran once,
so differences of a few percent mean nothing.

**Every problem ended in the same final state on every node count, bit for bit.**

- **Dark matter keeps gaining up to 8 nodes.** One step of 256³ particles is
  5.4 times faster on 8 nodes than on one (67% efficiency). For 512³, 8 nodes
  are 1.67 times faster than 4 (83%).
- **Moving MHD stops gaining at about 4 nodes.** One interval of the 64³ wave is
  2.4 times faster on 8 nodes with fixed cells and 2.1 times with deforming
  cells. The last doubling gives 16% and 12%.
- **Memory per rank falls with more nodes only for dark matter.** The MHD
  program keeps the complete state and mesh on every rank.

## Strong scaling

All tables come from one command, which CI repeats on the committed rows.

<!-- replay: python3 summary.py rows -->

| Particles | Nodes | First step | Later steps | Speed | Efficiency | Waiting | Peak per rank |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 128³ | 1 | 17.3 s | 17.4 s | 1.00× | 100% | 11% | 222 MiB |
| 256³ | 1 | 230.3 s | 235.6 s | 1.00× | 100% | 19% | 925 MiB |
| 256³ | 2 | 137.5 s | 133.4 s | 1.77× | 88% | 28% | 681 MiB |
| 256³ | 4 | 78.2 s | 74.2 s | 3.17× | 79% | 31% | 482 MiB |
| 256³ | 8 | 52.2 s | 43.7 s | 5.39× | 67% | 33% | 377 MiB |
| 512³ | 4 | 902.9 s | 882.0 s | 1.00× | 100% | 33% | 2475 MiB |
| 512³ | 8 | 601.1 s | 528.2 s | 1.67× | 83% | 39% | 1731 MiB |

Speed and efficiency are relative to the smallest node count of each problem.
"Waiting" is the share of a later step in which an average rank waits.

| Cells | Nodes | Initial solve | One interval | Speed | Efficiency |
| --- | ---: | ---: | ---: | ---: | ---: |
| fixed | 1 | 129 s | 527 s | 1.00× | 100% |
| fixed | 2 | 90 s | 356 s | 1.48× | 74% |
| fixed | 4 | 67 s | 250 s | 2.11× | 53% |
| fixed | 8 | 60 s | 216 s | 2.44× | 31% |
| sampled | 1 | 130 s | 1098 s | 1.00× | 100% |
| sampled | 2 | 90 s | 781 s | 1.41× | 70% |
| sampled | 4 | 68 s | 578 s | 1.90× | 47% |
| sampled | 8 | 61 s | 518 s | 2.12× | 26% |

`fixed` cells do not move, `sampled` cells deform and change neighbours. The
initial solve is not part of the interval.

## Same work per node

| Pair | Time of one step | Efficiency | Pairs per particle and step | Efficiency per pair |
| --- | ---: | ---: | ---: | ---: |
| 128³ on 1, 256³ on 8 | 17.4 s, 43.7 s | 40% | 1639, 3741 | 91% |
| 256³ on 1, 512³ on 8 | 235.6 s, 528.2 s | 45% | 3741, 7802 | 93% |

The step of the larger box takes 2.2–2.5 times as long although each node has as
many particles. The larger pattern has 2.1–2.3 times as many short-range pairs
per particle. Per pair the efficiency is 91–93%.

## Where the time goes

Dark matter, seconds per later step of an average rank:

| Particles | Nodes | Domains | Trees | Walk | Wait | Mesh |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 128³ | 1 | 0.49 | 2.02 | 10.98 | 1.95 | 1.56 |
| 256³ | 1 | 6.32 | 16.32 | 149.33 | 45.83 | 11.28 |
| 256³ | 2 | 3.54 | 8.65 | 75.12 | 37.55 | 5.14 |
| 256³ | 4 | 2.28 | 6.48 | 37.36 | 22.94 | 3.19 |
| 256³ | 8 | 1.51 | 5.69 | 18.65 | 14.40 | 2.28 |
| 512³ | 4 | 21.09 | 29.10 | 495.81 | 293.59 | 25.45 |
| 512³ | 8 | 14.10 | 24.85 | 247.85 | 206.12 | 24.75 |

Waiting for the slowest rank is the largest loss. It takes 33–39% of the
step on 8 nodes. The program is older than the balance of
[short time bins](../../cosmology/treepm/distributed/README.md), which merged later.

Moving MHD, seconds of rank 0 in the interval and the initial solve:

| Cells | Nodes | Solve | Clip | Cell messages | Operators | Row messages | Sweeps | Ledger | Update |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| fixed | 1 | 555 | 27 | 1 | 23 | 4 | 6 | 0 | 10 |
| fixed | 2 | 361 | 13 | 1 | 21 | 5 | 6 | 0 | 10 |
| fixed | 4 | 240 | 6 | 1 | 19 | 5 | 6 | 0 | 10 |
| fixed | 8 | 201 | 3 | 1 | 20 | 7 | 6 | 0 | 10 |
| sampled | 1 | 559 | 287 | 9 | 195 | 31 | 60 | 24 | 10 |
| sampled | 2 | 380 | 142 | 12 | 166 | 48 | 58 | 23 | 10 |
| sampled | 4 | 244 | 68 | 11 | 149 | 49 | 61 | 23 | 10 |
| sampled | 8 | 210 | 33 | 13 | 151 | 60 | 61 | 24 | 10 |

Clipping the cells scales (287 to 33 s). Three parts do not: the operators
(195 to 151 s), the swept volumes (60 s on any number of nodes) and the messages
that give every rank all rows (31 to 60 s). Every rank needs the whole mesh for
them, which is the subject of the open M3 item. The solve gains 2.7 times.

## Failures

- On 4 nodes both dark matter cases first stopped with a remote access error in the
  network library. Datagram transport (`UCX_TLS=ud,sm,self`) fixed it. The
  later runs on 2, 4 and 8 nodes use it ([attempts](rows/network.txt)).
- 256³ on 2 nodes was repeated with that setting. The
  [first timing](rows/first-n2.txt) with the default was 138.3 s per later step,
  against 133.4 s.

## Check of the final states

    CHECK 128³: same final state on 1 nodes
    CHECK 256³: same final state on 1, 2, 4, 8 nodes
    CHECK 512³: same final state on 4, 8 nodes
    CHECK fixed: same final state on 1, 2, 4, 8 nodes
    CHECK sampled: same final state on 1, 2, 4, 8 nodes

## Repeat

    python3 summary.py rows
