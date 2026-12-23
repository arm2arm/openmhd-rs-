//! Growing gravitational wave in magnetized gas and cold particles on moving
//! irregular cells, against linear theory. See benchmarks/m4/jeans-wave.
use cosmology::{ComovingParticle, EntityId, ParticleId, ParticleMesh};
use mhd_core::{IdealGas, Vec3, cross, dot};
use mhd_vector_pot::benchmarks::harmonic::cell_harmonic;
use mhd_vector_pot::moving3::{
    CellState3, CoupledMethods3, FaceReconstruction3, InductionCorrection3,
    MagneticReconstruction3, Model3, PeriodicMhd3, Result, StepReport3, midpoint::MeshMotionLaw3,
};
use moving_mesh::parallel;
use moving_mesh::three_d::{
    Boundary3, CellRef3, Domain3, FaceKey3, Generator3, Image3, ValidatedGeometry3,
    kinetic::clock::DyadicClock3, operator_mesh::CellId,
};
use std::collections::{BTreeMap, BTreeSet};
use std::f64::consts::{PI, TAU};
use std::time::Instant;

/// One wavelength along (1, 1, 1) in the unit box. Code units, G = 1.
const WAVE: Vec3 = [1.; 3];
const GAMMA: f64 = 5. / 3.;
/// Mean density of each component.
const DENSITY: f64 = 1.;
/// Squared speed of the compressive wave without gravity. The magnetic case
/// takes half of it from the field.
const SPEED2: f64 = 0.2;
/// Initial density contrast of the gas. The contrast of the particles follows
/// from the growing eigenvector.
const CONTRAST: f64 = 1e-4;
/// Common velocity of gas and particles relative to the force grid.
const STREAM: Vec3 = [1., 0.5, -0.25];
const END: f64 = 0.3;
/// Two gas steps in each interval between kicks.
const STEPS_LEVEL: u8 = 1;
/// Bound on the nodes of all gas weights.
const NODES: usize = 1 << 27;

/// The growing solution: contrasts a e^{st} cos θ and r a e^{st} cos θ with
/// θ = k · (x − ut).
#[derive(Clone, Copy)]
struct Wave {
    k: f64,
    direction: Vec3,
    rate: f64,
    ratio: f64,
    pressure: f64,
    /// Uniform field across the wave vector.
    field: Vec3,
}

impl Wave {
    fn new(magnetic: bool) -> Self {
        let length = dot(WAVE, WAVE).sqrt();
        let k = TAU * length;
        let sound2 = if magnetic { 0.5 * SPEED2 } else { SPEED2 };
        let gravity = 4. * PI * DENSITY;
        // x'' = (gravity − k²c²) x + gravity y and y'' = gravity (x + y).
        let half = 0.5 * k * k * SPEED2;
        let rate2 = gravity - half + (half * half + gravity * gravity).sqrt();
        let size = if magnetic {
            (0.5 * SPEED2 * DENSITY).sqrt()
        } else {
            0.
        };
        Self {
            k,
            direction: WAVE.map(|x| x / length),
            rate: rate2.sqrt(),
            ratio: gravity / (rate2 - gravity),
            pressure: sound2 * DENSITY / GAMMA,
            field: [1., -1., 0.].map(|x| size * x / 2_f64.sqrt()),
        }
    }

    fn growth(&self, time: f64) -> f64 {
        CONTRAST * (self.rate * time).exp()
    }

    /// Phase in turns at `x`.
    fn turns(&self, x: Vec3, time: f64) -> f64 {
        dot(WAVE, x) - dot(WAVE, STREAM) * time
    }

    fn model(&self) -> Result<Model3> {
        Ok(Model3 {
            eos: IdealGas::new(GAMMA)?,
            mean_field: self.field,
            reference_velocity: STREAM,
            field_scale: 1.,
        })
    }

