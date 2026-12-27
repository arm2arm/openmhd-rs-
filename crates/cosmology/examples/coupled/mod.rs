//! C2 two-component controls. Unit periodic box and G=1. The gas grid
//! is stationary in comoving coordinates. This is a fixed-resolution pilot.
use cosmology::{
    ComovingParticle as Point, EntityId, FlatLambdaCdm, Multipole, ParticleId, ParticleMesh, Vec3,
};
use galaxy_types::CellId;
use mhd_core::{IdealGas, Primitive, dot};
use mhd_vector_pot::moving3::{
    CellState3, CoupledMethods3, FaceReconstruction3, InductionCorrection3, Model3, PeriodicMhd3,
    Result,
};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3};
use std::f64::consts::{PI, TAU};
mod budget;
mod crossing;
mod paired;
mod restart;

const GAMMA: f64 = 5. / 3.;
const FB: f64 = 0.16;
const DEFAULT_SOFTENING: f64 = 1. / 16.;
const STATIC_END: f64 = 0.04;
const A0: f64 = 0.25;
const A1: f64 = 0.3125;

#[derive(Debug, Clone, Copy, PartialEq)]
enum Case {
    Uniform,
    Offset,
    Expansion,
    Mode,
    Warm,
    Crossing,
}
impl Case {
    fn background(self) -> Result<Option<FlatLambdaCdm>> {
        Ok(match self {
            Self::Uniform | Self::Offset => None,
            Self::Expansion | Self::Mode | Self::Warm | Self::Crossing => {
                Some(FlatLambdaCdm::new(1., 1., 1.)?)
            }
        })
    }

    fn gas_state(self, x: Vec3, n: usize, mean: f64) -> Primitive {
        if self == Self::Crossing {
            return crossing::gas(x[0], n, mean);
        }
        let half = PI / n as f64;
        let sinc = half.sin() / half;
        let factor = match self {
            Self::Offset => 1. + sinc * dot([0.08, 0.04, 0.02], x.map(|v| (TAU * v).cos())),
            Self::Mode | Self::Warm => 1. + 1e-3 * sinc * (TAU * x[0]).cos(),
            _ => 1.,
        };
        let mut velocity = [0.; 3];
        if matches!(self, Self::Mode | Self::Warm) {
            velocity[0] = -A0.sqrt() * 1e-3 * sinc * (TAU * x[0]).sin() / TAU;
        }
        let sound = match self {
            Self::Mode | Self::Expansion => 0.002,
            Self::Warm => 0.12,
            _ => 0.25,
        };
        Primitive {
            density: mean * factor,
            velocity,
            pressure: mean * sound * sound * factor.powf(GAMMA) / GAMMA,
            magnetic: [0.; 3],
        }
    }

    fn make(self, n: usize, face: FaceReconstruction3) -> Result<(PeriodicMhd3, Vec<Point>)> {
        let mass = self.background()?.map_or(1., |bg| bg.mean_density_today());
        let cells = n.pow(3);
        let mut dm = Vec::with_capacity(cells);
        let mut sites = Vec::with_capacity(cells);
        for i in 0..cells {
            let at = [i % n, i / n % n, i / n / n];
            sites.push(Generator3 {
                id: CellId::new(EntityId::new(1, i as u64)),
                position: at.map(|j| (j as f64 + 0.5) / n as f64),
                winding: Image3::ZERO,
            });
            let mut x = at.map(|j| j as f64 / n as f64);
            let mut q = [0.; 3];
            if self == Self::Offset {
                for (k, value) in x.iter_mut().enumerate() {
                    *value -=
                        [0.06, 0.03, 0.02][k] * (TAU * *value - [1., 0.7, 0.3][k]).sin() / TAU;
                }
            } else if matches!(self, Self::Mode | Self::Warm | Self::Crossing) {
                let shift = if self == Self::Crossing {
                    crossing::displacement(x[0])
                } else {
                    -1e-3 * (TAU * x[0]).sin() / TAU
                };
                x[0] += shift;
                q[0] = A0.sqrt() * shift;
            }
            dm.push(Point::from_canonical_momentum(
                ParticleId::new(EntityId::new(2, i as u64)),
                (1. - FB) * mass / cells as f64,
                x.map(wrap),
                q,
            )?);
        }
        let eos = IdealGas::new(GAMMA)?;
        let sim = PeriodicMhd3::from_conserved_integrals_with_methods(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
            sites.iter().map(|g| (g.id, [0.; 3])).collect(),
            Model3 {
                eos,
                mean_field: [0.; 3],
                reference_velocity: [0.; 3],
                field_scale: 1.,
            },
            CoupledMethods3 {
                face,
                correction: InductionCorrection3::MeshScaledResidual,
                ..CoupledMethods3::default()
            },
            |geometry, owner| {
                let cell = geometry.cell(owner)?;
                let q = self.gas_state(cell.generator.position, n, FB * mass);
                Ok(CellState3 {
                    conserved: eos.conservative(q)?.map(|v| cell.volume * v),
                    potential: [0.; 3],
                    phi: 0.,
                })
            },
        )?;
        Ok((sim, dm))
    }
}

