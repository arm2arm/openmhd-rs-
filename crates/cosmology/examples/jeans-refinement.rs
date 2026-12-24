//! Nonlinear gravitational wave in gas and cold particles on cells that split
//! and merge while the wave passes. See benchmarks/m4/jeans-refinement.
use cosmology::{ComovingParticle, EntityId, ParticleId, ParticleMesh, VolumeKickBins};
use mhd_core::{IdealGas, Primitive, Vec3, cross, dot};
use mhd_vector_pot::benchmarks::harmonic::cell_harmonic;
use mhd_vector_pot::moving3::{
    CellAction3, CellState3, CoupledMethods3, FaceReconstruction3, InductionCorrection3,
    MagneticReconstruction3, Model3, PeriodicMhd3, Result, StepReport3, midpoint::MeshMotionLaw3,
};
use moving_mesh::parallel::{self, peers};
use moving_mesh::three_d::{
    Boundary3, CellGeometry3, CellRef3, Domain3, ValidatedGeometry3, kinetic::clock::DyadicClock3,
    operator_mesh::CellId,
};
use std::collections::BTreeMap;
use std::f64::consts::TAU;
use std::time::Instant;

#[path = "jeans_wave/plane.rs"]
mod plane;
#[path = "jeans_wave/setup.rs"]
mod setup;
use plane::{DENSITY, Labels, Plane, Profile, evaluate};
use setup::{keys, lattice, sites, wrapped};

const GAMMA: f64 = 5. / 3.;
/// Initial state and duration of one kind of run. Code units, G = 1.
#[derive(Clone, Copy)]
struct Case {
    /// Wavelengths in the unit box along each axis.
    wave: Vec3,
    /// Direction of the field, across the wave.
    across: Vec3,
    /// Squared speed of the compressive wave without gravity.
    speed2: f64,
    /// Part of it from a field across the wave.
    field: f64,
    /// Initial contrast of the gas on the growing eigenvector.
    contrast: f64,
    end: f64,
    /// Cold particles with the mean density of the gas.
    cold: bool,
}

const WAVE_CASE: Case = Case {
    wave: [1.; 3],
    across: [1., -1., 0.],
    speed2: 0.2,
    field: 0.,
    contrast: 0.09,
    end: 0.3,
    cold: true,
};

impl Case {
    fn new(kind: &str) -> Result<Self> {
        Ok(match kind {
            "gas" => WAVE_CASE,
            "magnetic" => Self {
                field: 0.5,
                ..WAVE_CASE
            },
            // The gas collapses alone to 3.3 times the mean density. Later the
            // kinetic energy of the infall exceeds the thermal energy so far
            // that its error can exhaust the pressure.
            // The longest wave of the box, so that its Jeans length spans the
            // most cells.
            "collapse" => Self {
                wave: [1., 0., 0.],
                across: [0., 1., 1.],
                speed2: 0.075,
                field: 0.5,
                contrast: 0.1,
                end: 0.735,
                cold: false,
            },
            _ => return Err("expected gas, magnetic or collapse".into()),
        })
    }
}

const STREAM: Vec3 = [1., 0.5, -0.25];
const NODES: usize = 1 << 28;
/// Labels and step of the reference.
const LABELS: usize = 144;
const REFERENCE_STEP: f64 = 1e-3;
/// Cells per Jeans length at fixed sound speed: volume times density^1.5,
/// over the mean cell volume. Split above the first and merge below the second.
const HEAVY: f64 = 1.2;
const LIGHT: f64 = 0.6;
/// Part of the stability limit used by the collapse.
const PACE: f64 = 0.7;
/// Rebuilds in one interval.
const PASSES: usize = 4;

struct Wave {
    /// Wavelengths along each axis.
    count: Vec3,
    direction: Vec3,
    k: f64,
    field: Vec3,
    labels: Labels,
}

