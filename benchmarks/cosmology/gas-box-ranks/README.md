# The gas box divided among many processes: results

These are the results for the [protocol](PROTOCOL.md): five steps of a box with
128³ gas cells and 128³ dark matter particles, from a state at z = 1.4 that is sorted
along a Hilbert curve. `rows.tsv` holds every run, and `table.py` prints the tables.

## Speed

Revision `e7befc3b`, one thread for each process, on nodes with two Intel Xeon
Platinum 8352Y (64 cores):

<!-- replay: python3 table.py scaling -->

| processes | nodes | seconds per step | speedup | efficiency | from a full node | gas (s) | GB per process |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 365.90 | 1.0 | 100% | 146% | 159.18 | 8.18 |
| 12 | 1 | 31.73 | 11.5 | 96% | 140% | 15.26 | 1.27 |
| 24 | 1 | 20.07 | 18.2 | 76% | 111% | 9.63 | 0.74 |
| 48 | 1 | 11.10 | 33.0 | 69% | 100% | 5.49 | 0.41 |
| 64 | 1 | 8.34 | 43.9 | 69% | 100% | 4.02 | 0.32 |
| 96 | 2 | 5.71 | 64.1 | 67% | 97% | 2.83 | 0.43 |
| 128 | 2 | 4.46 | 82.0 | 64% | 93% | 2.14 | 0.40 |
| 256 | 4 | 2.48 | 147.5 | 58% | 84% | 1.18 | 0.34 |

"From a full node" compares with 64 processes on one node. With few processes the
cores of a node run faster and share the memory with fewer others. One process alone is
1.5 times faster for each particle than one of 64, so the efficiency from one process
could not reach more than about 69% on a full node even without any messages.

**From 1 to 96 processes the box runs 64 times faster, and with 256 processes 148 times.** From one
full node to four, the speed grows 3.4 times. The gas and gravity scale alike. Before this change every process
held the whole box: on the older nodes, 48 processes took 32 s per step and 96 took 21 s (see below).

## The same state on any number of processes

All runs of one revision end in the same file, bit for bit, on both kinds of node. The
final digest is `22079945ac8b5a366984269724a06b933396e4db33f22d5f5543de93305cb94c`.

- **1,024 processes** on four nodes, four on each core: complete, with this digest
  (limit 2). They took 6.58 s per step. This says nothing about the speed with a core
  for each. With the transport of the other runs this one failed at first: a reliable
  connection for each pair of processes needs more connections than the network adapter has.
  With unreliable datagrams (`UCX_TLS=self,sysv,ud_v`) it ran.
- **8 processes with 8 threads** on each of four nodes: the same digest and 2.85 s per step,
  against 2.48 s for 64 processes with one thread.

**One digest differed at first.** With one process, revision `6a5faafd` ended in
`107c2e39…` and not in `c14f3a35…`. The two files differ in one number of the header,
the integral of the potential energy over time, by 2·10⁻⁸. All cells and particles are
the same. The program saved its state every 15 minutes by the clock, and each save added a
point to this integral. Only the run with one process was slow enough for that.
Saving no longer changes the run, and with `e7befc3b` one process gives the same
file as all others.

## What made it faster

Seconds per step with 48 and 96 processes. The first two columns are nodes with two Xeon
Gold 6252 (48 cores), the last two the newer ones.

<!-- replay: python3 table.py revisions -->

| revision | change | 48, old | 96, old | 48, new | 96, new | digest |
| --- | --- | --- | --- | --- | --- | --- |
| `4c739a72` | Sorted state, timers | 28.5 | 17.5 | – | – | `2302c256` |
| `554cc73a` | Program on the MPI thread | 25.6 | 14.5 | – | – | `2302c256` |
| `f2410a66` | Search box across a periodic side | 24.6 | – | – | – | `2302c256` |
| `88de6597` | Near pairs of a leaf together, one walk for force and potential | 18.5 | 10.2 | – | – | `0bc50600` |
| `539b98c2` | Fewer sources, faster transports | 16.0 | 9.9 | – | – | `70dfa41a` |
| `6a5faafd` | Half of the modes, volume solver with sweeps, no sorting of mesh nodes | 15.0 | – | 10.9 | 5.7 | `c14f3a35` |
| `e7befc3b` | Volume solver that cannot diverge | – | – | 11.1 | 5.7 | `22079945` |

Before the matter was sorted, 48 processes took 32.1 s and 96 took 20.6 s (`f8da1f51`).

- `6be84754` is kept in `rows.tsv` as a failure: its results depended on the number of
  processes. `88de6597` corrects this.
- Four of the changes round differently. From `554cc73a` to `6a5faafd` typical numbers of the final
  state changed by 10⁻¹², and none by more than 2.4·10⁻⁹ of its size.
- `6a5faafd` had a fault that this box does not show. In a mesh with very large and very
  small cells the volume changes add up to zero only up to rounding, and its solver
  diverged. The state of a galaxy merger showed it, in 10 of 17 solves. `e7befc3b`
  spreads the remainder over all volumes, and a new test fails without this. The program
  that made the published runs of the galaxies stops early too, but leaves at most 0.2% of the
  first mismatch.

## Messages

Within a node the processes use shared memory (`ob1` with `vader`). Between nodes the
default of UCX failed or was slow on the older ones. There
`UCX_TLS=self,sysv,rc_v UCX_RNDV_THRESH=inf` halved the time to transpose the 256³ mesh.

## Limits

1. The digest `b9711aea…` of the earlier programs from the unsorted state: **met** by the first
   divided revisions `c65c426f` and `f8da1f51` with 48 and 96 processes. Later ones round differently.
2. At least 1,000 processes with the same digest: **met**, as a test of the result.
3. One digest for every number of processes and threads and both kinds of node: **met** by `e7befc3b`.
   `6be84754` failed, and `6a5faafd` with one process had another number in the header.

Not measured: more than 256 processes with a core for each. The Fourier mesh is divided into
planes, so at most 256 processes share its work here.