    /// Cell averages of density, velocity, pressure and field.
    fn gas(
        &self,
        g: &ValidatedGeometry3,
        i: CellRef3,
        time: f64,
    ) -> Result<(f64, Vec3, f64, Vec3)> {
        let turns = self.turns(g.cell(i)?.generator.position, time);
        let ([sine, cosine], volume) = cell_harmonic(g, i, WAVE, turns)?;
        let a = self.growth(time);
        let contrast = a * cosine / volume;
        let speed = -a * self.rate / self.k * sine / volume;
        Ok((
            DENSITY * (1. + contrast),
            std::array::from_fn(|k| STREAM[k] + speed * self.direction[k]),
            self.pressure * (1. + GAMMA * contrast),
            self.field.map(|b| b * (1. + contrast)),
        ))
    }

    fn state(&self, g: &ValidatedGeometry3, i: CellRef3) -> Result<(CellState3, Vec3)> {
        let cell = g.cell(i)?;
        let (density, velocity, pressure, field) = self.gas(g, i, 0.)?;
        let energy = pressure / (GAMMA - 1.)
            + 0.5 * density * dot(velocity, velocity)
            + 0.5 * dot(field, field);
        let momentum = velocity.map(|v| density * v);
        let conserved = [density, momentum[0], momentum[1], momentum[2], energy];
        let centroid =
            std::array::from_fn(|k| cell.generator.position[k] + cell.centroid_offset[k]);
        let sine = (TAU * self.turns(centroid, 0.)).sin();
        // curl(A sin θ) = k cos θ (direction × A), and A = B × direction / k.
        let size = self.growth(0.) * sine / self.k;
        let state = CellState3 {
            conserved: conserved.map(|q| q * cell.volume),
            potential: cross(self.field, self.direction).map(|a| size * a),
            phi: 0.,
        };
        Ok((state, field))
    }

    /// Position and velocity of the particle that starts from lattice point q.
    fn particle(&self, q: Vec3, time: f64) -> (Vec3, Vec3) {
        // θ is taken at the undisturbed place, where the stream cancels.
        let sine = (TAU * dot(WAVE, q)).sin();
        let shift = -self.ratio * self.growth(time) / self.k * sine;
        (
            std::array::from_fn(|k| q[k] + STREAM[k] * time + shift * self.direction[k]),
            std::array::from_fn(|k| STREAM[k] + self.rate * shift * self.direction[k]),
        )
    }
}

fn wrapped(x: Vec3) -> Vec3 {
    x.map(|x| {
        let y = x.rem_euclid(1.);
        if y == 1. { 0. } else { y }
    })
}

fn mix(mut z: u64) -> u64 {
    z = z.wrapping_add(0x9e37_79b9_7f4a_7c15);
    z = (z ^ (z >> 30)).wrapping_mul(0xbf58_476d_1ce4_e5b9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94d0_49bb_1331_11eb);
    z ^ (z >> 31)
}

fn lattice(n: usize, i: usize) -> Vec3 {
    [i / (n * n), i / n % n, i % n].map(|j| (j as f64 + 0.5) / n as f64)
}

/// Lattice points moved by at most 0.15 widths along each axis.
fn sites(n: usize) -> Vec<Generator3> {
    (0..n.pow(3))
        .map(|i| {
            let x = lattice(n, i);
            Generator3 {
                id: CellId::new(EntityId::new(401, i as u64 + 1)),
                position: std::array::from_fn(|k| {
                    let word = mix((i * 3 + k) as u64) >> 11;
                    let unit = word as f64 / (1_u64 << 53) as f64;
                    x[k] + 0.3 * (unit - 0.5) / n as f64
                }),
                winding: Image3::ZERO,
            }
        })
        .collect()
}

#[derive(Clone, Copy, PartialEq)]
enum Motion {
    Fixed,
    /// New site velocities from the flow in every interval.
    Flow,
    /// The stream with a prescribed shear.
    Shear,
}

