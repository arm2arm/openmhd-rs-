//! Periodic finite-volume analogue of the Evrard collapse.
use cosmology::{ComovingParticle, EntityId, ParticleId, ParticleMesh, Vec3};
use galaxy_types::CellId;
use mhd_core::{Conservative, IdealGas, dot};
use mhd_vector_pot::moving3::{
    CellState3, Model3, PeriodicMhd3, PredictorState3, Result, StepReport3,
    event::{CertifiedEventLimits3, EventStep3, EventStepTimes3},
};
use moving_mesh::three_d::{
    Boundary3, CellGeometry3, Domain3, Generator3, Image3, ValidatedGeometry3,
    kinetic::{clock::DyadicClock3, contact::topology::FaceTopologyLimits3},
};
use std::hash::{DefaultHasher, Hash, Hasher};
use std::io::{self, Write};
use std::sync::OnceLock;
use std::time::Instant;

const COUNT: usize = 100;
const BOX: f64 = 4.;
const CENTER: f64 = BOX / 2.;
const GAMMA: f64 = 5. / 3.;
const U0: f64 = 0.05;
const T0: f64 = 1000.;
const AMBIENT: f64 = 1e-4;
const CORE: f64 = 0.05;
const QUAD: usize = 64;
const PM_SIDE: usize = 32;
const MAX_DT: f64 = 0.05;
const CFL: f64 = 0.4;
const DRIFT: f64 = 0.2;
const GRAVITY_STEP: f64 = 0.15;
const OUTPUT_INTERVAL: f64 = 0.025;
const PILOT_FRAMES: usize = 8;
const LONG_FRAMES: usize = 120;
const SMOOTH_IMAGES: usize = 100_000;
const LEVEL: u8 = 8;
const LIMITS: CertifiedEventLimits3 = CertifiedEventLimits3 {
    max_owner_images: 100_000,
    topology: FaceTopologyLimits3 {
        fraction_bits: 60,
        max_minors: 120_000,
        max_root_occurrences: 100_000,
        max_basis_checks: 50_000_000,
    },
    max_candidate_clouds: 64,
};
const SITES: &str = include_str!("../../../benchmarks/gravity/gas-blob-evrard/sites.txt");

fn id(i: usize) -> CellId {
    CellId::new(EntityId::new(1, i as u64))
}

fn min_image(x: f64) -> f64 {
    x - BOX * (x / BOX).round()
}

fn norm(v: Vec3) -> f64 {
    dot(v, v).sqrt()
}

fn centroid(cell: &CellGeometry3) -> Vec3 {
    std::array::from_fn(|k| (cell.generator.position[k] + cell.centroid_offset[k]).rem_euclid(BOX))
}

fn cloud_mass(geometry: &ValidatedGeometry3) -> [f64; COUNT] {
    let mut masses = [0.; COUNT];
    let h = 2. / QUAD as f64;
    for i in 0..QUAD {
        for j in 0..QUAD {
            for k in 0..QUAD {
                let x = [i, j, k].map(|n| (n as f64 + 0.5) * h - 1.);
                let radius = norm(x);
                if radius >= 1. {
                    continue;
                }
                let mut best = (f64::INFINITY, 0);
                for (n, cell) in geometry.cells().iter().enumerate() {
                    let delta = std::array::from_fn(|a| {
                        min_image(x[a] + CENTER - cell.generator.position[a])
                    });
                    let r2 = dot(delta, delta);
                    if r2 < best.0 {
                        best = (r2, n);
                    }
                }
                masses[best.1] += 1. / radius.max(CORE);
            }
        }
    }
    let normalization: f64 = masses.iter().sum();
    masses.map(|m| m / normalization)
}

