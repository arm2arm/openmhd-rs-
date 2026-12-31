# Where does the axial difference change sign?

This supplementary replay for #9 was specified on 30 December
2026 **after** seeing the Interface trajectories, ordering,
marked-cell medians and two mask slices, but before reading
regional contributions. The [original comparison](PROTOCOL.md)
and all its limits stand. There is no new evolution, fit,
selection rule or change of outcome.

At the first common visible reading (tick 32), the last
available snapshot before the reversal (tick 48) and the next
snapshot (tick 64), split the Interface mean absolute axial
field into the same four [cell groups](../reversal/frames.py)
used previously. Use the actual snapshot time to locate the
periodic axis. For each region divide the sum of absolute
components by the **whole-grid** count and the initial RMS on
that grid. Subtract the coarse from the fine contributions
and report all signed changes across both intervals. Also count
marked cells by group at the opening of ticks 32 and 48.
Selection at tick 64 does not exist.

Use the verified Interface archives, digests and reader records
on each grid. Require matching seeds and frame and mask digests,
a full disjoint partition, and agreement with the saved box
ratio to 10⁻¹⁰ in normalized units. First check a known signed
field sum and periodic membership on REANA. Then run one
independent archival reduction per grid there. Use concurrent
workflows with one CPU, one thread and 3 GiB apiece and a 300 s
command bound. Failure of these controls stops this supplement.
The regional sums locate the measured field. They cannot say
which faces generated it.