impl Wave {
    fn new(case: Case) -> Self {
        let length = dot(case.wave, case.wave).sqrt();
        let k = TAU * length;
        let sound2 = (1. - case.field) * case.speed2;
        let gravity = 2. * TAU * DENSITY;
        let half = 0.5 * k * k * case.speed2;
        let (rate2, cold) = if case.cold {
            let rate2 = gravity - half + (half * half + gravity * gravity).sqrt();
            (rate2, case.contrast * gravity / (rate2 - gravity))
        } else {
            (gravity - 2. * half, 0.)
        };
        let field2 = (case.speed2 - sound2) * DENSITY;
        let plane = Plane {
            length: 1. / length,
            gamma: GAMMA,
            pressure: sound2 * DENSITY / GAMMA,
            magnetic: 0.5 * field2,
            cold: case.cold,
        };
        Self {
            count: case.wave,
            direction: case.wave.map(|x| x / length),
            k,
            field: case.across.map(|x| x * (0.5 * field2).sqrt()),
            labels: Labels::new(plane, LABELS, case.contrast, cold, rate2.sqrt()),
        }
    }

    /// Phase in turns.
    fn turns(&self, x: Vec3) -> f64 {
        dot(self.count, x) - dot(self.count, STREAM) * self.labels.time
    }

    /// Conserved integrals of the reference over one cell, and its mean field.
    fn cell(&self, p: &Profile, g: &ValidatedGeometry3, i: CellRef3) -> Result<([f64; 5], Vec3)> {
        let turns = self.turns(g.cell(i)?.generator.position);
        let mut row = [0.; 3];
        for m in 1..p.density.len() {
            let ([sine, cosine], _) =
                cell_harmonic(g, i, self.count.map(|k| k * m as f64), turns * m as f64)?;
            row[0] += p.density[m] * cosine;
            row[1] += p.momentum[m] * sine;
            row[2] += p.energy[m] * cosine;
        }
        let volume = g.cell(i)?.volume;
        let mass = DENSITY * volume + row[0];
        let along = dot(STREAM, self.direction);
        let energy =
            p.energy[0] * volume + row[2] + row[1] * along + 0.5 * mass * dot(STREAM, STREAM);
        let momentum: Vec3 = std::array::from_fn(|k| mass * STREAM[k] + row[1] * self.direction[k]);
        Ok((
            [mass, momentum[0], momentum[1], momentum[2], energy],
            self.field.map(|b| b * mass / (DENSITY * volume)),
        ))
    }

    fn state(&self, p: &Profile, g: &ValidatedGeometry3, i: CellRef3) -> Result<CellState3> {
        let cell = g.cell(i)?;
        let centroid =
            std::array::from_fn(|k| cell.generator.position[k] + cell.centroid_offset[k]);
        let phase = TAU * self.turns(centroid);
        // curl(A sin mθ) = mk cos mθ (direction × A), and A = B × direction / mk.
        let size: f64 = (1..p.density.len())
            .map(|m| p.density[m] / DENSITY * (m as f64 * phase).sin() / (m as f64 * self.k))
            .sum();
        Ok(CellState3 {
            conserved: self.cell(p, g, i)?.0,
            potential: cross(self.field, self.direction).map(|a| size * a),
            phi: 0.,
        })
    }

    /// Displacement and velocity along the wave of the particle from `q`.
    fn moved(&self, series: &[Vec<f64>; 2], q: Vec3) -> [f64; 2] {
        [0, 1].map(|k| evaluate(&series[k], TAU * dot(self.count, q))[0])
    }

    fn particle(&self, series: &[Vec<f64>; 2], q: Vec3) -> (Vec3, Vec3) {
        let [shift, speed] = self.moved(series, q);
        (
            std::array::from_fn(|k| {
                q[k] + STREAM[k] * self.labels.time + shift * self.direction[k]
            }),
            std::array::from_fn(|k| STREAM[k] + speed * self.direction[k]),
        )
    }
}

