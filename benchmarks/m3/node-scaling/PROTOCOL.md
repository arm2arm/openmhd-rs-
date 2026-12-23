# Scaling over 1–8 nodes: protocol

Registered on 23 December 2026, before the first run. The owner approved a
short test on 4–8 nodes on the same day.

## Question

How much faster do the two calculations we need for large runs become on more
nodes, and what limits them?

- **Moving MHD:** one macro interval of the 64³ standing wave on irregular
  cells, with fixed and with deforming cells. Every rank stores the full state,
  and the ranks divide the work ([method](../../m2/shared-solve/README.md)).
- **Dark matter:** steps of the rank-owned TreePM. Every rank stores its own
  particles ([method](../../cosmology/treepm/distributed/README.md)).

## Runs

All nodes are of one type, with two sockets of 24 cores, and are reserved for
the job. Both programs are built once from one commit of `main`. Each node
count is its own job. Every layout is run once, unless noted.

| Case | Nodes | Ranks × threads per node | Work |
| --- | --- | --- | --- |
| MHD 64³, fixed and deforming | 1, 2, 4, 8 | 2 × 23 | initial solve and one interval |
| TreePM 256³, mesh 512³ | 1, 2, 4, 8 | 48 × 1 | three steps |
| TreePM 512³, mesh 1024³ | 4, 8 | 48 × 1 | three steps |
| TreePM 128³, mesh 256³ | 1 | 48 × 1 | three steps |

TreePM uses the pattern of `lattice_binary.py`, cutoff 6 widths, opening angle
0.3, and up to eight time bins. It is a timing pattern, not a cosmological
initial condition. The logarithmic step is 0.005, starting at a = 0.25.

## Checks

A layout counts only if these pass:

1. MHD: the state after the interval has the same SHA-256 on every node count,
   for fixed and for deforming cells.
2. TreePM: the final snapshot of each problem size has the same SHA-256 on
   every node count.

A layout that fails a check, runs out of memory or stops is reported as such.

## Reported numbers

- MHD: wall time of the interval, without the initial solve, and the split of
  rank 0.
- TreePM: mean wall time of steps 2 and 3. The first
  step has no measured cost to balance with, so it is listed separately. Also
  the wait of an average rank and the peak memory per rank.
- Strong scaling: speedup and efficiency against one node.
- Weak scaling: 128³ on one node against 256³ on eight, and 256³ on one node
  against 512³ on eight. Particles per node are equal in each pair.

There is no speed to pass. Slower layouts are reported as well.

## Limits known in advance

- One run per layout shows no scatter. A difference of a few percent between
  layouts means nothing.
- The MHD program keeps the complete state and geometry on every rank, so more
  nodes do not allow a larger mesh. This test does not close the M3 item that
  asks for a distributed geometry catalogue.

## Amendment 1, 23 December 2026

Written after the runs on 1 and 2 nodes and the first attempt on 4 nodes.

**What failed.** Both dark matter cases stopped on 4 nodes with 192 ranks. The
network library reported a remote access error in an all-to-all exchange. The
256³ case stopped again on four other nodes. The magnetic cases, with 8 ranks,
ran on the same nodes.

**What was tried.** 256³ on 4 nodes with other settings of the library (UCX
1.15 on ConnectX-3 adapters). `UCX_TLS=ud,sm,self` replaces reliable
connections by datagrams. It finished three steps, with the same final file as
on 1 and 2 nodes. Turning the registration cache off did not help.

**What changes.** Dark matter runs on 2, 4 and 8 nodes use
`UCX_TLS=ud,sm,self`. The 2-node case is repeated, so that the scaling compares
equal settings, and its first timing is reported as well. The failed attempts
stay in the results. Cases, checks and reported numbers are unchanged. The
magnetic cases keep the default.
