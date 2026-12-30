//! Bounded volume TreePM comparisons on deforming product cells.
//! In supercomoving variables (γ=5/3) the fluid advances in dτ=dt/a²,
//! each body receives dq=g dt/a and the peculiar velocity is q/a.
//! The reference gravity is a serial, budgeted double volume integral.
use cosmology::{
    ComovingParticle as Point, EntityId, FlatLambdaCdm, ParticleId, ParticleMesh, Vec3,
    VolumeTreePm,
};
use mhd_core::{IdealGas, Primitive, dot};
use mhd_io::{Decoder, Encoder};
use mhd_vector_pot::moving3::{
    CellState3, MeshMotion3, Model3, PeriodicMhd3, Result,
    local_steps::{MovingSteps3, MovingTransfers3},
};
use moving_mesh::three_d::{
    Boundary3, Domain3, FaceKey3, Generator3, Image3, LloydConfig3, operator_mesh::CellId,
};
use std::array::from_fn;
use std::f64::consts::{PI, TAU};
use std::fmt::Write;
use std::time::Instant;

#[path = "volume_expansion/magnetic.rs"]
mod magnetic;
#[path = "volume_expansion/measure.rs"]
mod measure;
#[path = "volume_expansion/power.rs"]
mod power;
#[path = "volume_expansion/sampling.rs"]
mod sampling;
#[path = "volume_expansion/sites.rs"]
mod sites;
use measure::{Force, Sample, Step};
#[cfg(test)]
#[path = "volume_expansion/tests.rs"]
mod tests;

const N: usize = 27;
const GAMMA: f64 = 5. / 3.;
const FB: f64 = 0.16;
const MASS: f64 = 3. / (8. * PI);
const MG: f64 = FB * MASS;
const MD: f64 = (1. - FB) * MASS;
const PRESSURE: f64 = MG * 0.25 * 0.25 / GAMMA;
const SOFTENING: f64 = 0.005;
const WIDTH: f64 = 1. / 1024.;
const NODE_LIMIT: usize = 1_000_000;
const WORK_LIMIT: usize = 500_000_000;
const MOTION: MeshMotion3 = MeshMotion3::Planes(LloydConfig3 {
    iterations: 0,
    sound_speed_fraction: None,
});

fn check(ok: bool, message: &'static str) -> Result<()> {
    if !ok {
        return Err(message.into());
    }
    Ok(())
}

fn norm(x: Vec3) -> f64 {
    dot(x, x).sqrt()
}

fn wrapped(x: f64) -> f64 {
    let v = x.rem_euclid(1.);
    if v == 1. { 0. } else { v }
}

