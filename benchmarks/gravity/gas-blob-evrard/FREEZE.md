# Frozen Evrard-style periodic collapse

The historical 100-cell product-plane run remains a separate experiment. This registration covers 100 persistent moving three-dimensional Voronoi owners with generator positions frozen in [sites.txt](sites.txt). The short qualification ends at `t=0.2`. The dependent, bounded long case ends at `t=3`, with output every 0.025 dynamical units and a sample at `t=0.8`. [The machine-readable registration](registration.json) records the inputs and gates.

## Initial conditions and boundaries

The isolated adiabatic SPH reference is the GADGET-4 `G2-gassphere` example and Springel (2005), section 6.2. It starts at rest with `G=M=R=1`, gamma 5/3, specific thermal energy 0.05, and a spherical density proportional to 1/r. The comparison uses infall, compressional heating, bounce, and an outward shock. The paper compares density, radial velocity and entropy at 0.8 against a high-resolution radial PPM result. [GADGET-4 example](https://wwwmpa.mpa-garching.mpg.de/gadget4/10_examples/#adiabatic-collapse-of-a-gas-sphere), [GADGET-2 paper §6.2](https://academic.oup.com/mnras/article/364/4/1105/1042826).

The periodic cube is 4 cloud radii across. The cloud has an additive density proportional to 1/max(r,0.05) for r<1. The initialization assigns each interior midpoint of a 64³ lattice on the enclosing radius-one cube to its nearest periodic generator. It normalizes the accumulated cloud masses to 1 and adds uniform gas density 0.0001 over the cube, including inside the cloud. The pedestal mass is 0.0064 cloud masses. Boundary cells genuinely mix portions of the cloud and ambient medium. The 68 initial cloud sites stratify the enclosed mass coordinate r² and the direction with small deterministic jitters. The 32 exterior sites are selected by periodic farthest-point sampling over fixed candidates outside r=1.12. [Site construction](sites.py).

At mu=2.33, radius 0.1 pc, and 1000 K, the ideal-gas relation is `(gamma-1)u = k_B T/(mu m_H)`. Taking u=0.05 GM/R determines M=2469.6406009 solar masses with G=6.67430e-11, solar mass 1.98847e30 kg, pc 3.085677581491367e16 m, k_B=1.380649e-23 and hydrogen mass 1.6735575e-27 kg. One time unit is 9487.299 years. The pilot covers about 1897 years and the endpoint about 28,462 years. Gravity uses the 32³ periodic CIC particle-mesh solver with each cell mass deposited at its wrapped Voronoi centroid and force interpolated there. Its periodic mean is removed in the Fourier solve. The finite-resolution mesh force, periodic images, finite-volume averaging, density cap and ambient gas differ from the isolated SPH reference.

## Integration and measurements

The zero-field, total-energy gas uses the supported limited-linear reconstructed, pressure-blended HLL/HLLD flux with its normal signal-weighted face completion. Each macro window uses the post-half-kick local gas velocity of its own generator throughout the affine window. No centroid velocity correction is applied. The window is bounded by the previous stage CFL fraction, maximum duration, gravity and generator drift limits based on twice the nearest-face distance, and the next output time. A certified smooth interval can advance in one Heun step. A smooth rejection is recorded and routed through indexed face topology and the native level-8 certified event branch on that same trajectory. The event branch requires positive physical Riemann samples for its compulsory face witnesses. The native positivity, CFL, topology, projection and GCL guards apply. Each end kick reevaluates PM gravity on the new masses and centroids. Momentum increments are m g dt and energy increments are the kinetic change, equivalent to m g dt dot v_mid. The external diagnostic ledger compares this work to the measured gas energy increase and subtracts the source impulse from the momentum budget.

Require 100 persistent owners and positive volumes at every observed stage, at least 90 non-six-face owners and at least 95 percent oblique faces in sampled states, correct setup temperature and initial mass, positive gas density, pressure and temperature, the registered GCL and conservation maxima, and an actual certified change in the paired periodic face-key inventory. The pilot must also exhibit generator drift and at least the registered inward speed and central temperature increase. Sampled cell quantities use the physical 3D cells. The budget reports the running extrema from both hydrodynamic stages and the kicks. GCL is the maximum corrected relative swept-volume defect reported by the native scheme. The gas energy budget is distinct from a discretized PM potential-energy conservation test.

Radial profiles group cells by minimum-image centroid radius at width 0.2. Density and pressure use cell-volume weights, while radial velocity, temperature and entropy proxy P/rho^gamma use cell-mass weights. Infall and heating use the centroid-selected r<1 envelope and r<0.45 core. The long bounce candidate requires an outward central mean after resolved infall, and central heating. The outward shock candidate requires inner-to-outer compression, pressure and entropy increases, a progressing radius at three sample times, and a supersonic apparent front relative to the upstream gas. This coarse shell diagnostic can identify a candidate. A matched reference shock would require direct comparison and resolution evidence.

## Execution

Run the build and initial-state preflight, then submit the pilot on its own REANA workflow. Preserve failures, partial stdout and the latest complete archived state. The long workflow requires the same pinned binary, a passing pilot and a linear pilot-throughput estimate within 2700 s. The hard wall limits exclude queue and build and are 900 s for the pilot and 3600 s for the long case. Queueing may extend actual completion. Long-run cost can also increase as the cloud contracts.

```sh
packet=benchmarks/gravity/gas-blob-evrard
dir=/absolute/path/to/evrard-reana
stem=gas-blob-evrard-v1-20261211
python3 "$packet/reana.py" "$dir" "$stem" build
python3 "$packet/reana.py" "$dir" "$stem" pilot
python3 "$packet/check.py" "$dir/pilot/outputs/stdout.txt" > "$dir/pilot/verdict.json"
python3 "$packet/reana.py" "$dir" "$stem" long
python3 "$packet/check.py" "$dir/long/outputs/stdout.txt" > "$dir/long/verdict.json"
```
