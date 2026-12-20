# Which face histories does a rank need?

[Protocol](PLAN.md) · [Earlier peer routes](../peer-faces/README.md) · [Independent replay](verify_incident.py)

## Individual timesteps

A shared face posts its conservative increment when the faster endpoint is due. Between postings, a prediction uses only the uncommitted fraction of the interval. The plane-constrained case uses the common fine quadrature. Each posting and prediction pass now follows the canonical face order restricted to the rank's incident cells. A face between two local cells has one clock and two opposite contributions. The global event counts come from a four-bin histogram built once for the fixed schedule.

| Cells | MPI × workers | Global faces | Peak resident | Previous cursor bytes | Peak cursor bytes | Fewer visits per pass |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| 4³ | 4 × 2 | 537 | 282 | 2,148 | 1,128 | 47.49% |
| 8³ | 4 × 2 | 4,061 | 1,879 | 16,244 | 7,516 | 53.73% |
| 8³ | 8 × 1 | 4,061 | 1,042 | 16,244 | 4,168 | 74.34% |

Each row gives the worst rank over all 14 continuation ticks in both clock modes. Each of the two loops visits exactly the resident count. Four bytes represent one cursor. The table excludes the fixed 64-byte bin histogram per schedule on these 64-bit hosts. During migration, the receiver checks the last posting time and expected midpoint using the dyadic phase before it installs the records. The native writer restores global order and format.

## Magnetic samples

Each mixed tick needs the vector potential and cleaning scalar at the owned cells and their stencil neighbours. The direct MPI path propagates 64 ranks of requests at a time through the periodic face graph and then the checked magnetic stencil. Propagation stops at each target's fit radius. Gas requests also include the centre state. Repeated images share one transferred state. The original signed incidences and ordered fit coefficients remain in the computation.

| Cells | MPI × workers | Previous minimum bytes | Peak local list bytes | Minimum reduction |
| --- | --- | ---: | ---: | ---: |
| 4³ | 4 × 2 | 2,048 | 1,856 | 9.38% |
| 8³ | 4 × 2 | 16,384 | 13,504 | 17.58% |
| 8³ | 8 × 1 | 16,384 | 14,208 | 13.28% |

The previous minimum counts one owner and one vector header per global cell. The new peak includes the heap capacity of both per-peer header arrays and the local job, retained, sent and received ordinal lists. Neither column includes transport buffers. The planner uses three temporary arrays of one 64-bit word per global cell and, when available, a borrowed first-ring description per cell. These working arrays do not grow with the number of rank groups. The accepted geometry, gas requests and cell ownership remain global. Neither table measures elapsed speedup or process memory.

## Validation

The [clock source](https://github.com/arm2arm/openmhd-rs-/commit/ad0482cbeea53ce9dd8e9f9dfceaa50e6296175d) and [magnetic source](https://github.com/arm2arm/openmhd-rs-/commit/78f1289d9a44bc0128ef1bf838a36b4e969d3f36) each used a separate REANA workspace and MPI build. The [clock archive](../../../tests/reference/m3_incident_clocks/ad0482cbee/mpich.zip) and [magnetic archive](../../../tests/reference/m3_incident_clocks/78f1289d9a/mpich.zip) each contain ten native images, per-rank histories, workflow identifiers and two fault receipts. The exact case drivers accompany each archive.

The runs use the same irregular periodic Lloyd mesh and mixed-clock [ideal MHD configuration](../clock-caps/PLAN.md) as the predecessor. Each source used separate workflows for two serial references, two two-rank prefixes, six continuations and two four-rank fault cases. Prefixes saved 32 or 128 pending cells. The continuations used 4 MPI ranks with 2 workers each or 8 ranks with 1 worker each. Both modes matched the serial tick diagnostics and checkpoint bytes within each build. Across builds the comparison strips the build-specific metadata and verifies the state, ledger and witness. It also checks the physical and work columns of every rank's history.

The four-rank migration test injected a nonfinite value and a one-tick cursor error separately. Each failed transfer preserved the pending checkpoint. The clean retry matched serial. In the magnetic build, switching the requested ordinals on a single rank with the same counts caused rejection before computation. A retry delivered the expected rows even with idle ranks. Unit fixtures also cover a partial 64-rank word and explicit versus compact magnetic stencils.

REANA ended five submissions before starting any worker. Only these unstarted attempts were retried, with unchanged inputs. In two other cases the controller continued to report a queue after the worker had finished. These were the eight-rank restart of the clock source and the 8³ four-rank control of the magnetic source. For each, the worker status and completion time were checked twice, both outputs were read twice and their contents were checked against the staged inputs and digest. The archive retains the original workflow identifiers.

## Reproduce

From the repository root, with Python 3.11 or newer and its standard library, run

```sh
python3 -B benchmarks/m3/incident-clocks/verify_incident.py
python3 -B benchmarks/m3/incident-clocks/test_incident.py -v
```