fn add(x: Vec3, y: Vec3) -> Vec3 {
    std::array::from_fn(|k| x[k] + y[k])
}
fn mul(x: Vec3, a: f64) -> Vec3 {
    x.map(|v| a * v)
}
fn norm(x: Vec3) -> f64 {
    dot(x, x).sqrt()
}

fn catalogue(gas: &PeriodicMhd3, dm: &[Point]) -> Result<Vec<Point>> {
    let mut list = Vec::with_capacity(gas.cells().len() + dm.len());
    for (state, cell) in gas.cells().iter().zip(gas.geometry().cells()) {
        let [m, x, y, z, _] = state.conserved;
        let position = add(cell.generator.position, cell.centroid_offset);
        list.push(Point::from_canonical_momentum(
            ParticleId::new(cell.generator.id.entity()),
            m,
            position,
            [x / m, y / m, z / m],
        )?);
    }
    list.extend_from_slice(dm);
    Ok(list)
}

pub struct Field {
    pub force: Vec<Vec3>,
    pub potential: Vec<f64>,
    /// Potential at the right boundary of each x layer. Only the
    /// independent plane-symmetric reference supplies these values.
    pub layer_faces: Option<Vec<f64>>,
    pub mesh: f64,
    pub self_term: f64,
    pub tree: f64,
    pub groups: u64,
    pub pair_count: u64,
}

/// Optional observations on either side of the bounded layer experiment.
/// The middle (fluid) update remains in Execution::hydro.
pub trait CommonEpoch {
    /// Number of exact synchronized steps registered for this grid and clock.
    /// No continuation may extend the selected physical interval.
    fn last_step(&self, side: usize, clock: usize) -> Option<usize>;

    fn start(
        &self,
        step: usize,
        clock: usize,
        interval: [f64; 5],
        gas: &PeriodicMhd3,
        dm: &[Point],
        field: &Field,
    ) -> Result<()>;

    fn finish(
        &self,
        gas: &PeriodicMhd3,
        dm: &[Point],
        field: &Field,
        closing: &[Vec3],
        opening_debit: &[f64],
        pending: &[f64],
    ) -> Result<()>;
}

/// The gravity model must be known before loading a checkpoint or evaluating a field.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Gravity {
    TreePm,
    Layer,
    PairedLayer,
}

/// The serial and MPI examples share the same face policy. The isolated
/// layer experiment can also compare the existing limited-linear policy.
pub trait Execution {
    fn gravity(&self) -> Gravity {
        Gravity::TreePm
    }
    /// One-step experiments without a native restart identity must neither
    /// consume nor publish a checkpoint under a different method's name.
    fn first_step_only(&self) -> bool {
        false
    }
    fn common_epoch(&self) -> Option<&dyn CommonEpoch> {
        None
    }
    fn reconstruction(&self) -> FaceReconstruction3 {
        FaceReconstruction3::CartesianDriftHlld
    }
    fn primary(&self) -> bool {
        true
    }
    fn agree(&self, _bytes: &[u8]) -> Result<()> {
        Ok(())
    }
    fn hydro(
        &self,
        gas: &mut PeriodicMhd3,
        dt: f64,
    ) -> Result<mhd_vector_pot::moving3::StepReport3> {
        gas.step(dt)
    }
    fn field(&self, mesh: &ParticleMesh, list: &[Point]) -> Result<Field> {
        let mut force = mesh.tree_long(list, 1.)?;
        let short = mesh.tree_short(list, 1.)?;
        for (a, b) in force.iter_mut().zip(short.acceleration) {
            *a = add(*a, b);
        }
        let e = mesh.mesh_energy(list, 1.)?;
        let potential = e
            .potential
            .iter()
            .zip(short.potential)
            .map(|(x, y)| x + y)
            .collect();
        Ok(Field {
            force,
            potential,
            layer_faces: None,
            mesh: e.pairs(),
            self_term: e.diagonal,
            tree: short.energy,
            groups: short.accepted_groups,
            pair_count: short.covered_pairs,
        })
    }
}