fn digest(bytes: &[u8]) -> String {
    let mut s = String::new();
    for b in mhd_io::digest(&[bytes]) {
        write!(s, "{b:02x}").unwrap();
    }
    s
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Setup {
    expanding: bool,
    offset: bool,
    pm: usize,
    steps: usize,
    restart: bool,
    refine: bool,
}

#[derive(Clone, Copy)]
struct Interval {
    a: f64,
    b: f64,
    k0: f64,
    drift: f64,
    k1: f64,
}

impl Setup {
    fn parse(args: &[&str]) -> Result<Self> {
        let [
            regime @ ("static" | "expanding"),
            seed @ ("uniform" | "offset"),
            pm @ ("30" | "33"),
            count @ ("2" | "4"),
            flags @ ..,
        ] = args
        else {
            return Err(
                "expected static|expanding uniform|offset 30|33 2|4 [--restart] [--refine]".into(),
            );
        };
        let restart = flags.contains(&"--restart");
        let refine = flags.contains(&"--refine");
        check(
            flags.len() == usize::from(restart) + usize::from(refine),
            "unknown or repeated option",
        )?;
        Ok(Self {
            expanding: *regime == "expanding",
            offset: *seed == "offset",
            pm: pm.parse()?,
            steps: count.parse()?,
            restart,
            refine,
        })
    }

    fn a(self, i: usize) -> f64 {
        if !self.expanding {
            return 1.;
        }
        let end = (2. - WIDTH / 2.).powi(-2);
        if i == self.steps {
            end
        } else {
            0.25 * ((4. * end).ln() * i as f64 / self.steps as f64).exp()
        }
    }

    fn factors(self, i: usize) -> Result<(f64, f64, f64)> {
        check(i < self.steps, "outside registered interval")?;
        if self.expanding {
            Ok(FlatLambdaCdm::new(1., 1., 1.)?.step_factors(self.a(i), self.a(i + 1))?)
        } else {
            let d = WIDTH / self.steps as f64;
            Ok((0.5 * d, d, 0.5 * d))
        }
    }

    fn time(self, step: usize) -> Result<f64> {
        let mut time = 0.;
        for i in 0..step {
            time += self.factors(i)?.1;
        }
        Ok(time)
    }

    fn interval(self, i: usize) -> Result<Interval> {
        let (k0, _, k1) = self.factors(i)?;
        // Use the same representable endpoint difference for gas and particles.
        let drift = self.time(i + 1)? - self.time(i)?;
        Ok(Interval {
            a: self.a(i),
            b: self.a(i + 1),
            k0,
            drift,
            k1,
        })
    }
}

struct State {
    gas: MovingSteps3,
    points: Vec<Point>,
    step: usize,
    setup: Setup,
}

impl State {
    // The initial periodic potential vanishes, so the entire initial field
    // is harmonic. The primitive conversion includes its energy exactly once.
    fn seed(setup: Setup, mean_field: Vec3) -> Result<(PeriodicMhd3, Vec<Point>)> {
        Self::seed_with_transverse_motion(setup, mean_field, false)
    }

    fn seed_with_transverse_motion(
        setup: Setup,
        mean_field: Vec3,
        transverse: bool,
    ) -> Result<(PeriodicMhd3, Vec<Point>)> {
        Self::product_seed(setup, mean_field, 3, 3, 0., 0., transverse)
    }

    fn product_seed(
        setup: Setup,
        mean_field: Vec3,
        nx: usize,
        nd: usize,
        ax: f64,
        phi: f64,
        transverse: bool,
    ) -> Result<(PeriodicMhd3, Vec<Point>)> {
        let mut sites = Vec::new();
        let n = nx as f64;
        for i in 0..9 * nx {
            let at = [i % nx, i / nx % 3, i / (3 * nx)];
            sites.push(Generator3 {
                id: CellId::new(EntityId::new(1, i as u64)),
                position: from_fn(|k| (at[k] as f64 + 0.5) / [n, 3., 3.][k]),
                winding: Image3::ZERO,
            });
        }
        let points = Self::point_seed(setup, nd)?;
        let eos = IdealGas::new(GAMMA)?;
        let model = Model3 {
            eos,
            mean_field,
            reference_velocity: [0.; 3],
            field_scale: 1.,
        };
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let s = if setup.offset {
            (PI / n).sin() / (PI / n)
        } else {
            0.
        };
        let velocity = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let gas = PeriodicMhd3::new(domain, &sites, velocity, model, |cell| {
            let (sin, cos) = (TAU * cell.generator.position[0]).sin_cos();
            let f = 1. + 0.08 * s * cos;
            let mut velocity = [-0.06 * s * sin, 0., 0.];
            if transverse {
                let [_, y, z] = cell.generator.position.map(|x| TAU * x);
                velocity[0] += 0.009 * y.sin() * z.cos();
                velocity[1] = -0.037 * s * y.sin();
                velocity[2] = -0.024 * s * z.sin();
            }
            let q = Primitive {
                density: MG * f,
                velocity,
                pressure: PRESSURE * f.powf(GAMMA),
                magnetic: mean_field,
            };
            Ok(CellState3 {
                conserved: eos.conservative(q)?.map(|x| x * cell.volume),
                potential: [if ax == 0. { 0. } else { ax * sin }, 0., 0.],
                phi,
            })
        })?;
        Ok((gas, points))
    }

    fn point_seed(setup: Setup, nd: usize) -> Result<Vec<Point>> {
        let mut points = Vec::new();
        for i in 0..9 * nd {
            let at = [i % nd, i / nd % 3, i / (3 * nd)];
            let mut x = from_fn(|k| at[k] as f64 / [nd as f64, 3., 3.][k]);
            if setup.offset {
                x[0] = wrapped(x[0] - 0.06 * (TAU * x[0] - 1.).sin() / TAU);
            }
            points.push(Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(2, i as u64)),
                MD / (9 * nd) as f64,
                x,
                [0.; 3],
            )?);
        }
        Ok(points)
    }

    fn new(setup: Setup) -> Result<Self> {
        let (gas, points) = Self::seed(setup, [0.; 3])?;
        let gas = MovingSteps3::new(gas, MOTION, setup.time(setup.steps)?, WIDTH, 100_000)?;
        Ok(Self {
            gas,
            points,
            setup,
            step: 0,
        })
    }

    // The native moving checkpoint covers the gas, clocks, motion and metadata
    // under one digest. Observation flags do not affect the evolution identity.
    fn metadata(tag: &str, setup: Setup, step: usize, points: &[Point]) -> Vec<u8> {
        let mut w = Encoder::new();
        w.string(tag);
        w.boolean(setup.expanding);
        w.boolean(setup.offset);
        w.usize(setup.pm);
        w.usize(setup.steps);
        w.usize(step);
        w.float(setup.a(step));
        w.usize(points.len());
        for p in points {
            w.u64(p.id().entity().namespace());
            w.u64(p.id().entity().counter());
            w.float(p.mass());
            w.floats(&p.position());
            w.floats(&p.canonical_momentum());
        }
        w.finish()
    }

    fn read_metadata(
        tag: &str,
        setup: Setup,
        time: f64,
        metadata: &[u8],
    ) -> Result<(usize, Vec<Point>)> {
        Self::read_inventory(tag, setup, time, metadata, N)
    }

    fn read_inventory(
        tag: &str,
        setup: Setup,
        time: f64,
        metadata: &[u8],
        count: usize,
    ) -> Result<(usize, Vec<Point>)> {
        let mut r = Decoder::new(metadata);
        check(
            r.string()? == tag
                && r.boolean()? == setup.expanding
                && r.boolean()? == setup.offset
                && r.usize()? == setup.pm
                && r.usize()? == setup.steps,
            "wrong volume checkpoint identity",
        )?;
        let step = r.usize()?;
        check(
            step <= setup.steps
                && r.float()? == setup.a(step)
                && r.usize()? == count
                && time == setup.time(step)?,
            "wrong checkpoint clock or inventory",
        )?;
        let mut points = Vec::new();
        for i in 0..count {
            let id = EntityId::new(r.u64()?, r.u64()?);
            let m = r.float()?;
            let x = r.floats()?;
            check(
                id == EntityId::new(2, i as u64)
                    && m == MD / count as f64
                    && x.iter().all(|u| (0.0..1.0).contains(u)),
                "wrong checkpoint particle",
            )?;
            points.push(Point::from_canonical_momentum(
                ParticleId::new(id),
                m,
                x,
                r.floats()?,
            )?);
        }
        r.finish()?;
        Ok((step, points))
    }

    fn save(&self) -> Result<Vec<u8>> {
        self.gas.checkpoint_bytes(&Self::metadata(
            "volume-expansion-v1",
            self.setup,
            self.step,
            &self.points,
        ))
    }

    fn restore(setup: Setup, bytes: &[u8]) -> Result<Self> {
        let (gas, metadata) = MovingSteps3::from_checkpoint(bytes)?;
        check(
            gas.pending_cells() == 0,
            "wrong checkpoint clock or inventory",
        )?;
        let (step, points) = Self::read_metadata(
            "volume-expansion-v1",
            setup,
            gas.synchronized().time(),
            &metadata,
        )?;
        let state = Self {
            gas,
            points,
            step,
            setup,
        };
        check(state.save()? == bytes, "checkpoint does not round trip")?;
        Ok(state)
    }

    fn advance(
        &mut self,
        mut solve: impl FnMut(&PeriodicMhd3, &[Point]) -> Result<Force>,
    ) -> Result<Step> {
        let t = self.setup.interval(self.step)?;
        let mut trial = self.points.clone();
        let mut fields = Vec::with_capacity(2);
        let mut dm_work = 0.;
        let mut error = 0.;
        let (report, faces) = self.gas.advance_kdk_with_transfers(t.drift, |gas| {
            let (factor, drift) = match fields.len() {
                0 => (t.k0, t.drift),
                1 => (t.k1, 0.),
                _ => return Err("extra gravity call".into()),
            };
            let field = solve(gas, &trial)?;
            let (work, residual) = kick_points(
                &mut trial,
                &field.value.acceleration.particles,
                factor,
                drift,
            )?;
            dm_work += work;
            error += residual;
            // The moving solver applies D/2 at each kick. Use the same
            // cosmological impulse as for the particles, independently on each side.
            let gas_field = field
                .value
                .acceleration
                .gas
                .iter()
                .map(|a| a.map(|x| x * (2. * factor / t.drift)))
                .collect();
            fields.push(field);
            Ok(gas_field)
        })?;
        let [open, close] = fields.try_into().map_err(|_| "missing gravity call")?;
        check(
            report.events.len() == 1
                && report.events[0].event.synchronized
                && report.events[0].event.committed_cells == N
                && report.events[0].event.rejected_trials == 0
                && self.gas.synchronized().time() == self.setup.time(self.step + 1)?,
            "missed synchronized interval",
        )?;
        self.points = trial;
        self.step += 1;
        let gas_work = report.opening.work + report.closing.work;
        error += report.opening.work_residual + report.closing.work_residual;
        Ok(Step {
            open,
            close,
            faces,
            gas_work,
            dm_work,
            work_error: error,
            gcl: report.events[0].max_gcl,
        })
    }
}