struct Run {
    wave: Wave,
    motion: Motion,
    gas: PeriodicMhd3,
    points: Vec<Vec3>,
    particles: Vec<ComovingParticle>,
    mesh: ParticleMesh,
    /// Accelerations of gas and particles at the current time.
    forces: (Vec<Vec3>, Vec<Vec3>),
    potential: f64,
    faces: BTreeSet<FaceKey3>,
    changes: [usize; 2],
    gcl: f64,
    solve: f64,
    least: [f64; 2],
}

impl Run {
    fn new(wave: Wave, motion: Motion, n: usize) -> Result<Self> {
        let sites = sites(n);
        let speed = |x: Vec3| -> Vec3 {
            match motion {
                Motion::Fixed => [0.; 3],
                Motion::Flow => STREAM,
                Motion::Shear => {
                    std::array::from_fn(|k| STREAM[k] + 0.05 * (TAU * x[(k + 1) % 3]).sin())
                }
            }
        };
        let gas = PeriodicMhd3::from_conserved_integrals_with_projected_field(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
            sites
                .iter()
                .map(|g| (g.id, speed(g.position)))
                .collect::<BTreeMap<_, _>>(),
            wave.model()?,
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCompact,
                face: FaceReconstruction3::CompactCellAverages,
                correction: InductionCorrection3::MeshScaledResidualLattice,
                ..CoupledMethods3::default()
            },
            |g, i| wave.state(g, i),
        )?;
        // One particle per force node, so that the undisturbed lattice has a
        // uniform density on the force grid wherever the stream carries it.
        let side = 2 * n;
        let points: Vec<_> = (0..side.pow(3)).map(|i| lattice(side, i)).collect();
        let particles = points
            .iter()
            .enumerate()
            .map(|(i, &q)| {
                let (x, v) = wave.particle(q, 0.);
                let id = ParticleId::new(EntityId::new(402, i as u64 + 1));
                let mass = DENSITY / points.len() as f64;
                ComovingParticle::from_canonical_momentum(id, mass, wrapped(x), v)
            })
            .collect::<std::result::Result<Vec<_>, _>>()?;
        let faces = keys(&gas);
        let mut run = Self {
            wave,
            motion,
            gas,
            points,
            particles,
            mesh: ParticleMesh::new(side, 1.)?,
            forces: (Vec::new(), Vec::new()),
            potential: 0.,
            faces,
            changes: [0; 2],
            gcl: 0.,
            solve: 0.,
            least: [f64::INFINITY; 2],
        };
        run.gravity()?;
        Ok(run)
    }

    fn gravity(&mut self) -> Result<()> {
        let g = self.gas.geometry();
        let mass: Vec<f64> = self.gas.cells().iter().map(|c| c.conserved[0]).collect();
        let weights = self.mesh.volume_cic(g, NODES)?;
        let found = weights.forces(g, &mass, &self.particles, 1.)?;
        let energy = weights.energy(g, &mass, &self.particles, 1.)?;
        // The self terms of the clouds stay in. Without them the energy of the
        // moving lattice would change with its offset from the grid.
        self.potential = energy.deposited;
        self.forces = (found.gas, found.particles);
        Ok(())
    }

    fn move_particles(&mut self, kick: f64, drift: f64) -> Result<()> {
        for (p, a) in self.particles.iter_mut().zip(&self.forces.1) {
            let v: Vec3 = std::array::from_fn(|k| p.canonical_momentum()[k] + kick * a[k]);
            let x = std::array::from_fn(|k| p.position()[k] + drift * v[k]);
            *p = ComovingParticle::from_canonical_momentum(p.id(), p.mass(), wrapped(x), v)?;
        }
        Ok(())
    }

    fn check(&mut self, report: &StepReport3) -> Result<()> {
        for stage in [&report.predictor, &report.corrector] {
            self.gcl = self.gcl.max(stage.max_gcl_residual);
            self.solve = self.solve.max(stage.solve.true_residual);
            self.least[0] = self.least[0].min(stage.min_density);
            self.least[1] = self.least[1].min(stage.min_pressure);
        }
        if self.gcl <= 1e-12 && self.solve <= 1e-9 && self.least.iter().all(|&x| x > 0.) {
            Ok(())
        } else {
            Err("volume, solve or positivity check failed".into())
        }
    }

    fn count(&mut self) {
        let next = keys(&self.gas);
        self.changes[0] += next.difference(&self.faces).count();
        self.changes[1] += self.faces.difference(&next).count();
        self.faces = next;
    }

    /// Kick, move gas and particles, renew the forces and kick again.
    fn advance(&mut self, end: f64) -> Result<()> {
        let origin = self.gas.time();
        let step = end - origin;
        self.gas.kick_synchronized_mhd(&self.forces.0, 0.5 * step)?;
        if self.motion == Motion::Fixed {
            let parts = 1usize << STEPS_LEVEL;
            for k in 1..=parts {
                let target = origin + step * k as f64 / parts as f64;
                let target = if k == parts { end } else { target };
                let report = self.gas.step(target - self.gas.time())?;
                self.check(&report)?;
            }
        } else {
            let clock = DyadicClock3::new(origin, step, 1.)?;
            if self.motion == Motion::Flow {
                let law = MeshMotionLaw3::CentroidRegularized;
                self.gas = self.gas.with_midpoint_velocity(clock, law)?.0;
            }
            let mut reports = Vec::new();
            let mut branch = self.gas.sampled_coarse_branch(STEPS_LEVEL, clock)?;
            while let Some(step) = branch.advance()? {
                reports.push(step.report);
            }
            self.gas = branch.finish()?;
            for report in &reports {
                self.check(report)?;
            }
            self.count();
        }
        self.move_particles(0.5 * step, step)?;
        self.gravity()?;
        self.gas.kick_synchronized_mhd(&self.forces.0, 0.5 * step)?;
        self.move_particles(0.5 * step, 0.)
    }

    /// Mass, momentum and the energy of gas and particles without the potential.
    fn totals(&self) -> [f64; 5] {
        let mut sum = [0.; 5];
        for c in self.gas.cells() {
            for (s, q) in sum.iter_mut().zip(c.conserved) {
                *s += q;
            }
        }
        for p in &self.particles {
            let v = p.canonical_momentum();
            let row = [1., v[0], v[1], v[2], 0.5 * dot(v, v)];
            for (s, q) in sum.iter_mut().zip(row) {
                *s += p.mass() * q;
            }
        }
        sum
    }

    /// Volume or mass weighted L1 differences from linear theory, each over
    /// the amplitude that the wave has now: gas density, velocity, pressure
    /// and field, particle displacement and velocity.
    fn errors(&self) -> Result<[f64; 6]> {
        let (g, w, time) = (self.gas.geometry(), &self.wave, self.gas.time());
        let size = |x: Vec3| dot(x, x).sqrt();
        let less = |x: Vec3, y: Vec3| std::array::from_fn(|k| x[k] - y[k]);
        let a = w.growth(time);
        let rows = parallel::map(g.cells().len(), |i| -> Result<[f64; 5]> {
            let exact = w.gas(g, g.cell_ref(i)?, time)?;
            let (q, v) = (&self.gas.primitives()[i], g.cells()[i].volume);
            Ok([
                v * (q.density - exact.0).abs() / DENSITY,
                v * size(less(q.velocity, exact.1)) * w.k / w.rate,
                v * (q.pressure - exact.2).abs() / (GAMMA * w.pressure),
                v * size(less(q.magnetic, exact.3)),
                v,
            ])
        })
        .into_iter()
        .collect::<Result<Vec<_>>>()?;
        let sum = |k: usize| rows.iter().map(|r| r[k]).sum::<f64>();
        let volume = sum(4);
        let field = size(w.field);
        let scale = w.k / (w.ratio * self.points.len() as f64);
        let (mut shift, mut speed) = (0., 0.);
        for (&q, p) in self.points.iter().zip(&self.particles) {
            let (x, v) = w.particle(q, time);
            let gap: Vec3 = less(p.position(), x);
            shift += scale * size(gap.map(|d| d - d.round()));
            speed += scale / w.rate * size(less(p.canonical_momentum(), v));
        }
        Ok([
            sum(0) / volume / a,
            sum(1) / volume / a,
            sum(2) / volume / a,
            if field > 0. {
                sum(3) / volume / a / field
            } else {
                0.
            },
            shift / a,
            speed / a,
        ])
    }
}