pub struct Serial;
impl Execution for Serial {}

fn impulse(list: &[Point], v: &[Vec3]) -> Vec3 {
    list.iter()
        .zip(v)
        .fold([0.; 3], |p, (i, &a)| add(p, mul(a, i.mass())))
}

fn kick(
    gas: &mut PeriodicMhd3,
    dm: &mut [Point],
    force: &[Vec3],
    dt: f64,
    work: Option<&[f64]>,
) -> Result<f64> {
    let n = gas.cells().len();
    if force.len() != n + dm.len() {
        return Err("force inventory".into());
    }
    let mut previous = Vec::with_capacity(n);
    for (c, &g) in gas.cells().iter().zip(force) {
        let [m, x, y, z, e] = c.conserved;
        let v = [x / m, y / m, z / m];
        previous.push((m, e, dt * m * dot(g, add(v, mul(g, 0.5 * dt)))));
    }
    if let Some(w) = work {
        gas.kick_fixed_unmagnetized_gas_with_work(&force[..n], dt, w)?;
    } else {
        gas.kick_fixed_unmagnetized_gas(&force[..n], dt)?;
    }
    let mut residual = 0.;
    for (i, (c, (m, e, w))) in gas.cells().iter().zip(previous).enumerate() {
        if c.conserved[0] != m {
            return Err("kick changed gas mass".into());
        }
        residual += ((c.conserved[4] - e) - work.map_or(w, |supplied| supplied[i])).abs();
    }
    for (p, &g) in dm.iter_mut().zip(&force[n..]) {
        let v = p.canonical_momentum();
        let q = add(v, mul(g, dt));
        *p = Point::from_canonical_momentum(p.id(), p.mass(), p.position(), q)?;
        residual += p.mass()
            * (0.5 * (dot(q, q) - dot(v, v)) - dt * dot(g, add(v, mul(g, 0.5 * dt)))).abs();
    }
    Ok(residual)
}

fn wrap(x: f64) -> f64 {
    let y = x.rem_euclid(1.);
    if y == 1. { 0. } else { y }
}

fn drift(dm: &mut [Point], dt: f64) -> Result<()> {
    for p in dm {
        let q = p.canonical_momentum();
        let x = add(p.position(), mul(q, dt)).map(wrap);
        *p = Point::from_canonical_momentum(p.id(), p.mass(), x, q)?;
    }
    Ok(())
}

