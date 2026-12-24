# Gas requests during mixed ticks: results

With individual time steps, each process now receives only the cells that its gas
faces and its magnetic field need. It keeps two lists of cells for this. The
largest list on any process is 9–35% smaller than the smallest possible lists of
the previous method. All runs keep the state histories of the previous version.
[Protocol](PLAN.md) · [Checker](verify_gas.py)

| Cells | MPI × workers | Previous minimum per list | Gas peak | Field peak | Gas reduction | Field reduction |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 2,048 | 1,856 | 1,824 | 9.38% | 10.94% |
| 8³ | 4 × 2 | 16,384 | 13,504 | 12,720 | 17.58% | 22.36% |
| 8³ | 8 × 1 | 16,384 | 12,672 | 10,704 | 22.66% | 34.67% |

Lists are in bytes, for the worst process over the 14 ticks after the restart.
The previous method sends dense blocks, and its minimum counts no overhead.

- **Source.** Revision `6bf824bccf`, 20 December 2026: twelve separate REANA runs
  on irregular meshes, with fault, restart and migration cases.
- **A cost of this version.** In the short 8³ run, one process kept 24,672 bytes
  of potential lists, up from 14,432. Revision `ffe0cff4` merges the lists in
  place to remove this. It has no rerun of the twelve cases in this archive.
- **Not measured here:** run time, or meshes larger than 8³.

The [archive](../../../tests/reference/m3_mixed_gas/6bf824bccf) holds all
checkpoints and diagnostics. The checker compares them with the archive of the
[previous version](../incident-clocks/README.md).