fn kick_points(
    points: &mut [Point],
    acceleration: &[Vec3],
    kick: f64,
    drift: f64,
) -> Result<(f64, f64)> {
    check(points.len() == acceleration.len(), "point force inventory")?;
    let (mut work, mut residual) = (0., 0.);
    for (p, g) in points.iter_mut().zip(acceleration) {
        let before = p.canonical_momentum();
        let q = from_fn(|k| before[k] + kick * g[k]);
        let x = from_fn(|k| wrapped(p.position()[k] + drift * q[k]));
        let average = from_fn(|k| 0.5 * (before[k] + q[k]));
        let delta = p.mass() * kick * dot(*g, average);
        work += delta;
        residual += (0.5 * p.mass() * (dot(q, q) - dot(before, before)) - delta).abs();
        *p = Point::from_canonical_momentum(p.id(), p.mass(), x, q)?;
    }
    Ok((work, residual))
}

fn run(setup: Setup, policy: Option<sampling::Policy>) -> Result<()> {
    let timer = Instant::now();
    let mut run = State::new(setup)?;
    let mut pm = ParticleMesh::gaussian_split(setup.pm, 1., SOFTENING)?;
    let sampling = sampling::Sampling::new(policy, &run)?;
    if let Some(p) = policy {
        pm = pm.with_octree(0., cosmology::Multipole::Quadrupole)?;
        let (label, level) = p.label();
        let regime = if setup.expanding {
            "expanding"
        } else {
            "static"
        };
        println!("SITES regime={regime} policy={label} level={level}");
    }
    println!(
        "CASE version=1 regime={} seed={} pm={} steps={} restart={} refine={}",
        if setup.expanding {
            "expanding"
        } else {
            "static"
        },
        if setup.offset { "offset" } else { "uniform" },
        setup.pm,
        setup.steps,
        u8::from(setup.restart),
        u8::from(setup.refine)
    );
    let mut old = Sample::read(&run)?;
    print!("{}", old.text);
    let mut totals = measure::Totals::default();
    let mut start = old.eg + old.kd;
    let mut last = None;
    let mut largest = 0_f64;
    let mut mid = Vec::new();
    let mut tail = Vec::new();
    let half = setup.steps / 2;
    for i in 1..=setup.steps {
        let (step, mut text) = sampling.advance(&mut run, &pm)?;
        let new = Sample::read(&run)?;
        text.push_str(&step.record(&run, &old, &new, &mut totals)?);
        print!("{text}");
        if i == 1 {
            start += setup.a(0) * step.open.value.energy();
        }
        if setup.restart {
            if i == half {
                mid = run.save()?;
            }
            if i > half {
                tail.push(text);
            }
        }
        largest = largest.max(new.volume_change);
        last = Some(step.close);
        old = new;
    }
    drop(sampling);
    let last = last.ok_or("empty trajectory")?;
    check(
        run.gas.is_finished()
            && (old.eg + old.kd).is_finite()
            && (run.gas.synchronized().time() - WIDTH).abs() <= 1e-14,
        "wrong drift endpoint",
    )?;
    if setup.offset {
        check(
            largest > 1e-10 && totals.transported > 1e-10,
            "missing deformation or mass transfer",
        )?;
    }
    let end = old.eg + old.kd + setup.a(setup.steps) * last.value.energy();
    let closure = end - start - totals.expansion - totals.defect;
    check(
        closure.abs() <= 1e-11,
        "inconsistent cumulative energy accounting",
    )?;
    if setup.restart {
        let mut copy = State::restore(setup, &mid)?;
        // The retained stencil is a deterministic function of the named
        // initial mesh and the explicitly supplied policy, never of the
        // deformed midpoint. Rebuild it independently before the replay.
        let sampling = match policy {
            Some(_) => sampling::Sampling::new(policy, &State::new(setup)?)?,
            None => sampling::Sampling::default(),
        };
        let mut before = Sample::read(&copy)?;
        let mut replay = measure::Totals::default();
        for expected in tail {
            let (step, mut text) = sampling.advance(&mut copy, &pm)?;
            let after = Sample::read(&copy)?;
            text.push_str(&step.record(&copy, &before, &after, &mut replay)?);
            check(expected == text, "different restart records")?;
            before = after;
        }
        let bytes = run.save()?;
        check(copy.save()? == bytes, "different final checkpoint")?;
        println!(
            "RESTART start={half} rows={half} middle={} final={}",
            digest(&mid),
            digest(&bytes)
        );
    }
    if setup.refine {
        match Force::solve(&pm, run.gas.synchronized(), &run.points, 1)? {
            None => println!("REFINE status=budget"),
            Some(fine) => {
                let mut out = String::new();
                fine.refinement(&last, setup.steps, &mut out)?;
                print!("{out}");
            }
        }
    }
    let rss = peak_kib()?;
    let measure::Totals {
        work_error,
        mass_error,
        transported,
        expansion,
        defect,
    } = totals;
    let seconds = timer.elapsed().as_secs_f64();
    println!(
        "END steps={} work_error={work_error:.17e} mass_error={mass_error:.17e} transported={transported:.17e} expansion={expansion:.17e} defect={defect:.17e} closure={closure:.17e} seconds={seconds:.17e} rss_kib={rss}",
        setup.steps
    );
    Ok(())
}

