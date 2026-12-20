# Auxiliary positions and windings for W93–96

[Measurements](verification.json) · [Physical setup and cleaning](../b01-cleaning-w96-20261220/README.md)

All 24 endpoints matched the sealed positions and windings across the
W94 restart. The largest displacement error was 1.23425e−15 in
unit-box coordinates. The largest fraction of the allowed error was
0.5413%. Both the initial-velocity and the mass-weighted velocity
substitutions exceeded the tolerance at every endpoint in the batch.
The recorded windings changed twice. Intermediate positions and
the rest of the period remain unverified.

Odd-numbered nnewl2 jobs 7017–7063 each used one core after their
corresponding recorder. Job 7065 checked the 6,156 intervals from
the six W92 endpoints. Replay from the repository root.

```sh
python3 -B benchmarks/m2/alfven/cleaning/check_continuations.py tests/reference/m2c_oblique_wave 96 --parallel
```