fn primitive(q: &[f64; 5], volume: f64, field: Vec3) -> (f64, Vec3, f64) {
    let velocity: Vec3 = std::array::from_fn(|k| q[k + 1] / q[0]);
    let thermal =
        q[4] / volume - 0.5 * q[0] / volume * dot(velocity, velocity) - 0.5 * dot(field, field);
    (q[0] / volume, velocity, (GAMMA - 1.) * thermal)
}

struct Run {
    wave: Wave,
    /// Follow the gas. Otherwise the gas streams through a slowly sheared mesh.
    follow: bool,
    adapt: bool,
    level: u8,
    /// Choose the gas steps of each interval by the stability limit.
    paced: bool,
    /// Gas steps so far.
    steps: usize,
    cells: usize,
    next: u64,
    gas: PeriodicMhd3,
    points: Vec<Vec3>,
    particles: Vec<ComovingParticle>,
    mesh: ParticleMesh,
    forces: (Vec<Vec3>, Vec<Vec3>),
    potential: f64,
    /// Give each cell and particle its own clock.
    mixed: bool,
    /// Cell steps ended and possible, faces between unequal clocks, faces born
    /// or gone while a neighbour waited, and trials repeated.
    clocks: [usize; 5],
    /// Cells that this process gave to others, those of them that held fluxes,
    /// and cells that it received.
    handed: [usize; 3],
    /// Splits, merges, deferred requests, rebuilds, faces born.
    counts: [usize; 5],
    /// Sums of the energy changes at edits: potential and magnetic.
    jumps: [f64; 2],
    worst: [f64; 3],
    least: [f64; 2],
}

/// One interval in `2^level` equal steps of all cells.
fn steps(
    gas: &PeriodicMhd3,
    level: u8,
    clock: DyadicClock3,
) -> Result<(PeriodicMhd3, Vec<StepReport3>)> {
    let mut reports = Vec::new();
    let mut branch = gas.sampled_coarse_branch(level, clock)?;
    while let Some(step) = branch.advance()? {
        reports.push(step.report);
    }
    Ok((branch.finish()?, reports))
}

