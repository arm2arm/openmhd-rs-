# Compression up to the last common epoch before the fold

All six moving-layer histories kept their gas and particle order
through a = 0.3990756424, just before the analytic cold fold at
0.4. They met the [work and entropy requirements](PROTOCOL.md).
The [matched fixed-grid histories](FIXED.md) have more integrated
heat at that epoch, even though some of their gas lost entropy.
Changing the velocity representation, the loads and the pressure
update together prevents attributing the difference to one term.
The comparison ends before the fold and cannot measure shock heating.

## Reversible compression

The [six short repeats](through-1.json) reproduced their original
records. The releases at [48](through-48.json) and [98](through-98.json)
reproduced the previous streams, including every gas load. The
three groups contain 9, 432 and 882 intervals. Their prefixes overlap.
There are 882 intervals in the six longest trajectories.

The largest absolute potential-work residual was 3.27 × 10⁻¹⁹
or less. The largest mechanical residual was below 1.32 × 10⁻¹⁹.
Over all boundaries the maximum departure of local P/ρ^γ from its
initial value, divided by that value, was below 2.45 × 10⁻¹⁵.
Total thermal energy stayed within 6.67 × 10⁻¹⁶ of the adiabatic
prediction in relative terms. The model fixes entropy by construction.
These checks test the calculation of reversible compression.

The table reports the end of the 384 clock runs. Densities and
pressures use the central pair of layers and [comoving units](../PROTOCOL.md).
The last column is the largest compressive velocity change within
one layer divided by its sound speed.

| Layers | Combined width | Density | Pressure | Least particle spacing | Largest jump / sound speed |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 16 | 0.0484366 | 0.109279 | 6.79602e−5 | 0.00482532 | 1.93534 |
| 32 | 0.0223229 | 0.133741 | 9.51638e−5 | 0.00194547 | 1.08092 |
| 64 | 0.0109688 | 0.142491 | 1.05764e−4 | 0.000914415 | 0.65954 |

The central region shrinks with resolution. On the same 16 mass
intervals the maximum absolute density difference at 384 fell
from 0.004356 for 16 versus 32 to 0.0004814 for 32 versus 64.
The clock difference on those intervals was at most 8.52 × 10⁻⁷.
The signed expansion defect persisted on every grid. At 64 layers
it summed to −5.3010 × 10⁻¹⁰ on the 192 clock and −1.3253 × 10⁻¹⁰
on the 384 clock. As in the [short study](../RESULTS.md), the
geometric and arithmetic scale-factor weights differ. The table
and work checks leave the raw defect in the record.

## Same volumes as the fixed gas

The [48](fixed-48.json) and [98](fixed-98.json) comparisons place
the moving layers in the same fixed slabs at the same epochs. The
numbers below use 32 slabs and the 384 clock. The endpoint labels
refer to the 192 clock. The first three errors sum absolute local
differences with the [specified weights](FIXED.md). The last
column is signed total material heat minus fixed heat, divided by
fixed heat.

| Endpoint | Fixed update | Density L1 | Pressure L1 | Mean absolute Δ log K | Signed heat |
| ---: | --- | ---: | ---: | ---: | ---: |
| 48 | Drift | 0.575% | 6.568% | 0.04032 | −0.685% |
| 48 | Limited linear | 1.170% | 4.682% | 0.01731 | −0.794% |
| 98 | Drift | 0.692% | 4.534% | 0.06391 | −1.167% |
| 98 | Limited linear | 1.247% | 3.995% | 0.04842 | −1.860% |

The pressure profiles moved closer while the heat totals moved
farther apart. Positive and negative differences between slabs
partly cancel. The original [entropy losses](../../shock-profile/README.md)
remain present. At the final epoch the gas mass below the entropy
bound was 11.36% for Drift and 16.10% for limited linear.

The initial pressure and density norms were below 1.5 × 10⁻¹⁴.
The initial momentum norm was already 0.03890 at 16 layers and
0.009382 at 32 because the velocity representations differ. Its
denominator is gas mass times 0.018. At the last epoch, kinetic
energy within slabs above the energy of the slab means was 30.50%
of material heat at 16 layers and 12.52% at 32. Counting this as
heat would change the 32-layer Drift comparison from −1.167% to
+11.21%. The reported pressure uses only thermal energy.

## Replay

The [material records](rows/provenance.json) include seven Rust
controls, five Python controls and eighteen histories on one
Linux build at `6568a5fbe8`. All six [volume controls](fixed-controls/provenance.json)
passed separately. From this directory use the following commands
to reconstruct all three releases and the matched volumes.

~~~sh
python3 -B precursor.py rows --through 98
python3 -B fixed.py rows --through 98
~~~