fn mode(list: &[Point]) -> [f64; 2] {
    let mut z = [0., 0.];
    let mut mass = 0.;
    for p in list {
        let (s, c) = (TAU * p.position()[0]).sin_cos();
        z[0] += p.mass() * c;
        z[1] += p.mass() * s;
        mass += p.mass();
    }
    z.map(|v| 2. * v / mass)
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub(super) struct Setup {
    case: Case,
    side: usize,
    pm: usize,
    steps: usize,
    theta: f64,
    softening: f64,
    face_work: bool,
    gravity: Gravity,
    face: FaceReconstruction3,
}

impl Setup {
    pub(super) fn parse(args: &[String]) -> Result<(Self, &[String])> {
        Self::parse_clock(args, None)
    }

    fn parse_clock<'a>(
        args: &'a [String],
        common: Option<&dyn CommonEpoch>,
    ) -> Result<(Self, &'a [String])> {
        let [name, n, m, s, t, tail @ ..] = args else {
            return Err(
                "expected CASE SIDE PM STEPS THETA [--softening EPS] [--face-work] [--checkpoint-steps K] [--stop-at-step J] [resume CHECKPOINT]".into(),
            );
        };
        let case = match name.as_str() {
            "uniform" => Case::Uniform,
            "offset" => Case::Offset,
            "expansion" => Case::Expansion,
            "mode" => Case::Mode,
            "warm" => Case::Warm,
            "crossing" => Case::Crossing,
            _ => return Err("unknown coupled case".into()),
        };
        let (softening, tail) = match tail {
            [flag, value, rest @ ..] if flag == "--softening" => (value.parse()?, rest),
            [flag] if flag == "--softening" => return Err("missing comoving softening".into()),
            _ => (DEFAULT_SOFTENING, tail),
        };
        let (face_work, tail) = match tail {
            [flag, rest @ ..] if flag == "--face-work" => (true, rest),
            _ => (false, tail),
        };
        let setup = Self {
            face_work,
            gravity: Gravity::TreePm,
            face: FaceReconstruction3::CartesianDriftHlld,
            case,
            side: n.parse()?,
            pm: m.parse()?,
            steps: s.parse()?,
            theta: t.parse()?,
            softening,
        };
        // A registered common epoch uses the count for the entire reference
        // expansion only as a denominator. The fresh stop below must match
        // its exact, much shorter execution budget. All other runs and
        // checkpoint readers keep the full-history limit.
        let bounded_trial = setup.case == Case::Crossing
            && setup.face_work
            && setup.softening == 1. / 16.
            && setup.side == 16
            && matches!(setup.steps, 6144 | 12288)
            && common.and_then(|c| c.last_step(setup.side, setup.steps)) == Some(setup.steps / 192);
        if !matches!(setup.side, 4 | 8 | 16 | 32 | 64)
            || !matches!(setup.pm, 32 | 48 | 64 | 96 | 128)
            || (!(1..=4096).contains(&setup.steps) && !bounded_trial)
            || !(0.0..=0.5).contains(&setup.theta)
        {
            return Err("unsupported coupled controls".into());
        }
        // Match the capacity used for both initial geometry and checkpoint restore.
        // Validate the side first so this product cannot overflow.
        if setup.side.pow(3) > HalfSpaceOracle3::MAX_PRODUCT_GENERATORS {
            return Err(
                "this gas grid requires a build with --features large-geometry-budget".into(),
            );
        }
        if !(softening > 0. && 2.8 * softening < 0.5) {
            return Err("spline radius must lie inside the periodic half box".into());
        }
        Ok((setup, tail))
    }

    fn a(self, step: usize) -> f64 {
        let end = if self.case == Case::Crossing {
            crossing::END
        } else {
            A1
        };
        match self.case {
            Case::Uniform | Case::Offset => 1.,
            _ if step == self.steps => end,
            _ => A0 * ((end / A0).ln() * step as f64 / self.steps as f64).exp(),
        }
    }

    fn factors(self, step: usize) -> Result<(f64, f64, f64)> {
        if step >= self.steps {
            return Err("step outside coupled interval".into());
        }
        if let Some(bg) = self.case.background()? {
            Ok(bg.step_factors(self.a(step), self.a(step + 1))?)
        } else {
            let dt = STATIC_END / self.steps as f64;
            Ok((0.5 * dt, dt, 0.5 * dt))
        }
    }

    fn mesh(self) -> Result<ParticleMesh> {
        Ok(
            ParticleMesh::gaussian_split_tsc(self.pm, 1., self.softening)?
                .with_octree(self.theta, Multipole::Quadrupole)?,
        )
    }
}

/// A checkpoint is made only between complete synchronized steps. A failed
/// kick or hydro stage consumes the trial and cannot advance the accepted file.
pub(super) struct State {
    pub gas: PeriodicMhd3,
    pub dm: Vec<Point>,
    pub step: usize,
}

impl State {
    fn initial(setup: Setup) -> Result<Self> {
        let (gas, dm) = setup.case.make(setup.side, setup.face)?;
        Ok(Self { gas, dm, step: 0 })
    }

    fn evaluate(&self, mesh: &ParticleMesh, exec: &impl Execution) -> Result<budget::Sample> {
        let list = catalogue(&self.gas, &self.dm)?;
        let gravity = exec.field(mesh, &list)?;
        budget::Sample::new(&self.gas, list, gravity)
    }