impl Run {
    fn new(
        wave: Wave,
        n: usize,
        follow: bool,
        adapt: bool,
        mixed: bool,
        level: u8,
    ) -> Result<Self> {
        let paced = !wave.labels.plane().cold;
        let sites = sites(n);
        let speed = |x: Vec3| -> Vec3 {
            if follow {
                STREAM
            } else {
                std::array::from_fn(|k| 0.05 * (TAU * x[(k + 1) % 3]).sin())
            }
        };
        let profile = wave.labels.profile();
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
            Model3 {
                eos: IdealGas::new(GAMMA)?,
                mean_field: wave.field,
                reference_velocity: STREAM,
                field_scale: 1.,
            },
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCompact,
                face: FaceReconstruction3::CompactCellAverages,
                correction: InductionCorrection3::MeshScaledResidualLattice,
                ..CoupledMethods3::default()
            },
            |g, i| Ok((wave.state(&profile, g, i)?, wave.cell(&profile, g, i)?.1)),
        )?;
        let side = 2 * n;
        let count = if wave.labels.plane().cold {
            side.pow(3)
        } else {
            0
        };
        let points: Vec<_> = (0..count).map(|i| lattice(side, i)).collect();
        let series = wave.labels.particles();
        let particles = parallel::map(points.len(), |i| {
            let (x, v) = wave.particle(&series, points[i]);
            let id = ParticleId::new(EntityId::new(402, i as u64 + 1));
            let mass = DENSITY / points.len() as f64;
            ComovingParticle::from_canonical_momentum(id, mass, wrapped(x), v)
        })
        .into_iter()
        .collect::<std::result::Result<Vec<_>, _>>()?;
        let mut run = Self {
            wave,
            follow,
            adapt,
            level,
            paced,
            steps: 0,
            cells: n.pow(3),
            next: 0,
            gas,
            points,
            particles,
            mesh: ParticleMesh::new(side, 1.)?,
            forces: (Vec::new(), Vec::new()),
            potential: 0.,
            mixed,
            clocks: [0; 5],
            handed: [0; 3],
            counts: [0; 5],
            jumps: [0.; 2],
            worst: [0.; 3],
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
        self.potential = weights.energy(g, &mass, &self.particles, 1.)?.deposited;
        self.forces = (found.gas, found.particles);
        Ok(())
    }

    /// Split and merge until no cell asks for it or the passes are used up.
    fn edit(&mut self) -> Result<()> {
        let unit = 1. / self.cells as f64;
        let pick = |c: &CellGeometry3, s: &CellState3, _: &Primitive| {
            let size = c.volume / unit * (s.conserved[0] / (DENSITY * c.volume)).powf(1.5);
            if size > HEAVY {
                (CellAction3::Split, size / HEAVY)
            } else if size < LIGHT {
                (CellAction3::Merge, LIGHT / size)
            } else {
                (CellAction3::Keep, 0.)
            }
        };
        let mut next = self.next;
        let mut changed = false;
        for _ in 0..PASSES {
            let fresh = || {
                next += 1;
                CellId::new(EntityId::new(403, next))
            };
            let Some((gas, edits)) = self.gas.with_separated_edits(pick, fresh)? else {
                break;
            };
            self.gas = gas;
            changed = true;
            self.counts[0] += edits.split.len();
            self.counts[1] += edits.merged.len();
            self.counts[2] += edits.deferred;
            self.counts[3] += 1;
            self.jumps[1] += edits.magnetic_energy_change;
            self.least[0] = self.least[0].min(edits.min_density);
            self.least[1] = self.least[1].min(edits.min_pressure);
        }
        self.next = next;
        if changed {
            let before = self.potential;
            self.gravity()?;
            self.jumps[0] += self.potential - before;
        }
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
            self.worst[0] = self.worst[0].max(stage.max_gcl_residual);
            self.worst[1] = self.worst[1].max(stage.solve.true_residual);
            self.least[0] = self.least[0].min(stage.min_density);
            self.least[1] = self.least[1].min(stage.min_pressure);
        }
        if self.worst[0] <= 1e-12 && self.worst[1] <= 1e-9 && self.least.iter().all(|&x| x > 0.) {
            Ok(())
        } else {
            Err("volume, solve or positivity check failed".into())
        }
    }

    /// One interval with two gravity steps for the dense gas and for the
    /// particles with the larger accelerations, and one for the others. Each
    /// pair acts on both of its members at the same times. In each half the
    /// dense cells take the shortest gas steps and the others longer ones,
    /// as far as their CFL limit and their neighbours allow.
    fn advance_mixed(&mut self, end: f64) -> Result<()> {
        let dense = |gas: &PeriodicMhd3| -> Vec<bool> {
            let cells = gas.primitives().iter();
            cells.map(|q| q.density > DENSITY).collect()
        };
        let size = |a: &Vec3| dot(*a, *a).sqrt();
        let mean = self.forces.1.iter().map(size).sum::<f64>() / self.forces.1.len().max(1) as f64;
        let gas: Vec<u8> = dense(&self.gas).into_iter().map(u8::from).collect();
        let cold: Vec<u8> = self
            .forces
            .1
            .iter()
            .map(|a| u8::from(size(a) > mean))
            .collect();
        let bins = VolumeKickBins::new(self.gas.geometry(), &gas, &self.particles, &cold)?;
        if bins.depth() != 1 {
            return Err("expected two gravity clocks".into());
        }
        let mut held = bins.held_kicks();
        let origin = self.gas.time();
        let half = 0.5 * (end - origin);
        let faces = keys(&self.gas);
        for tick in 0..=2 {
            let g = self.gas.geometry();
            let mass: Vec<f64> = self.gas.cells().iter().map(|c| c.conserved[0]).collect();
            let weights = self.mesh.volume_cic(g, NODES)?;
            let kick = held.evaluate(&weights, g, &mass, &self.particles, 1., tick)?;
            // The two half steps that meet in the middle share a force.
            let width = if tick == 1 { half } else { 0.5 * half };
            self.gas.kick_synchronized_mhd(&kick.weighted.gas, width)?;
            self.forces = (kick.weighted.gas, kick.weighted.particles);
            self.move_particles(width, if tick == 2 { 0. } else { half })?;
            if tick == 2 {
                break;
            }
            let start = self.gas.time();
            let target = if tick == 1 { end } else { origin + half };
            let clock = DyadicClock3::new(start, target - start, 1.)?;
            if self.follow {
                let law = MeshMotionLaw3::CentroidRegularized;
                self.gas = self.gas.with_midpoint_velocity(clock, law)?.0;
            }
            let level = self
                .level
                .checked_sub(1)
                .ok_or("mixed clocks need level 1")?;
            let short = (target - start) / f64::from(1u32 << level);
            let caps: Vec<_> = dense(&self.gas)
                .into_iter()
                .map(|x| if x { short } else { target - start })
                .collect();
            let next = self.gas.advance_sampled_clocks(level, clock, &caps)?;
            for (report, clocks) in &next.steps {
                self.check(report)?;
                self.clocks[0] += clocks.committed.iter().filter(|&&x| x).count();
                self.clocks[1] += clocks.committed.len();
                self.clocks[2] += clocks.mixed_faces;
                self.clocks[3] += clocks.pending_changes;
            }
            self.clocks[4] += next.restarts;
            let h = next.handover;
            for (sum, n) in self.handed.iter_mut().zip([h.sent, h.waiting, h.received]) {
                *sum += n;
            }
            self.gas = next.state;
        }
        self.counts[4] += keys(&self.gas).difference(&faces).count();
        self.gravity()
    }

    fn advance(&mut self, end: f64) -> Result<()> {
        if self.adapt {
            self.edit()?;
        }
        if self.mixed {
            self.advance_mixed(end)?;
            self.wave.labels.advance(end, REFERENCE_STEP);
            return Ok(());
        }
        let origin = self.gas.time();
        let step = end - origin;
        self.gas.kick_synchronized_mhd(&self.forces.0, 0.5 * step)?;
        let clock = DyadicClock3::new(origin, step, 1.)?;
        if self.follow {
            let law = MeshMotionLaw3::CentroidRegularized;
            self.gas = self.gas.with_midpoint_velocity(clock, law)?.0;
        }
        let faces = keys(&self.gas);
        // The collapse takes the longest steps that are stable now. The limit
        // can fall during the interval, which then starts again.
        let mut level = self.level;
        if self.paced {
            let longest = PACE * self.gas.timestep_limit();
            level = (1..level)
                .find(|&l| step / f64::from(1_u32 << l) <= longest)
                .unwrap_or(level);
        }
        let reports = loop {
            match steps(&self.gas, level, clock) {
                Ok((gas, reports)) => {
                    self.gas = gas;
                    break reports;
                }
                Err(error) if level < self.level && error.to_string().contains("CFL") => {
                    level += 1;
                }
                Err(error) => return Err(error),
            }
        };
        self.steps += reports.len();
        for report in &reports {
            self.check(report)?;
        }
        self.counts[4] += keys(&self.gas).difference(&faces).count();
        self.move_particles(0.5 * step, step)?;
        self.gravity()?;
        self.gas.kick_synchronized_mhd(&self.forces.0, 0.5 * step)?;
        self.move_particles(0.5 * step, 0.)?;
        self.wave.labels.advance(end, REFERENCE_STEP);
        Ok(())
    }

    /// Smallest entropy function P/ρ^γ of the gas over its uniform start.
    /// Gas without shocks keeps the value one.
    fn least_entropy(&self) -> f64 {
        let start = self.wave.labels.plane().pressure;
        self.gas
            .primitives()
            .iter()
            .map(|q| q.pressure / (start * (q.density / DENSITY).powf(GAMMA)))
            .fold(f64::INFINITY, f64::min)
    }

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

    /// Differences from the reference in L1 over the L1 size of its wave: gas
    /// density, velocity, pressure and field, particle displacement and
    /// velocity.
    fn errors(&self) -> Result<[f64; 6]> {
        let (g, w) = (self.gas.geometry(), &self.wave);
        let profile = w.labels.profile();
        let size = |x: Vec3| dot(x, x).sqrt();
        let less = |x: Vec3, y: Vec3| -> Vec3 { std::array::from_fn(|k| x[k] - y[k]) };
        let base = self.wave.labels.plane().pressure;
        let rows = parallel::map(g.cells().len(), |i| -> Result<[f64; 8]> {
            let volume = g.cells()[i].volume;
            let (integrals, field) = w.cell(&profile, g, g.cell_ref(i)?)?;
            let exact = primitive(&integrals, volume, field);
            let q = &self.gas.primitives()[i];
            Ok([
                (q.density - exact.0).abs(),
                (exact.0 - DENSITY).abs(),
                size(less(q.velocity, exact.1)),
                size(less(exact.1, STREAM)),
                (q.pressure - exact.2).abs(),
                (exact.2 - base).abs(),
                size(less(q.magnetic, field)),
                size(less(field, w.field)),
            ]
            .map(|x| x * volume))
        })
        .into_iter()
        .collect::<Result<Vec<_>>>()?;
        let sum = |k: usize| rows.iter().map(|r| r[k]).sum::<f64>();
        let series = w.labels.particles();
        let cold = parallel::map(self.points.len(), |i| {
            let (x, v) = w.particle(&series, self.points[i]);
            let p = &self.particles[i];
            let gap = less(p.position(), x).map(|d| d - d.round());
            let [shift, speed] = w.moved(&series, self.points[i]);
            [
                size(gap),
                shift.abs(),
                size(less(p.canonical_momentum(), v)),
                speed.abs(),
            ]
        });
        let cold = |k: usize| cold.iter().map(|r| r[k]).sum::<f64>();
        let field = sum(7);
        Ok([
            sum(0) / sum(1),
            sum(2) / sum(3),
            sum(4) / sum(5),
            if field > 0. { sum(6) / field } else { 0. },
            if cold(1) > 0. { cold(0) / cold(1) } else { 0. },
            if cold(3) > 0. { cold(2) / cold(3) } else { 0. },
        ])
    }
}

