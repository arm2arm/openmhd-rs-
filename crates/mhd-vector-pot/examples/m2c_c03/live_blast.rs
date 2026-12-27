//! A synchronized, gas-driven product-grid control for the periodic blast.
//! The fixed and boosted runs use the same compact faces and screen. The
//! separate seed path compares analytic material to the projected initial data.
use super::*;
use mhd_vector_pot::moving3::MeshMotion3;
use moving_mesh::three_d::LloydConfig3;

#[cfg(test)]
#[path = "live_blast/tests.rs"]
mod tests;

const THREADS: usize = 4;
const USAGE: &str =
    "expected live-blast seed|fixed|planes|boost 8|16 4 or live-blast fixed|planes|boost 16 4 half";

#[derive(Clone, Copy)]
struct Case<'a> {
    mode: &'a str,
    n: u32,
    half: bool,
}

impl<'a> Case<'a> {
    fn parse(args: &'a [String]) -> Result<Self> {
        let (mode, n, threads, half) = match args {
            [mode, n, threads] => (mode, n, threads, false),
            [mode, n, threads, clock] if n == "16" && mode != "seed" && clock == "half" => {
                (mode, n, threads, true)
            }
            _ => return Err(USAGE.into()),
        };
        if !matches!(mode.as_str(), "seed" | "fixed" | "planes" | "boost")
            || !matches!(n.as_str(), "8" | "16")
            || threads != "4"
        {
            return Err(USAGE.into());
        }
        Ok(Self {
            mode,
            n: n.parse()?,
            half,
        })
    }

    fn intervals(self) -> u32 {
        if self.half { 32 * self.n } else { 16 * self.n }
    }

    fn steps(self) -> usize {
        if self.mode == "seed" {
            0
        } else {
            self.intervals() as usize
        }
    }

    fn time(self, step: usize) -> f64 {
        Fixture::Blast.end_time() * step as f64 / f64::from(self.intervals())
    }

    fn initial(self) -> Result<PeriodicMhd3> {
        if self.mode == "seed" {
            let analytic = initialize(Fixture::Blast, self.n, Motion::Fixed)?;
            let projected = Case {
                mode: "fixed",
                ..self
            }
            .initial()?;
            let mut a = Vec::new();
            let mut b = Vec::new();
            write_endpoint(&mut a, &analytic, 0)?;
            write_endpoint(&mut b, &projected, 0)?;
            if a != b {
                return Err("analytic and projected blast seeds disagree".into());
            }
            return Ok(analytic);
        }
        let motion = if self.mode == "boost" {
            Motion::Boost1
        } else {
            Motion::Fixed
        };
        initialize_projected(Fixture::Blast, self.n, motion, None, FluxProfile::Compact)
    }

    fn motion(self) -> MeshMotion3 {
        if self.mode == "fixed" {
            MeshMotion3::Prescribed
        } else {
            MeshMotion3::Planes(LloydConfig3 {
                iterations: 0,
                sound_speed_fraction: None,
            })
        }
    }

    fn metadata(self, step: usize) -> String {
        format!(
            "LIVE_BLAST_V1 {} {} {THREADS} {} {step} {:016x}",
            self.mode,
            self.n,
            self.steps(),
            self.time(step).to_bits()
        )
    }

    fn save(self, sim: &PeriodicMhd3, step: usize) -> Result<Vec<u8>> {
        if step > self.steps() || sim.time().to_bits() != self.time(step).to_bits() {
            return Err("inconsistent live blast checkpoint time".into());
        }
        sim.checkpoint_bytes(self.metadata(step).as_bytes())
    }

    fn restore(self, bytes: &[u8], step: usize) -> Result<PeriodicMhd3> {
        let (sim, metadata) = PeriodicMhd3::from_checkpoint(bytes)?;
        if self.mode == "seed"
            || metadata != self.metadata(step).as_bytes()
            || sim.cells().len() != self.n.pow(3) as usize
            || sim.face_reconstruction() != FluxProfile::Compact.reconstruction()
            || sim.induction_correction() != InductionCorrection3::MeshScaledResidual
            || self.save(&sim, step)? != bytes
        {
            return Err("inconsistent live blast continuation".into());
        }
        Ok(sim)
    }
}

fn totals(cells: &[CellState3]) -> Conservative {
    std::array::from_fn(|k| cells.iter().map(|c| c.conserved[k]).sum())
}

#[derive(Default, Clone, Copy)]
struct Plane {
    path: Option<(i64, f64, f64, f64)>,
    volume: f64,
    weighted: f64,
    count: usize,
}