fn initial_gas() -> Result<PeriodicMhd3> {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [BOX; 3],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = SITES
        .lines()
        .enumerate()
        .map(|(i, row)| -> Result<_> {
            let position: Vec<_> = row
                .split_whitespace()
                .map(str::parse::<f64>)
                .collect::<std::result::Result<_, _>>()?;
            Ok(Generator3 {
                id: id(i),
                position: position.try_into().map_err(|_| "invalid site record")?,
                winding: Image3::ZERO,
            })
        })
        .collect::<Result<_>>()?;
    if sites.len() != COUNT {
        return Err("wrong initial site count".into());
    }
    let velocity = sites.iter().map(|site| (site.id, [0.; 3])).collect();
    let masses = OnceLock::new();
    PeriodicMhd3::from_conserved_integrals(
        domain,
        &sites,
        velocity,
        Model3 {
            eos: IdealGas::new(GAMMA)?,
            mean_field: [0.; 3],
            reference_velocity: [0.; 3],
            field_scale: 1.,
        },
        |geometry, owner| {
            let cell = geometry.cell(owner)?;
            let mass = AMBIENT * cell.volume
                + masses.get_or_init(|| cloud_mass(geometry))[owner.index() as usize];
            Ok(CellState3 {
                conserved: [mass, 0., 0., 0., U0 * mass],
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )
}

fn forces(mesh: &ParticleMesh, gas: &PeriodicMhd3) -> Result<Vec<Vec3>> {
    let particles = gas
        .geometry()
        .cells()
        .iter()
        .zip(gas.cells())
        .map(|(cell, state)| {
            ComovingParticle::from_peculiar_velocity(
                ParticleId::new(cell.generator.id.entity()),
                state.conserved[0],
                centroid(cell),
                [0.; 3],
                1.,
            )
        })
        .collect::<std::result::Result<Vec<_>, _>>()?;
    Ok(mesh.forces(&particles, 1.)?)
}

fn totals(cells: &[CellState3]) -> Conservative {
    cells.iter().fold([0.; 5], |sum, c| {
        std::array::from_fn(|i| sum[i] + c.conserved[i])
    })
}

fn temperature(cell: &CellState3) -> f64 {
    let [m, px, py, pz, e] = cell.conserved;
    let v = [px, py, pz].map(|p| p / m);
    (e / m - 0.5 * dot(v, v)) * (T0 / U0)
}

struct Budget {
    initial: Conservative,
    source: Conservative,
    mass: f64,
    momentum: f64,
    net_momentum: f64,
    energy: f64,
    kick: f64,
    volumes: f64,
    gcl: f64,
    density: f64,
    pressure: f64,
    temperature: f64,
    changed_faces: usize,
    event_steps: usize,
    smooth_steps: usize,
}

impl Budget {
    fn new(gas: &PeriodicMhd3) -> Self {
        Self {
            initial: totals(gas.cells()),
            source: [0.; 5],
            mass: 0.,
            momentum: 0.,
            net_momentum: 0.,
            energy: 0.,
            kick: 0.,
            volumes: 0.,
            gcl: 0.,
            density: f64::INFINITY,
            pressure: f64::INFINITY,
            temperature: f64::INFINITY,
            changed_faces: 0,
            event_steps: 0,
            smooth_steps: 0,
        }
    }

    fn observe(&mut self, cells: &[CellState3], field: &[Vec3], rho: f64, p: f64) -> Result<()> {
        if cells.len() != COUNT
            || field.len() != COUNT
            || !(rho.is_finite() && rho > 0. && p.is_finite() && p > 0.)
            || field.iter().any(|b| *b != [0.; 3])
        {
            return Err("invalid stage primitive or field inventory".into());
        }
        for cell in cells {
            let t = temperature(cell);
            if !(cell.conserved.iter().all(|v| v.is_finite())
                && cell.conserved[0] > 0.
                && t.is_finite()
                && t > 0.)
                || cell.potential != [0.; 3]
                || cell.phi != 0.
            {
                return Err("invalid or magnetized gas integral".into());
            }
            self.temperature = self.temperature.min(t);
        }
        let q = totals(cells);
        self.mass = self
            .mass
            .max((q[0] - self.initial[0]).abs() / self.initial[0]);
        let momentum = std::array::from_fn(|k| q[k + 1] - self.initial[k + 1]);
        self.momentum = self
            .momentum
            .max(norm(std::array::from_fn(|k| momentum[k] - self.source[k + 1])) / self.initial[0]);
        self.net_momentum = self.net_momentum.max(norm(momentum) / self.initial[0]);
        self.energy = self
            .energy
            .max((q[4] - self.initial[4] - self.source[4]).abs() / self.initial[4]);
        self.density = self.density.min(rho);
        self.pressure = self.pressure.min(p);
        Ok(())
    }

    fn endpoint(&mut self, gas: &PeriodicMhd3) -> Result<()> {
        let geometry = gas.geometry();
        if geometry.cells().len() != COUNT
            || geometry
                .cells()
                .iter()
                .enumerate()
                .any(|(i, c)| c.generator.id != id(i) || !(c.volume.is_finite() && c.volume > 0.))
        {
            return Err("invalid persistent Voronoi owner inventory".into());
        }
        self.volumes = self.volumes.max(geometry.quality().relative_volume_closure);
        let (rho, p) = gas
            .primitives()
            .iter()
            .fold((f64::INFINITY, f64::INFINITY), |(rho, p), q| {
                (rho.min(q.density), p.min(q.pressure))
            });
        self.observe(gas.cells(), gas.field(), rho, p)
    }

    fn hydro(
        &mut self,
        gas: &PeriodicMhd3,
        report: &StepReport3,
        predictor: &PredictorState3,
    ) -> Result<()> {
        self.gcl = self
            .gcl
            .max(report.predictor.max_gcl_residual)
            .max(report.corrector.max_gcl_residual);
        self.observe(
            &predictor.cells,
            &predictor.field,
            report.predictor.min_density,
            report.predictor.min_pressure,
        )?;
        self.endpoint(gas)
    }

    fn kick(&mut self, gas: &mut PeriodicMhd3, acceleration: &[Vec3], dt: f64) -> Result<()> {
        let before = gas.cells().to_vec();
        gas.kick_event_unmagnetized_gas(acceleration, dt)?;
        let mut residual = 0.;
        for ((old, new), &g) in before.iter().zip(gas.cells()).zip(acceleration) {
            let (a, b) = (old.conserved, new.conserved);
            if a[0] != b[0] {
                return Err("gravity kick changed a cell mass".into());
            }
            let impulse = g.map(|v| a[0] * dt * v);
            let v_mid = std::array::from_fn(|k| (a[k + 1] + b[k + 1]) / (2. * a[0]));
            let work = dot(impulse, v_mid);
            for (k, dp) in impulse.into_iter().enumerate() {
                self.source[k + 1] += dp;
            }
            self.source[4] += work;
            residual += (b[4] - a[4] - work).abs();
        }
        self.kick = self.kick.max(residual / self.initial[4]);
        self.endpoint(gas)
    }

    fn record(&self) {
        println!(
            "budget {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {:.17e} {} {} {}",
            self.mass,
            self.momentum,
            self.net_momentum,
            self.energy,
            self.kick,
            self.volumes,
            self.gcl,
            self.density,
            self.pressure,
            self.temperature,
            self.source[4],
            self.changed_faces,
            self.event_steps,
            self.smooth_steps,
        );
    }
}

fn snapshot(gas: &PeriodicMhd3, frame: usize, macros: usize) -> Result<()> {
    let geometry = gas.geometry();
    let oblique = geometry
        .faces()
        .iter()
        .filter(|f| f.normal.iter().filter(|n| n.abs() > 1e-6).count() >= 2)
        .count();
    let non_six = geometry
        .cells()
        .iter()
        .filter(|c| c.incidences.len() != 6)
        .count();
    println!(
        "frame {frame} {:.17e} {macros} {} {oblique} {non_six}",
        gas.time(),
        geometry.faces().len()
    );
    for (i, ((cell, state), q)) in geometry
        .cells()
        .iter()
        .zip(gas.cells())
        .zip(gas.primitives())
        .enumerate()
    {
        let [ix, iy, iz] = cell.generator.winding.0;
        print!("cell {i} {ix} {iy} {iz} {}", cell.incidences.len());
        for v in cell
            .generator
            .position
            .into_iter()
            .chain(centroid(cell))
            .chain([
                cell.volume,
                state.conserved[0],
                q.density,
                q.pressure,
                temperature(state),
            ])
            .chain(q.velocity)
        {
            print!(" {v:.17e}");
        }
        println!();
    }
    io::stdout().flush()?;
    Ok(())
}

fn fingerprint(step: &EventStep3, state: &PeriodicMhd3) -> u64 {
    let mut hash = DefaultHasher::new();
    for cell in state.geometry().cells() {
        cell.generator.id.hash(&mut hash);
        cell.generator.position.map(f64::to_bits).hash(&mut hash);
        cell.generator.winding.hash(&mut hash);
        cell.volume.to_bits().hash(&mut hash);
        cell.centroid_offset.map(f64::to_bits).hash(&mut hash);
    }
    for cell in step.predictor.cells.iter().chain(state.cells()) {
        cell.conserved.map(f64::to_bits).hash(&mut hash);
        cell.potential.map(f64::to_bits).hash(&mut hash);
        cell.phi.to_bits().hash(&mut hash);
    }
    for (key, row) in step.ledger.faces() {
        key.hash(&mut hash);
        for sample in [row.old, row.predictor] {
            sample.area.to_bits().hash(&mut hash);
            sample.rate.map(f64::to_bits).hash(&mut hash);
        }
        [
            row.predictor_raw_swept_volume,
            row.predictor_swept_volume_correction,
            row.raw_swept_volume,
            row.swept_volume_correction,
        ]
        .map(f64::to_bits)
        .hash(&mut hash);
        row.predictor_gcl_exchange.map(f64::to_bits).hash(&mut hash);
        row.gcl_exchange.map(f64::to_bits).hash(&mut hash);
    }
    hash.finish()
}

fn advance(
    gas: &mut PeriodicMhd3,
    budget: &mut Budget,
    clock: DyadicClock3,
    profile: bool,
    indexed: bool,
) -> Result<()> {
    let interval = clock.interval(0, clock.ticks())?;
    match gas.step_with_certified_predictor(interval.step_arg, SMOOTH_IMAGES) {
        Ok((report, predictor)) => {
            if gas.time().to_bits() != interval.end.time_arg.to_bits() {
                return Err("smooth endpoint and certified clock differ".into());
            }
            budget.smooth_steps += 1;
            return budget.hydro(gas, &report, &predictor);
        }
        Err(error) => eprintln!("smooth path rejected at {:.17e}: {error}", gas.time()),
    }

    let start = Instant::now();
    eprintln!(
        "certifying event path at {:.17e}, dt {:.17e}",
        gas.time(),
        interval.step_arg
    );
    let plan = gas.plan_certified_event_indexed_witnesses(clock, LIMITS)?;
    eprintln!(
        "event plan at {:.17e}: {} witnesses, {} rounded clouds, {:.3} s",
        gas.time(),
        plan.witnesses().len(),
        plan.candidate_clouds(),
        start.elapsed().as_secs_f64()
    );
    let mut branch = if indexed {
        gas.certified_indexed_gas_event_branch(LEVEL, &plan)?
    } else {
        gas.certified_event_branch(LEVEL, &plan)?
    };
    if profile {
        let mut hash = DefaultHasher::new();
        branch.knots().hash(&mut hash);
        for witness in plan.witnesses() {
            witness.face.hash(&mut hash);
            witness.component.hash(&mut hash);
            witness.root_bounds.hash(&mut hash);
            witness.root_fraction_bits.hash(&mut hash);
            witness.stage.tick.hash(&mut hash);
            witness.stage.time_arg.to_bits().hash(&mut hash);
            witness.stage.elapsed_arg.to_bits().hash(&mut hash);
        }
        println!(
            "plan_fingerprint {} {:016x}",
            branch.knots().len(),
            hash.finish()
        );
    }
    let mut previous: Vec<_> = gas.geometry().faces().iter().map(|face| face.key).collect();
    let mut times = EventStepTimes3::default();
    let mut steps = 0;
    loop {
        let next = if profile {
            branch.advance_timed()?.map(|(step, sample)| {
                times.tessellation += sample.tessellation;
                times.operators += sample.operators;
                times.heun_and_ledger += sample.heun_and_ledger;
                step
            })
        } else {
            branch.advance()?
        };
        let Some(step) = next else { break };
        steps += 1;
        let state = branch.state();
        if profile {
            println!(
                "step_fingerprint {} {} {:016x}",
                step.interval.begin.tick,
                step.interval.end.tick,
                fingerprint(&step, state),
            );
        }
        let next: Vec<_> = state
            .geometry()
            .faces()
            .iter()
            .map(|face| face.key)
            .collect();
        if previous != next {
            let removed = previous
                .iter()
                .filter(|key| next.binary_search(key).is_err())
                .count();
            let appeared = next
                .iter()
                .filter(|key| previous.binary_search(key).is_err())
                .count();
            budget.changed_faces += removed + appeared;
            println!("topology {:.17e} {removed} {appeared}", state.time());
            previous = next;
        }
        budget.event_steps += 1;
        budget.hydro(state, &step.report, &step.predictor)?;
        if budget.event_steps % 32 == 0 {
            eprintln!(
                "event microsteps {} at {:.17e}, window {:.3} s",
                budget.event_steps,
                state.time(),
                start.elapsed().as_secs_f64()
            );
        }
    }
    *gas = branch.finish_certified()?;
    if profile {
        println!(
            "event_profile {steps} {:.9} {:.9} {:.9}",
            times.tessellation.as_secs_f64(),
            times.operators.as_secs_f64(),
            times.heun_and_ledger.as_secs_f64(),
        );
    }
    Ok(())
}

fn run(name: &str, frames: usize, profile: bool, indexed: bool) -> Result<()> {
    let start = Instant::now();
    println!("case gas-blob-evrard-v1 {name}");
    println!("team {}", moving_mesh::parallel::team_size());
    println!(
        "parameters {COUNT} {BOX} {GAMMA:.17e} {U0} {T0} {AMBIENT} {CORE} {QUAD} {PM_SIDE} {MAX_DT} {CFL} {DRIFT} {GRAVITY_STEP} {OUTPUT_INTERVAL} {PILOT_FRAMES} {LONG_FRAMES} {LEVEL}"
    );
    let mut gas = initial_gas()?;
    let mesh = ParticleMesh::new(PM_SIDE, BOX)?;
    let mut acceleration = forces(&mesh, &gas)?;
    let mut budget = Budget::new(&gas);
    budget.endpoint(&gas)?;
    budget.record();
    snapshot(&gas, 0, 0)?;
    let mut macros = 0;
    for frame in 1..=frames {
        let target = frame as f64 * OUTPUT_INTERVAL;
        while gas.time() < target {
            let mut max_dt = MAX_DT.min(CFL * gas.timestep_limit());
            for ((cell, q), g) in gas
                .geometry()
                .cells()
                .iter()
                .zip(gas.primitives())
                .zip(&acceleration)
            {
                let spacing = 2. * cell.minimum_generator_face_distance;
                let gravity = norm(*g);
                let speed = norm(q.velocity);
                max_dt = max_dt.min(GRAVITY_STEP * (spacing / gravity).sqrt());
                max_dt = max_dt.min(DRIFT * spacing / (speed + (spacing * gravity).sqrt()));
            }
            let clock = DyadicClock3::capped(gas.time(), max_dt, target, 1.)?;
            let dt = clock.stage(clock.ticks())?.elapsed_arg;
            budget.kick(&mut gas, &acceleration, 0.5 * dt)?;
            let velocity = gas
                .geometry()
                .cells()
                .iter()
                .zip(gas.primitives())
                .map(|(cell, q)| (cell.generator.id, q.velocity))
                .collect();
            gas.rebind_unmagnetized_event_velocity(velocity)?;
            advance(&mut gas, &mut budget, clock, profile, indexed)?;
            acceleration = forces(&mesh, &gas)?;
            budget.kick(&mut gas, &acceleration, 0.5 * dt)?;
            macros += 1;
            eprintln!(
                "accepted macro {macros} time {:.17e}, {:.3} s total",
                gas.time(),
                start.elapsed().as_secs_f64()
            );
        }
        budget.record();
        snapshot(&gas, frame, macros)?;
        if name == "long-indexed-six-hour" && frame == PILOT_FRAMES {
            let mut receipt = String::new();
            io::stdin().read_line(&mut receipt)?;
            if receipt.trim_end() != "verified-pilot-prefix" {
                return Err("unverified indexed pilot prefix at t=0.2".into());
            }
        }
    }
    println!(
        "complete {macros} {:.17e} {:.3}",
        gas.time(),
        start.elapsed().as_secs_f64()
    );
    Ok(())
}

fn main() -> Result<()> {
    let threads = std::env::var("RAYON_NUM_THREADS").map_or(Ok(1), |value| value.parse())?;
    moving_mesh::parallel::with_threads(threads, || {
        match std::env::args().nth(1).as_deref() {
        Some("initial") => run("initial", 0, false, false),
        Some("pilot") => run("pilot", PILOT_FRAMES, false, false),
        Some("long") => run("long", LONG_FRAMES, false, false),
        Some("profile-baseline") => run("profile-baseline", 3, true, false),
        Some("profile-indexed") => run("profile-indexed", 3, true, true),
        Some("pilot-indexed-six-hour") => run("pilot-indexed-six-hour", PILOT_FRAMES, false, true),
        Some("long-indexed-six-hour") => run("long-indexed-six-hour", LONG_FRAMES, false, true),
        _ => Err("usage: gas-blob-evrard {initial|pilot|long|profile-baseline|profile-indexed|pilot-indexed-six-hour|long-indexed-six-hour}".into()),
    }
    })?
}