/// Hash of gas and particles, and sums over all processes, which must agree on
/// the hash.
fn agree(run: &Run) -> Result<(String, [usize; 3])> {
    let mut words = mhd_io::Encoder::new();
    for (c, s) in run.gas.geometry().cells().iter().zip(run.gas.cells()) {
        words.u64(c.generator.id.entity().counter());
        words.floats(&c.generator.position);
        words.floats(&s.conserved);
        words.floats(&s.potential);
        words.float(s.phi);
    }
    for p in &run.particles {
        words.floats(&p.position());
        words.floats(&p.canonical_momentum());
    }
    let hash = mhd_io::digest(&[&words.finish()]);
    let words = hash
        .chunks(4)
        .map(|w| u32::from_be_bytes([w[0], w[1], w[2], w[3]]));
    let name: Vec<_> = words.map(|w| format!("{w:08x}")).collect();
    let name = name.concat();
    let Some(peers) = peers::current() else {
        return Ok((name, run.handed));
    };
    let mut message: Vec<_> = hash.iter().map(|&b| f64::from(b)).collect();
    message.extend(run.handed.map(|n| n as f64));
    let all = peers::share(&*peers, message.clone())?;
    if all.iter().any(|m| m[..32] != message[..32]) {
        return Err("processes hold different states".into());
    }
    let sum = |k: usize| all.iter().map(|m| m[32 + k] as usize).sum();
    Ok((name, [0, 1, 2].map(sum)))
}

