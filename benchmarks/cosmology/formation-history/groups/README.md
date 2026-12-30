# Stellar mass by dark matter group

**No resolved haloes occurred in the six source checkpoints.** The
largest dark group had one member at every endpoint. The 65,536
stars of the artificial 32³ case all lay outside the linking radius
of every dark particle. The [measured inventories](sources.json)
show why counting stellar births alone cannot establish that the box
has formed a galaxy.

## Run on a synchronized checkpoint

From the repository root, use Python 3.10 or later.

```sh
python3 -B scripts/cosmic_groups.py /path/to/box/restart.bin > groups.json
```

The [reader](../../../../scripts/cosmic_groups.py) accepts rank-owned
`C3part01`, `C3part02` and `C3part03` checkpoints. It uses one
process, reads the whole file and checks the header, page addresses,
digests, clock layout, mass, position and stellar IDs. Restart validation
and a full audit of transfer histories remain separate. Use the
[formation reader](../README.md) for time-dependent rates.

Dark friends-of-friends groups have link length 0.2 initial mean
spacings. Each gas generator, live star or sink goes to the closest
dark particle within one link. Equal distances favor the lowest
dark row. A group with at least 64 dark particles enters `groups`.
The optional `--min-dark` flag changes that cut for exploration.
Each retained group lists its lowest dark row, counts, masses in
solar masses and the stellar fraction of its total associated mass.
The link is in comoving Mpc/h. Gas is sampled at its generator.

`unresolved` sums smaller components and their associated matter.
`outside` counts objects beyond every link. These two sets and the
retained groups partition `all_rows`. This assignment measures a
particular aperture. It cannot determine binding or a spherical
overdensity mass.

## Checks on 30 December 2026

All [seven REANA controls](controls.json) passed before the
[comparison](PROTOCOL.md). They include an independent all-pairs
search, periodic ties and crossings, cyclic stellar rows and damaged
pages. The reader then processed these existing source outputs.

| Endpoint | MPI layout | Stars | Sinks | Retained groups |
| --- | --- | ---: | ---: | ---: |
| Cold, a = 0.016 | 1, 3 | 0 | 0 | 0 |
| Artificial dense 16³, a = 0.010101 | 8 | 8,192 | 1 | 0 |
| Artificial dense 32³, a = 0.010101 | 4, 8, 4 → 8 | 65,536 | 1 | 0 |

The inventory agreed exactly between layouts at each matched
resolution. The largest relative mass difference from the independent
gas, stellar and sink ledgers was 9.76 × 10⁻¹⁴. In both artificial
boxes the stars and the sink were outside the links, as were all
gas sites in all six files. Initial conditions differ between
resolutions.

The [separate comparison](collapsed.json) used two 64³ dark-only
C1 endpoints at a = 1 with ε = 0.02 comoving Mpc/h. An initial
comparison incorrectly equated the reference's `total_groups` with
its retained count. That field includes singletons. The corrected
reader compares both counts separately and requires exact agreement
on the retained particles, all seven bins and all within-group pairs.

| Clock | All components | Groups ≥ 64 | Members | Pairs | Groups of 256–511 |
| --- | ---: | ---: | ---: | ---: | ---: |
| Coarse | 129,964 | 294 | 60,922 | 14,113,325 | 35 |
| Local | 129,903 | 299 | 61,336 | 14,243,376 | 42 |

Both catalogues reproduced every checked quantity, including the
[failed C1 bin](../../../nonlinear-clock/softening/histories/RESULTS.md).
These dark-only files have no stars. Measuring the stellar mass
relation still requires resolved cosmological source runs.

## Reproduce the reductions

The first command uses committed records. For the second, set
`NATIVE` to the [original C1 Rust packet directory](../../../nonlinear-clock/softening/histories/matched-objects/REPLAY.md#retrieve-the-original-trajectories)
containing `full/eps020-coarse/particles-0003.csv` and its
`eps020-local` counterpart. The reader checks the original hashes.

```sh
d=benchmarks/cosmology/formation-history/groups
python3 -B "$d/measure.py" | cmp - "$d/sources.json"
python3 -B "$d/measure.py" --c1 "$NATIVE/full" | cmp - "$d/collapsed.json"
```
