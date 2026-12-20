# How local were the magnetic samples?

Supplement to [section 5.3](AI_NATIVE_METHODS_DRAFT.md#53-separating-magnetic-reconstruction-from-the-neighbour-search) · 20 December 2026 UTC

On the 8³ periodic Lloyd shear, moving from four to eight MPI ranks increased the number of remote vector-potential rows from 10,752 to 25,046 across seven exchanges. Only 42 possible imports were absent at eight ranks. The smaller stencil for the cleaning scalar avoided 2,380 imports. The physical field avoided 4,555. Reducing the memory used to describe these messages can leave the number of transmitted samples almost unchanged.

![Remote rows avoided in each of three magnetic channels for three MPI layouts](magnetic-rows.svg)

The figure shows the fraction **avoided**. The table gives rows **received**, with percentages relative to sending every cell to every other rank in that channel.

| Cells | MPI × workers | Full exchange per channel | Vector potential | Cleaning scalar | Magnetic field |
| --- | --- | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 1,344 | 1,344 (100.00%) | 1,344 (100.00%) | 1,344 (100.00%) |
| 8³ | 4 × 2 | 10,752 | 10,752 (100.00%) | 10,556 (98.18%) | 10,136 (94.27%) |
| 8³ | 8 × 1 | 25,088 | 25,046 (99.83%) | 22,708 (90.51%) | 20,533 (81.84%) |

For $N$ cells and $P$ ranks, a full exchange transfers $N(P-1)$ remote rows because each cell has one owner. We count a row once at each remote receiver. A vector-potential or magnetic-field row has three components and a cleaning-scalar row has one. The percentages describe rows within a channel. They exclude local copies, identifiers, packet headers, MPI overhead, the intermediate ticks and any additional messages in other stages.

## Which requests added physical-field rows?

| Cells | MPI × workers | Gas stencil | Extra review | Extra writer | Total received | Full exchange |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 1,344 | 0 | 0 | 1,344 | 1,344 |
| 8³ | 4 × 2 | 9,996 | 68 | 72 | 10,136 | 10,752 |
| 8³ | 8 × 1 | 20,069 | 148 | 316 | 20,533 | 25,088 |

At each receiver let $O$ count owned cells, $G$ count the gas stencil including those cells, $U$ count its union with the ordered review, and $F$ count the available field rows including local rows. The increments follow the [request order](https://github.com/arm2arm/openmhd-rs-/blob/7ddb26ba785531965d4789feb758f50be80bec04/crates/mhd-vector-pot/src/moving3/local_steps/moving/owned/predict/synchronized.rs#L185-L194). The gas stencil needs $G-O$ imports. The review adds $U-G$ and the writer adds $F-U$. A row requested by all three enters the first count only. At a reopening $U=F=G$. At a close only rank zero completes the field.

For example, at the first close on eight ranks, rank zero owned 48 cells and needed a gas stencil of 432 cells. Of the 64 cells under review, 63 already belonged to that stencil. Completing the field of 512 cells therefore added 79 rows after the review. The same writer needed just the 384 gas imports at the next reopening.

Removing the writer's incremental field requests alone would leave 20,217 imports in this run. This calculation holds the stencil and review fixed. It makes no prediction about synchronization delays or the cost of writing a checkpoint.

## Which records were counted?

The [archived REANA campaign](../../tests/reference/m3_trajectory_halo/7ddb26ba78/mpich.zip) at [7ddb26ba78](https://github.com/arm2arm/openmhd-rs-/commit/7ddb26ba785531965d4789feb758f50be80bec04) resumed a two-rank checkpoint with pending updates. In the 14-tick continuation we counted closes at ticks 2, 6, 10 and 14 and reopenings at ticks 3, 7 and 11. The numerator sums each channel's receive counts across all ranks and all seven calls. The denominator is $7N(P-1)$. The two trajectory search modes agreed rank by rank, so the table reports one continuation per layout. These data come from the coupled reference cases, separate from the 60 timing trials.

The vector potential supplies the neighbour fits used by the limiter. The scalar needs the owned fits and gas shadows. At a close the physical field also serves the ordered gas review and the checkpoint writer. The [reduction](locality.py) checks each of these receiver counts against the corresponding sample or writer inventory. It requires the same sender and receiver totals at each tick. The [tests](test_locality.py) replay the [trajectory comparison](../../benchmarks/m3/trajectory-halo/README.md), including the serial histories and checkpoints, and reject dropped deliveries, wrong ranks, changed writer coverage and imbalanced transfers.

These small grids give broad overlap between ranks. They leave open how the halo fraction changes at larger coupled resolutions. This comparison cannot predict run time on two nodes.
