# C1 implementation and analytic checks

The small periodic dark-matter calculation, its initial-condition
conventions and the analytic controls are in place. The
[matched nonlinear comparisons](HISTORY.md) still fail. No tolerance
or verdict in the original protocol changed.

## Matched inputs

The [archived 64³ protocol](https://github.com/arm2arm/openmhd-rs-/blob/3dc41ea7184cf5d8ea4db7c5df7478bfb4ce20af/tests/reference/c1_periodic_dark_matter/6542b4e3b/matched-box64-slurm/resolved-protocol.json)
pins GADGET-4 at `c64a4a2dd3c95fc97f3c1efb4b7287599ea9ea4b`.
All six histories use the same periodic 100 comoving Mpc/h box
with 262,144 equal-mass particles from a = 1/64 (z = 63) to a = 1.
The initial HDF5 and CSV SHA-256 digests, respectively, are

```text
6320653fbce034e18e0ddeb31b73f979038c6d4d92cd600d78e0763aa9b40191
64f32d501533103653e1f7a5e3faa00b6315d86aae81e889f27d714e9a61224d
```

The [snapshot importer](../gadget_snapshot.py) sorts the common IDs
and multiplies stored velocities by √a to obtain peculiar km/s.
Mass is in 10¹⁰ solar masses/h. The [periodic solver](../../../docs/C1_PERIODIC_DARK_MATTER.md)
uses comoving positions and stores q = a v_pec. The flat background
uses Ωm = 0.308, H₀ = 100 and G = 43.0187083681447 in these units.
Its kick and drift factors integrate 1/(a²H) and 1/(a³H) respectively.
The matched shared runs use maximum Δ ln a of 0.01 at 256³ and 512³
force resolution and 0.005 at 512³. These three settings do not give
converged power or group membership. The [late continuation](LATE.md)
tests local time error from one common state only.

## Analytic control replay on 27 December 2026 UTC

All 16 exact tests in [periodic_box.rs](../../../crates/cosmology/tests/periodic_box.rs)
passed on REANA at `1d7e6b3b46` in release mode. The [first five](../../../tests/reference/c1_nonlinear_clock/late-1d7e6b3b46/provenance.json)
were prerequisites for the late restart. The [remaining eleven](../../../tests/reference/c1_nonlinear_clock/foundation-1d7e6b3b46/provenance.json)
used the same binary. Each ran separately with two CPUs and 2 GiB.
The Fourier test measures the discrete oblique Poisson force. The
uniform lattice has zero force initially and free-streams across the
periodic boundary. The growth tests compare to independent integration
with the continuum or fixed-grid force response as appropriate.
The continuum test doubles the linear size of both the particle
lattice and the force mesh. The [late force comparison](late-force/RESULTS.md)
separately holds all particle positions fixed.

| Comparison | Coarse | Middle | Fine | Original rule |
| --- | ---: | ---: | ---: | --- |
| Continuum relative growth error, 8 and 16 cells at 48 steps | 0.038971 | — | 0.010085 | Fine below 0.03 and below 0.45 × coarse |
| Fixed-mesh relative growth error, 4, 8 and 16 steps | 0.0055158 | 0.0013896 | 0.00034808 | Decrease by more than three at each doubling and finish below 0.003 |

The [distributed solver](../treepm/distributed/README.md) has its own
reported MPI trajectory and timing evidence. These 16 tests use the
reference solver and do not establish its large-volume accuracy.
From the repository root, `python3 -B benchmarks/cosmology/replay_matched_boxes.py`
recomputes the archived failures. The output should include both failed
campaigns and 6/12 matched power bands at 64³.
