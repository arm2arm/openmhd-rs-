# Periodic collisionless gravity

The `cosmology` crate advances equal- or variable-mass collisionless particles
in a periodic cube. The flat matter-plus-Lambda background uses
$H(a)=H_0\sqrt{\Omega_m/a^3+1-\Omega_m}$ and $a=1/(1+z)$.
The particle position $\boldsymbol{x}$ is comoving. The specific canonical
momentum is $\boldsymbol{q}=a\boldsymbol{v}_{\rm pec}$.

The code solves the periodic Poisson equation for the density contrast.
Writing $\boldsymbol{g}=-\nabla_x(a\Phi)$, the drift and kick integrate
$d\boldsymbol{x}/da=\boldsymbol{q}/(a^3 H)$ and
$d\boldsymbol{q}/da=\boldsymbol{g}/(a^2 H)$. Particle masses sum to
$3H_0^2\Omega_m L^3/(8\pi G)$ for box side $L$. Inputs use consistent length,
mass and velocity units. The example accepts peculiar velocities when
starting from initial conditions and restores the stored canonical momentum
when restarting from a synchronized snapshot.

Run the synchronized reference with

```sh
cargo run --release -p cosmology --example cosmology-box -- \
  INPUT BOX_LENGTH MESH_SIDE OMEGA_M H0 G INITIAL_A MAX_LOG_STEP EPOCHS OUTPUT
```

`EPOCHS` contains increasing output scale factors. The default uses
cloud-in-cell assignment and one shared logarithmic step cap. Each output
is a synchronized endpoint. `--threads N` selects a Rayon team.
`--gaussian-split-tsc EPS` selects the opt-in Gaussian force split with
triangular-shaped-cloud assignment and comoving spline softening. Its
smoothing length is 1.5 force cells and the direct correction extends to
the larger of eight smoothing lengths and the spline radius.

The controls cover periodic Poisson modes, analytic expansion and drift,
linear growth and refinement, softened pairs, coincident particles,
synchronized restart and the parallel force gather. The periodic
collisionless reference and the existing isolated-gravity and MHD drivers
have separate entry points and validation gates.

[Frozen C1 foundation source](https://github.com/arm2arm/openmhd-rs-/tree/5dafe52c39136caa2e362016ea2b46c51964e300/crates/cosmology)
