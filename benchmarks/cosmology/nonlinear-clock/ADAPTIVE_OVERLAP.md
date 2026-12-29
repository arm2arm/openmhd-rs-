# C1 adaptive halo overlap at the final epoch

This optional analysis is registered before examining any measured adaptive
overlaps. It follows [ADAPTIVE.md](ADAPTIVE.md) and uses the same completed
comparison. There is no new tolerance, pass decision or re-pairing. Failed
and unresolved bins keep their original status. In particular the mesh halo
comparison remains diagnostic. No time evolution or new FoF policy is involved.

## Inputs and checks

Use the six final partitions at a = 1. In candidate → reference order use
coarse → fine, local → joint, coarse → local, fine → joint, mesh → joint,
and joint → gadget-force. Carry the original decisions for all epochs and
both internal GADGET controls. Only gadget-force has a matched partition in
this comparison, so the two internal controls get no new overlap statistic.

Use the original full comparison, verified workflow packets and native
snapshots, the matched review inputs for epoch 3 and the existing final
comparison caches. Require the local and archived comparison bytes to agree,
recheck the registered source and comparison inventory, and validate every
cache identity against its snapshot, receipt, epoch and protocol. Require
the exact same unique ordered IDs and equal masses in each snapshot after
the registered ordering. Rebuild the periodic FoF labels in memory at
0.2 initial mean spacings and require equality to the cached arrays.
A cache identity alone cannot detect an incorrect assignment of particle
IDs within groups. Check the original catalogues, per-bin decisions and
all membership statistics against this reconstruction. Spectra and the
trajectory clocks remain the responsibility of the prior full reduction.

## Measurements fixed before reduction

* Build the full reference by candidate overlap table by counting shared IDs.
  The leader of a group is its smallest immutable particle ID. Use the
  registered count edges, including the upper endpoint of the last bin as
  in the original histogram. Show separate underflow and overflow classes.
  Include every particle in the bin-to-bin flow. The retention cut is 64,
  even where the registered halo count test starts at 128.
* In each direction, for every retained group, select the counterpart
  sharing the most particles among **all** opposing groups. Break equal
  maxima by smallest opposing leader and record the multiplicity of the tie.
  Report sizes, leaders, common count, fractions of each group shared,
  Jaccard index (intersection divided by union), second largest overlap and
  members outside the retained population. Count the best-counterpart bin
  migrations in each direction. These are many-to-one summaries.
* Count a reciprocal pair only when both groups are retained and each
  selects the other. In each bin require the exact candidate minus reference
  count to equal incoming minus outgoing reciprocal migrations plus
  unpaired candidate minus unpaired reference groups. Record stationary
  pairs too. An ambiguous tie stays visible even when the leader rule
  selects a reciprocal pair.
* A split signature requires at least two retained candidate groups each
  drawing **strictly more than half of its own members** from one retained
  reference. A merger signature reverses the roles, requiring at least two
  retained references each sending strictly more than half of its own
  members to one retained candidate. Record contributing leaders and shared
  counts. Equal halves do not qualify. These flags describe same-epoch FoF
  connectivity across calculations. They can coincide with a reciprocal
  migration and do not establish physical fragmentation or a merger in time.
* Cross-check particle conservation, gained and lost members, and all
  retained same-group pair counts with the registered partition method.
  A cell of the overlap table containing k shared IDs contributes k(k−1)/2
  common pairs when both groups are retained. The accounting identities
  check the analysis, without excusing any physical failure.

## Reproduction

After the original [full reduction](ADAPTIVE.md#full-history-reduction),
place its exact comparison stdout in FULL_OUTPUT/results.json as well as
the original full receipt archive. Use the same Python environment with
NumPy, SciPy and h5py. From this directory run

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 VECLIB_MAXIMUM_THREADS=1
python3.12 -B adaptive_overlap.py FULL_OUTPUT MATCHED > overlap.json
```

This reader consumes existing files without refreshing any cache. Status 0
means the diagnostic is complete regardless of the recorded physical
verdict. Invalid or missing inputs give status 2. Discard interrupted output.
For REANA controls stage only `adaptive_overlap.py` and
`test_adaptive_overlap.py` together, using one CPU thread and 1 GiB per
independent unittest method in `AdaptiveOverlap`. These synthetic controls
use the Python standard library.
