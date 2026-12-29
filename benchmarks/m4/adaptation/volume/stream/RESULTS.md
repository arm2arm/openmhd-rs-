# Rebuilding gas weights reproduces all 35 force evaluations

All seven [paired comparisons](PROTOCOL.md) passed. Every ordered
acceleration digest, node and entry total, net force and live step
record matched the cached path. The largest absolute component of
the net force was 1.69 × 10⁻¹⁴. The streaming path is opt-in. The
storage reduction costs four integration passes per force evaluation,
one for mass and one for each component of the gather.

## Edits and mixed clocks

Across 16 live intervals, all 16 gas and particle checkpoint hashes
matched. Minimum pressure exceeded 0.99786. The geometric conservation
residual stayed below 2.87 × 10⁻¹⁵, projection below 9.76 × 10⁻¹² and
summed absolute kick-work error below 1.22 × 10⁻¹⁶.
With edits on a 16³ force grid, the peak number of occupied gas weights
fell from 16,853 to 3,359 in at most six batches per pass. The force
time over eight kicks increased from 18.27 to 91.13 ms. The high-water
resident size barely changed, from 87,400 to 87,420 KiB.

## Nonuniform static Cartesian products

Each row uses N³ gas cells, N³ particles and a (2N)³ force mesh.
The pairs of values are cached followed by streamed. Times cover
assignment, force and gathering. RSS is the whole-process high-water
mark.

| N | Stream batches per pass | Peak occupied weights | RSS in KiB | Force time in ms |
| ---: | ---: | ---: | ---: | ---: |
| 8 | 9 | 27,000 / 3,660 | 10,712 / 9,976 | 2.92 / 21.33 |
| 16 | 68 | 247,066 / 3,936 | 34,828 / 30,624 | 31.43 / 123.35 |
| 32 | 513 | 2,000,376 / 4,040 | 229,192 / 202,340 | 140.94 / 1,254.58 |

At N = 32 the unwrapped node bound fell from 2,097,152 to 4,096,
while the measured RSS fell by 11.7% and the force took 8.90 times
as long. Geometry, the mesh fields and FFT scratch still consume
memory. These are individual timings on separate workers. They do
not establish a performance trend. Force identity tests the storage
schedule only. The changing-mesh comparison still needs expansion,
reciprocal short-range forces and an independent physical accuracy
check.

## Replay

The [48 REANA receipts](rows/provenance.json) include 30 Rust and four
Python controls before the 14 independent measurements. All completed
successfully. The locked solver came from revision `21973da52e`.
Run `python3 -B inspect_stream.py rows` here to reconstruct
[the full comparison](results.json) including all resource measurements.
