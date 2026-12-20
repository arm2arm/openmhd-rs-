# Auxiliary positions and windings for W89–92

[Measurements](verification.json) · [Physical setup and cleaning](../b01-cleaning-w92-20261220/README.md)

All 24 endpoints matched the sealed positions and windings.
The largest displacement error was 1.77576e−15 in unit-box coordinates.
The largest fraction of the allowed error was 0.7763%. Both the
initial-velocity and the mass-weighted velocity substitutions exceeded
the tolerance at every endpoint in this batch. The accumulated change
in winding was zero. Intermediate positions and the rest of the period
remain unverified.

Even-numbered nnewl2 jobs 6716–6762 followed their respective recorder
jobs on one core each. Job 6765 checked the 6,162 intervals from the
six W88 endpoints. Replay the checks from the repository root.

```sh
python3 -B benchmarks/m2/alfven/cleaning/check_continuations.py tests/reference/m2c_oblique_wave 92 --parallel
```