    fn advance(
        mut self,
        setup: Setup,
        mesh: &ParticleMesh,
        old: &budget::Sample,
        exec: &impl Execution,
    ) -> Result<(Self, budget::Sample, budget::Work)> {
        let (before, dt, after) = setup.factors(self.step)?;
        let a = setup.a(self.step);
        let b = setup.a(self.step + 1);
        let ledger = exec.common_epoch();
        if let Some(record) = ledger {
            record.start(
                self.step + 1,
                setup.steps,
                [a, b, before, dt, after],
                &self.gas,
                &self.dm,
                &old.gravity,
            )?;
        }
        // The first impulse predicts the velocity for the Riemann problem.
        // Debit only its actual energy increment from the subsequent face work.
        let mut pending = setup.face_work.then(|| {
            self.gas
                .cells()
                .iter()
                .map(|c| c.conserved[4])
                .collect::<Vec<_>>()
        });
        let mut residual = kick(
            &mut self.gas,
            &mut self.dm,
            &old.gravity.force,
            before,
            None,
        )?;
        if let Some(remaining) = pending.as_mut() {
            for (w, c) in remaining.iter_mut().zip(self.gas.cells()) {
                *w -= c.conserved[4];
            }
        }
        let fraction = dt / self.gas.timestep_limit();
        if !fraction.is_finite() || fraction > 1. {
            return Err("hydro clock exceeds CFL".into());
        }
        let report = exec.hydro(&mut self.gas, dt)?;
        drift(&mut self.dm, dt)?;
        // Both components now have their endpoint masses and coordinates.
        // Velocity does not enter the force or the potential.
        let gravity = exec.field(mesh, &catalogue(&self.gas, &self.dm)?)?;
        // Save the actual debit before from_faces adds the work of each
        // transfer. The ordinary solver needs only the running balance.
        let debit = ledger.and_then(|_| pending.clone());
        let transport =
            budget::Transport::from_faces(&report, old, &gravity, a, b, pending.as_deref_mut())?;
        // Keep the sampled gravitational field for diagnostics and the next
        // opening kick. Only this closing impulse can be changed.
        let correction = if setup.gravity == Gravity::PairedLayer {
            Some(paired::closing(
                &self.gas,
                &gravity,
                after,
                pending.as_deref().ok_or("missing layer work")?,
            )?)
        } else {
            None
        };
        let closing = correction
            .as_ref()
            .map_or(&gravity.force, |(force, _)| force);
        residual += kick(
            &mut self.gas,
            &mut self.dm,
            closing,
            after,
            pending.as_deref(),
        )?;
        if let Some(record) = ledger {
            record.finish(
                &self.gas,
                &self.dm,
                &gravity,
                closing,
                debit.as_deref().ok_or("missing opening debit")?,
                pending.as_deref().ok_or("missing closing work")?,
            )?;
        }
        let list = catalogue(&self.gas, &self.dm)?;
        let new = budget::Sample::new(&self.gas, list, gravity)?;
        let mut work = budget::Work::measure(transport, old, &new, a, b);
        if let Some((_, stats)) = correction {
            work.paired = stats;
        }
        work.kick_error = residual;
        work.cfl = fraction;
        self.step += 1;
        Ok((self, new, work))
    }
}

pub fn run(args: &[String], exec: &impl Execution) -> Result<()> {
    let writer: Box<dyn std::io::Write> = if exec.primary() {
        Box::new(std::io::stdout().lock())
    } else {
        Box::new(std::io::sink())
    };
    run_in(
        args,
        exec,
        std::path::Path::new("."),
        std::io::BufWriter::new(writer),
    )
}

