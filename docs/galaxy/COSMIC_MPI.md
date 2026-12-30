# Distributed cosmology with stars and one black hole

**30 December 2026.** A short, nonmagnetic, expanding box now exercises
moving gas cells, dark matter, stellar births, stellar gravity, one
gas-funded black hole and thermal feedback in a common MPI run. The
[activated case](../../benchmarks/cosmology/active-k08-clocks/README.md)
uses artificial initial conditions. It tests the coupling and rank
ownership. Resolved galaxy formation and large-scale performance of
this combination are open [C1–C3 work](../ROADMAP.md#cosmological-large-scale-structure-and-galaxy-formation).

## One step of the source-enabled box

```mermaid
flowchart TD
    A["Synchronized gas, dark matter, stars and optional central sink"] --> B["Agree on controls and stage a private trial"]
    B --> C["Choose outer endpoint from gravity, gas, seed epoch and growth bounds"]
    C --> D["Opening gravity kick"]
    D --> E["Gas flow on the Courant schedule"]
    D --> F["Dark drift and optional short-range pair substeps"]
    D --> G["Existing stars and sink drift to the outer endpoint"]
    E --> H["Joint TreePM solve and closing kick"]
    F --> H
    G --> H
    H --> I["On seeding, retain the potential minimum before new births"]
    I --> J["Local thermal G3, stellar births and owner transfer"]
    J --> K["Update the stellar aperture, gas donors and sink"]
    K --> L["Refresh gravity after any mass transfer and book binding once"]
    L --> M["Publish the accepted trial and synchronized clock report"]
```

The branches in the diagram describe numerical dependencies. They
do not assert concurrent hardware execution. The [outer update](../../crates/galaxy-sim/src/cosmic.rs)
uses comoving Mpc/h, masses in 10¹⁰ solar masses/h, canonical velocities
a × peculiar km/s and a periodic cube. The ideal gas has γ = 5/3. The
[stellar update](COSMIC_STARS.md) uses physical elapsed seconds. The
source split is first order. MPI divides the data, with Rayon for local
work. The [trial](../../crates/galaxy-sim/src/cosmic/stars.rs) keeps
failed transfers out of the accepted state.

| Component | Ownership and integration | Evidence |
|---|---|---|
| Gas | Each rank advances its own Voronoi cells, exchanging boundary data. G3 cooling, stellar draws, supernova heating and enrichment run on owners. | [Thermal control](../../benchmarks/cosmology/stellar-mpi/README.md) |
| Dark matter | The integrator uses slices of the global catalogue. TreePM redistributes work by position and uses distributed FFT slabs. Adaptive short-range pairs use the faster particle clock. | [Dark clocks and restart](../../benchmarks/cosmology/dark-blocks/README.md) |
| Stars | Birth order gives a consecutive global ID. Star n is sent once to rank n modulo P. Existing stars drift and kick on the outer clock. | [Stellar clock test](../../benchmarks/cosmology/stars-clocks/README.md) |
| Black hole | A [distributed potential query](../../benchmarks/cosmology/seed-mpi/README.md) locates one seed. Every rank holds the same orbit. Rank zero supplies the single gravity row and counts the sink once in global sums. | [Coupled seed and drift](../../benchmarks/cosmology/live-k08-mpi/README.md) |
| Accretion and feedback | Owners select the nearest 40 gas donors with the 41st distance defining the kernel. Once the host qualifies, the next interval uses the smaller of the Bondi and Eddington rates. | [Source controls](../../benchmarks/cosmology/k08/mpi/README.md) and [active feedback](../../benchmarks/cosmology/active-k08-clocks/README.md) |

Use `Universe::divided`, then `enable_divided_stars` and optionally
`enable_divided_k08` before advancing. Call the same method on every
rank. The default `step` uses the ordinary gravity clock.
`step_dark_blocks` adds short dark–dark substeps. It returns the actual
bin populations and pair kicks at synchronization. Gas gravity, the
mesh force, stars, the central orbit and transfers still synchronize
on the outer clock. The [MPI example](../../apps/openmhd-mpi/examples/cosmic-stars-mpi.rs)
is a benchmark driver. The file-based stellar driver remains serial.

## Evidence for scale

The [earlier source-free benchmark](../../benchmarks/cosmology/gas-box-ranks/README.md)
used 128³ gas cells and 128³ dark particles. For five steps it took
365.90 seconds per step on one process and 2.48 on 256 processes
across four nodes. Its reported speedup was 147.5 and peak memory
0.34 GB per process at 256. The 1,024-process run oversubscribed the
nodes and checked output identity only.

The new source tests launched real MPICH processes inside individual
REANA jobs. Distinct layouts agreed on the measured state. Their
containers reported one processor. No multi-node timing or efficiency
claim follows for the active configuration. Potential costs include
the additional dark mesh solve for bin selection, the extra potential
transform at seeding, the private trial, rank summaries, and gravity
refresh after mass exchange.

## Next milestones

1. **Test a resolved host.** Use a matched, asymmetric cosmological
   initial condition. Follow the same halo through time refinement and
   changes to mass resolution, softening, mesh size and opening angle.
   Record the competing seed minima and baryon, metal and feedback
   budgets. On the [repeating lattice](../../benchmarks/cosmology/seed-gap/README.md)
   the winning potential differed from its runner-up by one or two
   representable binary64 spacings. In a [serial control with one
   displaced particle](../../benchmarks/cosmology/seed-gap/asymmetric/README.md),
   both clocks chose the same seed and delivered the same total heat.
2. **Make the coupled run restartable and measure it on a cluster.**
   Persist distributed stellar records, draw keys, clocks, sink state
   and source budgets. Verify continuation across rank counts. Measure
   strong and weak scaling, memory, load imbalance and time in exchange,
   gravity, mesh updates, sources and I/O. Distributed stellar winds
   and cell refinement still need ownership and transfer tests.
3. **Close the physical prerequisites.** Complete the [dark matter
   checks](../ROADMAP.md#c1--periodic-dark-matter-cosmology) and
   [gas and magnetic checks](../ROADMAP.md#c2--gas-and-magnetic-fields-in-an-expanding-box).
   The separate moving-mesh MHD path still has [replicated state](../M3_SPARSE_HALOS.md).
   Resolve heating, work, magnetic divergence and clock synchronization
   before adding that path to the source box.
4. **Validate the population.** A single designated aperture cannot
   represent a black-hole population. Develop halo finding, multiple
   sinks and mergers with distributed ownership. Measure the cosmic
   star-formation-rate density, stellar mass versus halo mass and
   baryon accounting across resolution, followed by a matched zoom.

No roadmap box closes on the strength of the manufactured tests alone.
