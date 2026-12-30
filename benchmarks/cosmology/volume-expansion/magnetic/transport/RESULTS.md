# Work on moving magnetic volumes

The **absolute energy residual fell by factors of 305 to 1,226** in
the four-step comparisons. In the expanding guide case, the residual
went from +1.30394 × 10⁻¹⁰ to −1.09175 × 10⁻¹³. An independent
gravity replay traces nearly all the remainder to dark matter
interacting with itself through the particle mesh.

The new source is opt-in. It keeps both reciprocal momentum impulses
and changes the gas energy supplied at closing. It took about twice as
long on these small cases. The original [work discrepancy](../RESULTS.md)
remains on record. These results establish a gas work identity on
short synchronized histories. C2 remains open.

![Absolute energy residuals after four steps with the two source policies](work.svg)

## Comparison at the same drift time

Use the [registered protocol](PROTOCOL.md) with 27 moving magnetic
Voronoi cells, 27 particles, 30³ PM and direct integrated short
interactions. The [full comparison](comparison.json) includes
the warm uniform controls, the offset seed and a transverse velocity
perturbation in the expanding guide. Every run ends at drift 1/1024.
The signed energy residual in supercomoving box units is

    Δ(E*gas + Kdm + aU) − Σ [ (U₀+U₁) Δa/2 + W_B ].

| Background and field | Kinetic, 4 steps | Volume, 2 steps | Volume, 4 steps | Absolute reduction at 4 |
|---|---:|---:|---:|---:|
| Static zero | +5.33979e−10 | −1.74583e−12 | −1.74599e−12 | 306× |
| Static guide | +5.31976e−10 | −1.74583e−12 | −1.74599e−12 | 305× |
| Expanding zero | +1.33860e−10 | −1.09160e−13 | −1.09175e−13 | 1,226× |
| Expanding guide | +1.30394e−10 | −1.09160e−13 | −1.09175e−13 | 1,194× |
| Expanding guide, three-axis flow | +7.83735e−11 | −1.09186e−13 | −1.09209e−13 | 718× |

The smaller residual **grew slightly** on halving the step, by
0.0095% to 0.0212%. The four new uniform controls stayed within
2.59 × 10⁻¹⁹. No resolution, long-term or speed qualification follows.

## How much work each term supplies

The [new interaction](../../../../../crates/cosmology/src/mesh/volume/between.rs)
evaluates both configurations on each other's actual polyhedra. The
[gas update](../../../../../crates/cosmology/examples/volume_expansion/magnetic/transport.rs)
uses these gathers for volume displacement and shape changes, then
splits each mass transfer's potential difference equally between the
two adjacent owners. It subtracts the opening work before applying
the closing source. It never uses the measured global energy residual
to change a cell. In the two four-step expanding guide runs the
integrated works are

| Component | Offset | Three-axis flow |
|---|---:|---:|
| Gas kinetic impulse work on this path | +3.30132e−10 | +3.30306e−10 |
| Motion and deformation | +2.28984e−10 | +2.28760e−10 |
| Mass exchange through faces | −2.93531e−11 | +2.30652e−11 |
| Gas work applied, motion plus exchange | +1.99631e−10 | +2.51825e−10 |
| Binding work from particle motion | +4.47212e−13 | +4.47256e−13 |
| Particle kinetic impulse work | +3.38037e−13 | +3.38047e−13 |

Across the 38 intervals with the new source, the largest difference
between gas plus particle **binding** work and −ā ΔU was 1.02 × 10⁻¹⁹
or less. The [independent point replay](points.json) reconstructs the
integrated CIC assignment, spectral acceleration, changing diagonal
and kinetic work. The [source split](sources.json) further separates
the two matter distributions acting on the particles.

For the four-step expanding offset guide, the long-range work residual
was −1.09428 × 10⁻¹³ from dark sources and +2.51715 × 10⁻¹⁶ from gas
sources. The inferred short residual was +9.79 × 10⁻¹⁹. The latter
includes reconstruction error. The point-only PM kinetic contribution
was 2.93286 × 10⁻¹³ for a binding work of 4.02714 × 10⁻¹³. The next
force comparison can therefore isolate point deposition, self subtraction
and the spectral gradient before changing gas physics again.