/// Processes that are peers share the work, and the first one prints.
pub fn run(args: &[String]) -> Result<()> {
    let [
        kind,
        n,
        motion,
        mesh,
        intervals,
        level,
        threads,
        clocks @ ..,
    ] = args
    else {
        return Err(
            "expected gas|magnetic|collapse N through|flow kept|adaptive \
             INTERVALS LEVEL THREADS [mixed]"
                .into(),
        );
    };
    let mixed = match clocks {
        [] => false,
        [word] if word == "mixed" => true,
        _ => return Err("unknown clocks".into()),
    };
    let pick = |word: &str, no: &str, yes: &str| -> Result<bool> {
        match word {
            w if w == no => Ok(false),
            w if w == yes => Ok(true),
            _ => Err(format!("expected {no} or {yes}").into()),
        }
    };
    let case = Case::new(kind)?;
    let follow = pick(motion, "through", "flow")?;
    let adapt = pick(mesh, "kept", "adaptive")?;
    let (n, intervals): (usize, usize) = (n.parse()?, intervals.parse()?);
    let name = [&args[..6], clocks].concat().join(" ");
    let first = peers::current().is_none_or(|p| p.rank() == 0);
    if first {
        println!("REFINEMENT {name}");
    }
    parallel::with_threads(threads.parse()?, || -> Result<()> {
        let mut run = Run::new(Wave::new(case), n, follow, adapt, mixed, level.parse()?)?;
        let (before, potential) = (run.totals(), run.potential);
        let show = |run: &Run, index: usize, seconds: f64| -> Result<()> {
            let handed = if mixed { agree(run)?.1 } else { run.handed };
            if !first {
                return Ok(());
            }
            let now = run.totals();
            let momentum = (1..4)
                .map(|k| (now[k] - before[k]).abs())
                .fold(0., f64::max);
            println!(
                "BUDGET {index} {:.8e} {:.8e} {:.8e} {:.8e} {:.3e} {:.3e} {seconds:.2}",
                now[4] - before[4] + run.potential - potential,
                run.potential - potential,
                run.jumps[0],
                run.jumps[1],
                momentum / before[0],
                (now[0] - before[0]).abs() / before[0],
            );
            println!(
                "EDITS {index} {} {}",
                run.gas.cells().len(),
                run.counts.map(|c| c.to_string()).join(" ")
            );
            if mixed {
                let row = [&run.clocks[..], &handed].concat();
                let row: Vec<_> = row.iter().map(usize::to_string).collect();
                println!("CLOCKS {index} {}", row.join(" "));
            }
            if index.is_multiple_of(intervals.div_ceil(8)) || index == intervals {
                let row = run.errors()?.map(|e| format!("{e:.8e}")).join(" ");
                println!("ERROR {index} {:.17e} {row}", run.gas.time());
                let [gas, cold, tail] = run.wave.labels.peaks();
                println!("PEAK {index} {gas:.6} {cold:.6} {tail:.2e}");
                println!("ENTROPY {index} {:.6}", run.least_entropy());
            }
            Ok(())
        };
        show(&run, 0, 0.)?;
        for index in 1..=intervals {
            let clock = Instant::now();
            let end = if index == intervals {
                case.end
            } else {
                case.end * index as f64 / intervals as f64
            };
            run.advance(end)?;
            show(&run, index, clock.elapsed().as_secs_f64())?;
        }
        let (state, _) = agree(&run)?;
        if first {
            println!(
                "CHECK {:.3e} {:.3e} {:.8e} {:.8e}",
                run.worst[0], run.worst[1], run.least[0], run.least[1]
            );
            println!("STEPS {}", run.steps);
            println!("STATE {state}");
            println!("END {intervals}");
        }
        Ok(())
    })?
}

fn main() -> Result<()> {
    run(&std::env::args().skip(1).collect::<Vec<_>>())
}
