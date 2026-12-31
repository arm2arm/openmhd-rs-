# Replay the joint reconstruction screens

The [protocol](PROTOCOL.md) was fixed at `9b559b041`. The test-only
[implementation](METHOD.md) is at
`06a5699541f873e4d7ef2e437e0ec1c610c231f8`. The executed solver has
SHA-256 `0efbfe77a8bf234bd52d00721f2cb6bb2095a13837c8fe372fc6de145a377f9c`.

From the repository root with Python 3 and Matplotlib for the figure

```sh
d=benchmarks/galaxy/stellar-winds/magnetic/shock/subcell
python3 -B "$d/subcell.py" receipts
python3 -B "$d/joint.py" --csv results/subcell-report
python3 -B "$d/plot.py" results/subcell-report
```

[subcell.py](subcell.py) checks every archived [packet](rows/) against
its historical workflow, script and binary digests, test identity,
exit code and output digest. [joint.py](joint.py) removes only the
new SUBCELL records before comparing the remaining records from START
through ok byte for byte with the [pressure archive](../pressure/rows/).
It replays that archive against its earlier front, exchange and
planar measurements. It also checks the observer restart and the
gas jump and recomputes all numerical screens.

## Records

Each SUBCELL row starts with a zero-based step number, end (old 0 or
new 1), face class (upstream 0, cut 1, downstream 2) and five counts.
These are the faces, Area support, Margin support, successfully
adjusted faces touching at least one mixed cell, and rejected
adjustments. Five maximum residuals cover the polygon partition,
cell volumes, matched integrals, reversal of face ownership and
independent reproduction of all components of the native HLLC row.

Next come the total area and four weighted sums, all including
the half-step weight divided by 128 h³. The two inferred plane
position errors use absolute distances divided by h. The other
two compare the shocked fraction of each face with the true one in
absolute value. Both pairs follow Area, Margin order.

The final 24 columns are six sets of four errors, for the native
solver, Area, Margin, Balanced, Mixed and the diagnostic using
true cuts. The four values are the signed mass error, the sum of
absolute face mass errors, the sum of the vector norms of the
momentum errors and the sum of absolute energy errors. Combine
patches within a face **before** computing each magnitude. The
positive sign points into the group of 128 central labels. The
normalization is by 128 h³ with incident density and speed 1.
The exact target is the instantaneous ALE flux integrated over
the true moving polygon. Donor and time integration corrections
remain separate in the [exchange ledger](../exchange/REPRODUCE.md).

* `cases.csv` contains the trajectory and record checks.
* `stages.csv` preserves every step, end and class.
* `windows.csv` combines the stages for every method, class and
  window, also retaining pooled and empty strata. The four
  weighted sums become means for fully supported selections.
  Blank reductions denote a zero native denominator.
* `eligibility.csv` retains the four pooled window flags and
  combined main and wider result for each candidate and tile.
  All six tiles are required. The true-cut control is ineligible.

## Rebuild and prepare the independent workflows

Use the [Rust build recipe](../REPRODUCE.md#rebuild-and-prepare-independent-workflows)
at the measured source through creation of `results/shock-solver`.
With the scripts in this checkout, prepare the independent workflows.

```sh
python3 -B "$d/subcell.py" controls results/shock-solver results/subcell-controls
python3 -B "$d/subcell.py" profiles results/shock-solver results/subcell-profiles
```

Submit each case directory with its own fresh workflow name and
caching disabled. Submit the ten controls together, check all receipts
and only then submit the six profiles together. Retrieve `progress`
and `receipt` from each workflow. Historical names begin with
`om26-msj-c06a56995-` for controls and `om26-msj-06a56995-` for
profiles, followed by the case tag and `.1`. Each declared four CPUs,
4 GiB, four Rayon workers and one thread each for BLAS, OpenMP and
Rust tests. The initial detector upload stopped in the created state
with a partial binary. Both inputs were downloaded and verified
after repair before starting that same workflow.

Regenerating the inputs with the measured executable reproduced
all 48 submitted files byte for byte. All receipts reported nproc 1,
CPU limit `max 100000` and 4294967296 bytes.