## Pressure, entropy and the magnetic field

The table gives the difference between the two energy policies at the
same endpoint, volume minus kinetic. The pressure column is the largest
absolute relative difference over owners. The last column counts cells
whose specific log entropy log(P/ρ^γ) fell over the history, by fixed
owner ID. Total heat is Σ PV/(γ−1).

| Four steps | Δ total heat | Δ mass-weighted log entropy | Pressure | Negative owners, kinetic → volume |
|---|---:|---:|---:|---:|
| Static zero | −5.361e−10 | +6.263e−8 | 2.713e−5 | 9 → 0 |
| Static guide | −5.341e−10 | +6.487e−8 | 2.713e−5 | 9 → 9 |
| Expanding zero | −1.341e−10 | +1.568e−8 | 6.784e−6 | 9 → 0 |
| Expanding guide | −1.306e−10 | +1.896e−8 | 6.789e−6 | 9 → 9 |
| Expanding guide, three-axis flow | −7.879e−11 | +6.808e−8 | 1.278e−5 | 1 → 0 |

In the expanding offset guide the worst owner entropy decrease changed
from −7.19804 × 10⁻⁶ to −4.07889 × 10⁻⁷. The signed difference between
integrated volume and kinetic source work on this path was −1.30500 × 10⁻¹⁰.
Summing the absolute differences over owners and steps gave 4.46987 × 10⁻⁹.
The substantial cancellation and mass flux through each cell leave the
local heating accuracy and the half-share choice open.

In the four-step three-axis case the largest generator shifts in x, y
and z were 4.19434 × 10⁻⁵, 2.58678 × 10⁻⁵ and 1.67788 × 10⁻⁵.
The comoving field departed from its initial value by up to
6.91734 × 10⁻⁶. The expansion term contributed 7.28820 × 10⁻⁸ and
the drifts added 1.69362 × 10⁻¹² to magnetic energy. With the new
source, the final reconstructed B* differed from the kinetic run by at
most 7.482 × 10⁻¹² in Euclidean norm per owner. The induction target
differed from the reconstructed curl by up to 2.902 × 10⁻⁷.

The three maxima of V^(1/3) |div B*| / √a in that volume run were
1.593 × 10⁻¹⁰ for the least-squares trace, 6.306 × 10⁻¹¹ for arithmetic
face flux and 2.677 × 10⁻⁷ for limited face flux. The original offset
guide has maxima below 5.24 × 10⁻²¹ on the same clock. Its symmetry
hides much of the divergence signal. The extra perturbation still uses
product faces. Skew polyhedra were exercised in the crossed-gravity
controls only.

## Verification and cost

On 30 December 2026 UTC, **37 controls and 20 histories** passed in
57 independent REANA workflows. The 10 four-step midpoint restarts
matched all subsequent native records and final checkpoint bytes.
All four original kinetic histories reproduced every numerical field
of the [December 27 rows](historical.json). The state and restart
digests changed because the native envelope includes the executable
identity. Timing and memory also differed. When reducing all 12 old
histories again, three derived norms in the expanding uniform guide
changed in the last bit, by at most 1.21 × 10⁻³⁵. The raw archived
rows passed their original hashes.

Across all 80 endpoints the minimum pressure was above 6.386 × 10⁻⁴.
The largest combined momentum and net force norms were below
2.52 × 10⁻¹⁹ and 5.62 × 10⁻¹⁹. The largest relative geometric
conservation error was below 1.13 × 10⁻¹⁵. The new interaction cost
at most 83,841,854 additional charged evaluations per interval.
Four-step runs including restart took 112.3–113.3 s with the new source
and 56.4–57.1 s with the original. Peak RSS reached 38,452 KiB.

See [build, archive and replay instructions](REPLAY.md). These are
serial reference calculations. Short nonlinear collapse, entropy through
shocks, arbitrary mesh changes, mixed clocks, distributed ownership and
the full cosmological use case remain outside this measurement.