fn peak_kib() -> Result<usize> {
    Ok(std::fs::read_to_string("/proc/self/status")?
        .lines()
        .find_map(|s| s.strip_prefix("VmHWM:"))
        .and_then(|v| v.trim().strip_suffix(" kB"))
        .ok_or("missing Linux high-water mark")?
        .parse()?)
}

fn main() -> Result<()> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let fields = args.iter().map(String::as_str).collect::<Vec<_>>();
    if let ["short-probe", rest @ ..] = fields.as_slice() {
        return mhd_parallel::with_threads(1, || power::short::run(rest))?;
    }
    if let [command @ ("power" | "balance"), rest @ ..] = fields.as_slice() {
        let case = power::Case::parse(rest)?;
        return mhd_parallel::with_threads(1, || power::run(case, *command == "balance"))?;
    }
    if let ["magnetic", rest @ ..] = fields.as_slice() {
        let case = magnetic::Case::parse(rest)?;
        return mhd_parallel::with_threads(1, || magnetic::run(case))?;
    }
    let (setup, policy) = if let ["sites", rest @ ..] = fields.as_slice() {
        let (setup, p) = sampling::Policy::parse(rest)?;
        (setup, Some(p))
    } else {
        (Setup::parse(&fields)?, None)
    };
    mhd_parallel::with_threads(1, || run(setup, policy))?
}