// Keep the original lattice labels through wraps. Record the actual path,
// independently summing the old primitives in persistent cell order.
fn write_planes(
    out: &mut Vec<u8>,
    step: usize,
    n: usize,
    old: &PeriodicMhd3,
    new: &PeriodicMhd3,
) -> Result<()> {
    let mut planes = vec![Plane::default(); 3 * n];
    let before = old.geometry().cells();
    let after = new.geometry().cells();
    if before.len() != n.pow(3) || after.len() != before.len() {
        return Err("blast generator inventory changed".into());
    }
    for (i, (a, b)) in before.iter().zip(after).enumerate() {
        let p = a.generator;
        let q = b.generator;
        if p.id != q.id || p.id.entity().counter() != i as u64 {
            return Err("blast generator order changed".into());
        }
        let velocity = new.generator_velocities()[&q.id];
        for (axis, &w) in velocity.iter().enumerate() {
            let index = i / n.pow(axis as u32) % n;
            let plane = &mut planes[axis * n + index];
            let x0 = p.position[axis] + p.winding.0[axis] as f64;
            let x1 = q.position[axis] + q.winding.0[axis] as f64;
            let path = (q.winding.0[axis], x0, x1, w);
            if plane
                .path
                .replace(path)
                .is_some_and(|previous| previous != path)
            {
                return Err("accepted path split a generator plane".into());
            }
            plane.volume += a.volume;
            plane.weighted += a.volume * old.primitives()[i].velocity[axis];
            plane.count += 1;
        }
    }
    for (i, plane) in planes.into_iter().enumerate() {
        if plane.count != n * n {
            return Err("incomplete blast generator plane".into());
        }
        let (winding, x0, x1, w) = plane.path.ok_or("empty blast plane")?;
        write!(out, "PLANE {step} {} {} {winding}", i / n, i % n)?;
        words(out, [x0, x1, w, plane.volume, plane.weighted])?;
    }
    Ok(())
}

fn advance(
    case: Case<'_>,
    sim: &mut PeriodicMhd3,
    step: usize,
    initial: Conservative,
) -> Result<Vec<u8>> {
    if step == 0 || step > case.steps() || sim.time().to_bits() != case.time(step - 1).to_bits() {
        return Err("invalid live blast step".into());
    }
    let start = sim.time();
    let end = case.time(step);
    let dt = end - start;
    // The production step_with_motion path, retaining its certified predictor
    // and the CFL limit after refreshing all velocity-dependent rates.
    let mut trial = sim.motion_trial(case.motion(), dt)?;
    let limit = trial.timestep_limit();
    let (report, predictor) = trial.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET)?;
    if trial.time().to_bits() != end.to_bits() {
        return Err("live blast missed its common endpoint".into());
    }
    let deformation = trial
        .geometry()
        .cells()
        .iter()
        .map(|c| (c.volume * f64::from(case.n.pow(3)) - 1.).abs())
        .fold(0., f64::max);
    let mut out = Vec::new();
    write!(out, "STEP {step}")?;
    words(&mut out, [start, end, dt, limit, deformation])?;
    write_planes(&mut out, step, case.n as usize, sim, &trial)?;
    let [first, second] = report.face_reconstruction_fallbacks;
    for (label, stage, cells, fallback) in [
        (
            "predictor",
            &report.predictor,
            predictor.cells.as_slice(),
            first,
        ),
        ("corrector", &report.corrector, trial.cells(), second),
    ] {
        let state = totals(cells);
        let change: Conservative = std::array::from_fn(|k| state[k] - initial[k]);
        let s21: Vec3 =
            std::array::from_fn(|k| stage.magnetic_transfers.iter().map(|e| e[k]).sum());
        write!(
            &mut out,
            "STAGE {step} {label} {} {fallback} {}",
            stage.solve.iterations,
            stage.exchanges.len()
        )?;
        words(
            &mut out,
            [
                stage.solve.rhs_norm,
                stage.solve.true_residual,
                stage.max_gcl_residual,
                stage.max_relative_sweep_correction,
                stage.min_density,
                stage.min_pressure,
            ]
            .into_iter()
            .chain(state)
            .chain(change)
            .chain(stage.mean_field)
            .chain(s21),
        )?;
    }
    *sim = trial;
    Ok(out)
}

fn run(out: &mut impl Write, case: Case<'_>) -> Result<()> {
    let mut sim = case.initial()?;
    let steps = case.steps();
    writeln!(
        out,
        "LIVE_BLAST_V1 {} {} {THREADS} {steps}",
        case.mode, case.n
    )?;
    writeln!(out, "STATE 0 {}", checkpoint_digest(&case.save(&sim, 0)?))?;
    write_endpoint(out, &sim, 0)?;
    if steps != 0 {
        let initial = totals(sim.cells());
        let mid = steps / 2;
        for j in 1..=mid {
            out.write_all(&advance(case, &mut sim, j, initial)?)?;
        }
        let bytes = case.save(&sim, mid)?;
        let middle = checkpoint_digest(&bytes);
        writeln!(out, "MID {mid} {middle}")?;
        let mut tail = Vec::with_capacity(mid);
        for j in mid + 1..=steps {
            let record = advance(case, &mut sim, j, initial)?;
            out.write_all(&record)?;
            tail.push(record);
        }
        let final_bytes = case.save(&sim, steps)?;
        let mut replay = case.restore(&bytes, mid)?;
        for (j, expected) in (mid + 1..=steps).zip(tail) {
            if advance(case, &mut replay, j, initial)? != expected {
                return Err(format!("live blast restart diverged at step {j}").into());
            }
        }
        if case.save(&replay, steps)? != final_bytes {
            return Err("live blast restart changed endpoint bytes".into());
        }
        let digest = checkpoint_digest(&final_bytes);
        writeln!(out, "STATE {steps} {digest}")?;
        write_endpoint(out, &sim, steps)?;
        writeln!(out, "RESTART {mid} {} {middle} {digest}", steps - mid)?;
    }
    writeln!(out, "END {steps}")?;
    Ok(())
}

pub(super) fn dispatch(args: &[String]) -> Result<()> {
    let case = Case::parse(args)?;
    moving_mesh::parallel::with_threads(THREADS, || -> Result<()> {
        let mut out = io::BufWriter::new(io::stdout().lock());
        run(&mut out, case)?;
        out.flush()?;
        Ok(())
    })?
}