pub(crate) fn run_in(
    args: &[String],
    exec: &impl Execution,
    output: &std::path::Path,
    mut trace: impl std::io::Write,
) -> Result<()> {
    exec.agree(args.join("\0").as_bytes())?;
    let common = exec.common_epoch();
    let (mut setup, tail) = match common {
        Some(ledger) => Setup::parse_clock(args, Some(ledger))?,
        None => Setup::parse(args)?,
    };
    setup.face = exec.reconstruction();
    setup.gravity = exec.gravity();
    if setup.gravity != Gravity::TreePm && (setup.case != Case::Crossing || !setup.face_work) {
        return Err("layer gravity requires the crossing with face work".into());
    }
    let first_only = exec.first_step_only();
    if first_only && tail != ["--stop-at-step", "1"] {
        return Err("unrestartable trial requires a fresh first step".into());
    }
    if let Some(record) = common {
        let target = record.last_step(setup.side, setup.steps);
        if setup.gravity != Gravity::PairedLayer
            || setup.softening != 1. / 16.
            || !matches!(tail, [flag, stop] if flag == "--stop-at-step"
                && target.is_some_and(|j| *stop == j.to_string()))
        {
            return Err("common epoch requires a fresh paired trial with the registered grid, step count and stop".into());
        }
    }
    let plan = restart::Plan::parse(tail, setup.steps)?;
    let mut state = match plan.resume {
        None => State::initial(setup)?,
        Some(file) => State::restore(setup, &std::fs::read(file)?)?,
    };
    if plan.resume.is_some() {
        exec.agree(&state.checkpoint(setup)?)?;
    }
    let stop = plan.target(state.step, setup.steps)?;
    let mesh = setup.mesh()?;
    let mut sample = state.evaluate(&mesh, exec)?;
    sample.write(&mut trace, setup, &state, &budget::Work::default(), true)?;
    while state.step < stop {
        let (next, new, work) = state.advance(setup, &mesh, &sample, exec)?;
        state = next;
        sample = new;
        sample.write(&mut trace, setup, &state, &work, false)?;
        let paths = plan.paths(state.step, setup.steps);
        if !first_only && common.is_none() && paths.iter().any(Option::is_some) {
            let bytes = state.checkpoint(setup)?;
            exec.agree(&bytes)?;
            if exec.primary() {
                trace.flush()?;
                for name in paths.into_iter().flatten() {
                    mhd_io::write_atomic(&output.join(name), &bytes)?;
                }
            }
        }
    }
    trace.flush()?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn small(case: Case) -> Setup {
        Setup {
            case,
            side: 4,
            pm: 32,
            steps: 4,
            theta: 0.,
            softening: DEFAULT_SOFTENING,
            face_work: false,
            gravity: Gravity::TreePm,
            face: FaceReconstruction3::CartesianDriftHlld,
        }
    }

    #[test]
    fn opened_tree_matches_bucket_force_on_the_joint_catalogue() -> Result<()> {
        let opt = small(Case::Offset);
        let s = State::initial(opt)?;
        let p = catalogue(&s.gas, &s.dm)?;
        let v = opt.mesh()?.forces(&p, 1.)?;
        let reference = ParticleMesh::gaussian_split_tsc(32, 1., opt.softening)?.forces(&p, 1.)?;
        assert!(
            reference
                .iter()
                .zip(&v)
                .all(|(&x, &y)| norm(add(x, mul(y, -1.))) < 2e-12)
        );
        let n = s.dm.len();
        assert!(norm(impulse(&p[..n], &v[..n])) > 1e-8);
        assert!(norm(impulse(&p, &v)) < 2e-13);
        Ok(())
    }

    #[test]
    fn ordinary_clocks_keep_the_full_history_limit() {
        for steps in [0, 1, 4096, 4097, 6144, 12288, usize::MAX] {
            let args = [
                "crossing",
                "16",
                "64",
                &steps.to_string(),
                "0",
                "--face-work",
            ]
            .map(str::to_owned);
            assert_eq!(Setup::parse(&args).is_ok(), (1..=4096).contains(&steps));
        }
    }

    #[test]
    fn grid_size_respects_compiled_geometry_capacity() {
        for side in [32, 64, 128, usize::MAX] {
            let args = ["mode", &side.to_string(), "128", "8", "0"].map(str::to_owned);
            let result = Setup::parse(&args);
            match side {
                32 => assert!(result.is_ok()),
                64 => {
                    let available = HalfSpaceOracle3::MAX_PRODUCT_GENERATORS >= 64 * 64 * 64;
                    assert_eq!(result.is_ok(), available);
                    if !available {
                        assert!(
                            result
                                .err()
                                .unwrap()
                                .to_string()
                                .contains("--features large-geometry-budget")
                        );
                    }
                }
                _ => assert!(result.is_err()),
            }
        }
    }

    #[test]
    fn softening_is_explicit_and_bound_to_the_native_restart() -> Result<()> {
        let args = ["mode", "4", "32", "4", "0"].map(str::to_owned);
        let (base, tail) = Setup::parse(&args)?;
        assert!(tail.is_empty());
        assert_eq!(base.softening, 1. / 16.);
        let parse = |value: &str| {
            let mut input = args.to_vec();
            input.extend(["--softening", value, "resume", "middle.chk"].map(str::to_owned));
            Setup::parse(&input).map(|(opt, rest)| {
                assert_eq!(rest, ["resume", "middle.chk"]);
                opt
            })
        };
        for bad in ["0", "-0.1", "inf", "NaN", "0.2", "bad"] {
            assert!(parse(bad).is_err());
        }
        let fine = parse("0.03125")?;
        assert_eq!(fine.softening, 1. / 32.);
        let initial = State::initial(base)?;
        let bytes = initial.checkpoint(base)?;
        assert_eq!(initial.checkpoint(parse("0.0625")?)?, bytes);
        assert!(State::restore(fine, &bytes).is_err());
        let bytes = initial.checkpoint(fine)?;
        assert_eq!(State::restore(fine, &bytes)?.checkpoint(fine)?, bytes);
        Ok(())
    }

    #[test]
    fn changing_the_face_policy_requires_a_matching_native_state() -> Result<()> {
        let drift = small(Case::Crossing);
        let linear = Setup {
            face: FaceReconstruction3::LimitedLinear,
            ..drift
        };
        let a = State::initial(drift)?;
        let b = State::initial(linear)?;
        assert_eq!(a.gas.cells().len(), b.gas.cells().len());
        for (u, v) in a.gas.cells().iter().zip(b.gas.cells()) {
            assert_eq!(u.conserved, v.conserved);
            assert_eq!(u.potential, v.potential);
            assert_eq!(u.phi, v.phi);
        }
        for (u, v) in a.dm.iter().zip(&b.dm) {
            assert_eq!(u.id(), v.id());
            assert_eq!(u.mass(), v.mass());
            assert_eq!(u.position(), v.position());
            assert_eq!(u.canonical_momentum(), v.canonical_momentum());
        }
        let ordinary = a.checkpoint(drift)?;
        let other = b.checkpoint(linear)?;
        assert!(State::restore(linear, &ordinary).is_err());
        assert!(State::restore(drift, &other).is_err());
        assert_eq!(State::restore(linear, &other)?.checkpoint(linear)?, other);
        Ok(())
    }

    #[test]
    fn sealing_binds_both_clocks_and_all_particles() -> Result<()> {
        let opt = small(Case::Mode);
        let m = opt.mesh()?;
        let s = State::initial(opt)?;
        let f = s.evaluate(&m, &Serial)?;
        let (s, _, w) = s.advance(opt, &m, &f, &Serial)?;
        assert!(w.kick_error < 1e-14);
        let mut bytes = s.checkpoint(opt)?;
        let copy = State::restore(opt, &bytes)?;
        assert_eq!(copy.checkpoint(opt)?, bytes);
        for changed in [
            Setup { pm: 48, ..opt },
            Setup { steps: 8, ..opt },
            Setup {
                case: Case::Warm,
                ..opt
            },
        ] {
            assert!(State::restore(changed, &bytes).is_err());
        }
        let k = bytes.len() / 2;
        bytes[k] ^= 1;
        assert!(State::restore(opt, &bytes).is_err());
        Ok(())
    }

    #[test]
    fn uniform_expansion_keeps_comoving_pressure_and_centroids() -> Result<()> {
        let opt = small(Case::Expansion);
        let s = State::initial(opt)?;
        let m = opt.mesh()?;
        let f = s.evaluate(&m, &Serial)?;
        let p = s.gas.primitives()[0].pressure;
        let (e, _, _) = s.advance(opt, &m, &f, &Serial)?;
        assert!(
            e.gas
                .primitives()
                .iter()
                .all(|q| (q.pressure / p - 1.).abs() < 1e-11 && norm(q.velocity) < 1e-12)
        );
        assert!(e.dm.iter().all(|p| norm(p.canonical_momentum()) < 1e-12));
        assert_eq!(wrap(-1e-25), 0.);
        Ok(())
    }
}