fn keys(gas: &PeriodicMhd3) -> BTreeSet<FaceKey3> {
    gas.geometry().faces().iter().map(|f| f.key).collect()
}

fn run(args: &[String]) -> Result<()> {
    let [kind, n, motion, intervals, threads] = args else {
        return Err("expected gas|magnetic N fixed|flow|shear INTERVALS THREADS".into());
    };
    let wave = Wave::new(match kind.as_str() {
        "gas" => false,
        "magnetic" => true,
        _ => return Err("unknown wave".into()),
    });
    let motion = match motion.as_str() {
        "fixed" => Motion::Fixed,
        "flow" => Motion::Flow,
        "shear" => Motion::Shear,
        _ => return Err("unknown motion".into()),
    };
    let (n, intervals): (usize, usize) = (n.parse()?, intervals.parse()?);
    println!("JEANS {}", args[..4].join(" "));
    println!("RATE {:.12} RATIO {:.12}", wave.rate, wave.ratio);
    parallel::with_threads(threads.parse()?, || -> Result<()> {
        let mut run = Run::new(wave, motion, n)?;
        let (before, potential) = (run.totals(), run.potential);
        let show = |run: &Run, index: usize, seconds: f64| -> Result<()> {
            let now = run.totals();
            let energy = now[4] - before[4] + run.potential - potential;
            let momentum = (1..4)
                .map(|k| (now[k] - before[k]).abs())
                .fold(0., f64::max);
            let row = run.errors()?.map(|e| format!("{e:.8e}")).join(" ");
            println!("ERROR {index} {:.17e} {row}", run.gas.time());
            println!(
                "BUDGET {index} {:.8e} {:.8e} {:.3e} {:.3e} {} {} {seconds:.2}",
                energy,
                run.potential - potential,
                momentum / before[0],
                (now[0] - before[0]).abs() / before[0],
                run.changes[0],
                run.changes[1],
            );
            Ok(())
        };
        show(&run, 0, 0.)?;
        for index in 1..=intervals {
            let clock = Instant::now();
            let end = if index == intervals {
                END
            } else {
                END * index as f64 / intervals as f64
            };
            run.advance(end)?;
            show(&run, index, clock.elapsed().as_secs_f64())?;
        }
        println!(
            "CHECK {:.3e} {:.3e} {:.8e} {:.8e}",
            run.gcl, run.solve, run.least[0], run.least[1]
        );
        println!("END {intervals}");
        Ok(())
    })?
}

fn main() -> Result<()> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}

#[test]
fn growing_mode_solves_the_two_fluid_equations() {
    for magnetic in [false, true] {
        let w = Wave::new(magnetic);
        let gravity = 4. * PI * DENSITY;
        let (x, y) = (1., w.ratio);
        let gas = (gravity - w.k * w.k * SPEED2) * x + gravity * y;
        let cold = gravity * (x + y);
        assert!((gas - w.rate * w.rate * x).abs() < 1e-12 * gravity);
        assert!((cold - w.rate * w.rate * y).abs() < 1e-12 * gravity);
        let speed2 = GAMMA * w.pressure / DENSITY + dot(w.field, w.field) / DENSITY;
        assert!((speed2 - SPEED2).abs() < 1e-15);
        assert!(dot(w.field, w.direction).abs() < 1e-15);
    }
}
