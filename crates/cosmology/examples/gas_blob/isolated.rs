//! Fixed periodic gas with the isolated gravity of all centroid masses.
//! Compare kinetic kicks, face work and an experimental impulse projection.
use super::*;
use cosmology::{ShortForces, isolated_share_with_lanes};
use mhd_vector_pot::moving3::{
    StepReport3,
    ledger::{HeunFaceLedger3, HeunMomentumLedger3},
};
use moving_mesh::three_d::FaceKey3;
use std::{collections::BTreeMap, fs::File, num::NonZeroUsize};

#[path = "isolated/joint.rs"]
pub(super) mod joint;
#[path = "isolated/live.rs"]
pub(super) mod live;
#[path = "isolated/opening.rs"]
pub(super) mod opening;
#[path = "isolated/projected.rs"]
mod projected;
#[path = "isolated/stencil.rs"]
pub(super) mod stencil;
#[path = "isolated/torque.rs"]
mod torque;

const EPS: f64 = 1. / 16.;
const USAGE: &str =
    "expected --isolated kinetic|face guide|zero plus|minus 8|16 --surface FILE --work FILE";

#[derive(Clone, Copy, PartialEq, Eq)]
enum Rule {
    Kinetic,
    Face,
    Projected,
    Joint,
    Live,
    Stencil,
}

struct Options<'a> {
    rule: Rule,
    seed: Seed,
    spin: Spin,
    grid: Grid,
    surface: &'a str,
    work: &'a str,
    fraction: f64,
}

fn parse(args: &[String]) -> Result<Options<'_>> {
    let [
        rule,
        seed,
        spin,
        side,
        surface_flag,
        surface,
        work_flag,
        work,
    ] = args
    else {
        return Err(USAGE.into());
    };
    if surface_flag != "--surface"
        || work_flag != "--work"
        || surface == work
        || surface.is_empty()
        || work.is_empty()
    {
        return Err(USAGE.into());
    }
    let rule = match rule.as_str() {
        "kinetic" => Rule::Kinetic,
        "face" => Rule::Face,
        _ => return Err(USAGE.into()),
    };
    options(rule, seed, spin, side, surface, work)
}

fn options<'a>(
    rule: Rule,
    seed: &str,
    spin: &str,
    side: &str,
    surface: &'a str,
    work: &'a str,
) -> Result<Options<'a>> {
    let seed = match seed {
        "guide" => Seed::Guide,
        "zero" => Seed::ZeroMhd,
        _ => return Err(USAGE.into()),
    };
    let spin = match spin {
        "plus" => Spin::Plus,
        "minus" => Spin::Minus,
        _ => return Err(USAGE.into()),
    };
    let side = match side {
        "8" => 8,
        "16" => 16,
        "32" if rule == Rule::Projected => 32,
        _ => return Err(USAGE.into()),
    };
    Ok(Options {
        rule,
        seed,
        spin,
        grid: Grid { side, steps: 32 },
        surface,
        work,
        fraction: 0.5,
    })
}

fn pairs(points: &[ComovingParticle]) -> Result<ShortForces> {
    // Keep the original accumulation order on the two reference grids.
    // The finer projected grid fixes the reduction independently of Rayon.
    let lanes = if points.len() == 32_usize.pow(3) {
        projected::FINE_LANES
    } else {
        NonZeroUsize::MIN
    };
    pairs_with_lanes(points, lanes)
}

fn pairs_with_lanes(points: &[ComovingParticle], lanes: NonZeroUsize) -> Result<ShortForces> {
    let one = NonZeroUsize::MIN;
    let field = isolated_share_with_lanes(points, G, EPS, 0., 0, one, lanes)?;
    let n = points.len() as u64;
    let expected = n * (n - 1) / 2;
    if field.exact_pairs != expected
        || field.covered_pairs != expected
        || field.accepted_groups != 0
    {
        return Err("isolated gravity requires all distinct pairs exactly once".into());
    }
    Ok(field)
}

fn field(gas: &PeriodicMhd3, uniform: bool) -> Result<ShortForces> {
    // Work and force arrays use this same ID order throughout the fixed mesh.
    for (i, c) in gas.geometry().cells().iter().enumerate() {
        if c.generator.id.entity() != EntityId::new(1, i as u64) {
            return Err("unexpected isolated cell order".into());
        }
    }
    pairs(&particles(gas, uniform)?)
}

/// With fixed centres and symmetric pair kernel, ΔU = Σ phi_bar_i Δm_i.
/// A positive accepted exchange removes mass from lo. Both owners receive
/// half its potential drop, even across a periodic gas seam. The potential
/// itself belongs to the isolated box and has no periodic image correction.
fn face_work(
    old: &[f64],
    new: &[f64],
    exchanges: &BTreeMap<FaceKey3, [f64; 8]>,
) -> Result<Vec<f64>> {
    if old.len() != new.len() {
        return Err("inconsistent potential inventory".into());
    }
    let phi: Vec<_> = old.iter().zip(new).map(|(a, b)| 0.5 * (a + b)).collect();
    let mut work = vec![0.; phi.len()];
    for (&key, flux) in exchanges {
        let FaceKey3::Interior { lo, hi, .. } = key else {
            return Err("wall in periodic MHD".into());
        };
        let i = lo.entity().counter() as usize;
        let j = hi.entity().counter() as usize;
        if i >= j || j >= phi.len() {
            return Err("invalid isolated face IDs".into());
        }
        let half = 0.5 * flux[0] * (phi[i] - phi[j]);
        work[i] += half;
        work[j] += half;
    }
    if !work.iter().all(|w| w.is_finite()) {
        return Err("nonfinite gravitational work".into());
    }
    Ok(work)
}

struct Work {
    opening: Vec<f64>,
    closing: Vec<f64>,
    face: Vec<f64>,
}

impl Work {
    fn initial(n: usize) -> Self {
        Self {
            opening: vec![0.; n],
            closing: vec![0.; n],
            face: vec![0.; n],
        }
    }

    fn write(&self, out: &mut impl Write, j: usize, time: f64, field: &ShortForces) -> Result<()> {
        writeln!(
            out,
            "FRAME {j} {time:.17e} {:.17e} {} {} {}",
            field.energy, field.exact_pairs, field.covered_pairs, field.accepted_groups
        )?;
        for (i, phi) in field.potential.iter().enumerate() {
            writeln!(
                out,
                "W {i} {phi:.17e} {:.17e} {:.17e} {:.17e}",
                self.opening[i], self.closing[i], self.face[i]
            )?;
        }
        Ok(())
    }
}

struct Accepted {
    field: ShortForces,
    work: Work,
    report: StepReport3,
    ledger: HeunFaceLedger3,
    momentum: Option<HeunMomentumLedger3>,
    multiplier: Option<f64>,
}

fn advance(
    gas: &mut PeriodicMhd3,
    budget: &mut Budget,
    old: &ShortForces,
    rule: Rule,
    capture: bool,
    fraction: f64,
) -> Result<Accepted> {
    if capture && rule != Rule::Kinetic {
        return Err("torque requires kinetic kicks".into());
    }
    let mut opening = vec![0.; gas.cells().len()];
    let dt = budget.grid.dt();
    if rule == Rule::Stencil {
        let g = stencil::opening_force(gas.cells(), old, budget.grid)?;
        budget.source(gas, &g, None, Some(&mut opening))?;
    } else if matches!(rule, Rule::Live | Rule::Joint) {
        let mass = gas
            .cells()
            .iter()
            .map(|x| x.conserved[0])
            .collect::<Vec<_>>();
        let mut g = old.acceleration.clone();
        let scale = if rule == Rule::Joint { fraction } else { 0.5 };
        let err = opening::adjust(budget.grid.side, &mass, &mut g, scale);
        if !err.is_finite() || dt / 2. * err >= live::LIMIT {
            return Err("unbalanced live opening".into());
        }
        budget.source(gas, &g, None, Some(&mut opening))?;
    } else {
        budget.source(gas, &old.acceleration, None, Some(&mut opening))?;
    }
    let (report, predictor, ledger, momentum) = if capture {
        let (report, predictor, ledger, rates) = gas.step_with_momentum_ledger(dt)?;
        (report, predictor, ledger, Some(rates))
    } else {
        let (report, predictor, ledger) = gas.step_with_face_ledger_and_predictor(dt)?;
        (report, predictor, ledger, None)
    };
    budget.observe(
        &predictor.cells,
        &predictor.field,
        report.predictor.min_density,
        report.predictor.min_pressure,
    )?;
    budget.observe_endpoint(gas)?;
    let field = field(gas, false)?;
    let face = face_work(
        &old.potential,
        &field.potential,
        &report.corrector.exchanges,
    )?;
    // The opening kinetic work is already in the gas total energy.
    let supplied = (rule == Rule::Face).then(|| {
        face.iter()
            .zip(&opening)
            .map(|(w, a)| w - a)
            .collect::<Vec<_>>()
    });
    let mut closing = vec![0.; opening.len()];
    // Keep the true direct field for the next opening kick and the audit.
    let projected = if matches!(rule, Rule::Stencil | Rule::Joint) {
        let target = face.iter().sum::<f64>() - opening.iter().sum::<f64>();
        Some(stencil::closing(gas.cells(), &field, budget.grid, target)?)
    } else if rule == Rule::Live {
        let target = face.iter().sum::<f64>() - opening.iter().sum::<f64>();
        Some(live::closing(
            gas.cells(),
            &field.acceleration,
            budget.grid,
            target,
        )?)
    } else if rule == Rule::Projected {
        let target = face.iter().sum::<f64>() - opening.iter().sum::<f64>();
        Some(projected::closing(
            gas.cells(),
            &field.acceleration,
            dt / 2.,
            target,
        )?)
    } else {
        None
    };
    let acceleration = projected
        .as_ref()
        .map_or(field.acceleration.as_slice(), |(_, g)| g);
    budget.source(gas, acceleration, supplied.as_deref(), Some(&mut closing))?;
    let work = Work {
        opening,
        closing,
        face,
    };
    Ok(Accepted {
        field,
        work,
        report,
        ledger,
        momentum,
        multiplier: projected.map(|(scale, _)| scale),
    })
}

pub(super) fn run(args: &[String]) -> Result<()> {
    let opts = parse(args)?;
    evolve(opts, &args[..3].join(" "), None)
}

pub(super) fn run_projected(args: &[String]) -> Result<()> {
    let opts = projected::parse(args)?;
    torque::check_paths([opts.surface, opts.work])?;
    evolve(opts, &format!("projected {} {}", args[0], args[1]), None)
}

pub(super) fn run_torque(args: &[String]) -> Result<()> {
    let (opts, path) = torque::parse(args)?;
    torque::check_paths([opts.surface, opts.work, path])?;
    evolve(
        opts,
        &format!("kinetic {} {}", args[0], args[1]),
        Some(path),
    )
}

fn evolve(opts: Options<'_>, label: &str, momentum: Option<&str>) -> Result<()> {
    evolve_inner(opts, label, momentum, false)
}

fn evolve_inner(opts: Options<'_>, label: &str, momentum: Option<&str>, save: bool) -> Result<()> {
    let grid = opts.grid;
    println!("case isolated-{}", label.replace(' ', "-"));
    print_parameters(grid);
    let mut gas = spinning_gas(grid, opts.spin, opts.seed)?;
    let mut budget = Budget::new(&gas, opts.seed, grid);
    budget.observe_endpoint(&gas)?;
    let uniform = field(&gas, true)?
        .acceleration
        .into_iter()
        .map(norm)
        .fold(0., f64::max);
    let mut old = field(&gas, false)?;
    let (initial_mass, inward) = core_average(&gas, old.acceleration.iter().copied());
    println!("uniform_acceleration {uniform}");
    println!("initial_core_inward_acceleration {inward}");
    let mut surface = surface::Record::create(
        opts.surface,
        grid,
        true,
        Some(opts.spin),
        opts.seed,
        &gas,
        &old.acceleration,
    )?;
    let mut out = BufWriter::new(File::create_new(opts.work)?);
    let mut trace = momentum
        .map(|path| torque::create(path, label, grid))
        .transpose()?;
    let mut guard = matches!(opts.rule, Rule::Live | Rule::Stencil | Rule::Joint)
        .then(|| live::Guard::new(&gas, old.energy));
    let header = if opts.rule == Rule::Joint {
        "JOINT_SEAM_V1"
    } else if opts.rule == Rule::Stencil {
        "STENCIL_SEAM_V1"
    } else if opts.rule == Rule::Live {
        "LIVE_SEAM_V1"
    } else if opts.rule == Rule::Projected {
        "PROJECTED_V1"
    } else {
        "ISOLATED_V1"
    };
    if opts.rule == Rule::Joint {
        writeln!(
            out,
            "{header} {} {} {} {:.17e} {EPS:.17e} {:.17e}",
            label,
            grid.side,
            grid.steps,
            grid.dt(),
            opts.fraction
        )?;
    } else {
        writeln!(
            out,
            "{header} {} {} {} {:.17e} {EPS:.17e}",
            label,
            grid.side,
            grid.steps,
            grid.dt()
        )?;
    }
    Work::initial(gas.cells().len()).write(&mut out, 0, gas.time(), &old)?;
    for j in 1..=grid.steps {
        if save {
            File::create_new(format!("parent-{j}.bin"))?.write_all(&gas.checkpoint_bytes(&[])?)?;
        }
        let next = advance(
            &mut gas,
            &mut budget,
            &old,
            opts.rule,
            trace.is_some(),
            opts.fraction,
        )
        .map_err(|e| format!("isolated step {j}: {e}"))?;
        if let Some(guard) = &mut guard {
            guard
                .accept(&gas, &budget, &next)
                .map_err(|e| format!("live step {j}: {e}"))?;
        }
        surface.faces(j, &next.report, &next.ledger)?;
        if let Some(writer) = &mut trace {
            torque::faces(
                writer,
                j,
                &next.ledger,
                next.momentum.as_ref().ok_or("missing momentum ledger")?,
            )?;
        }
        surface.frame(j, &gas, &next.field.acceleration)?;
        if let Some(scale) = next.multiplier {
            writeln!(out, "SCALE {j} {scale:.17e}")?;
        }
        next.work.write(&mut out, j, gas.time(), &next.field)?;
        if guard.is_some() {
            out.flush()?;
            eprintln!("accepted {j}");
        }
        old = next.field;
    }
    surface.finish()?;
    if let Some(mut writer) = trace {
        writeln!(writer, "END {}", grid.steps)?;
        writer.flush()?;
    }
    writeln!(out, "END {}", grid.steps)?;
    out.flush()?;
    finish(&gas, &budget, initial_mass)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn isolated_options_are_closed() -> Result<()> {
        let args = |line: &str| {
            line.split_whitespace()
                .map(str::to_string)
                .collect::<Vec<_>>()
        };
        for rule in ["face", "kinetic"] {
            for seed in ["guide", "zero"] {
                for spin in ["plus", "minus"] {
                    for side in [8, 16] {
                        let input = args(&format!(
                            "{rule} {seed} {spin} {side} --surface faces --work receipt"
                        ));
                        let opts = parse(&input)?;
                        assert_eq!(opts.grid, Grid { side, steps: 32 });
                        assert_eq!(opts.grid.dt(), 1. / 256.);
                        assert_eq!(opts.rule == Rule::Face, rule == "face");
                        assert_eq!(opts.seed == Seed::Guide, seed == "guide");
                        assert_eq!(opts.spin == Spin::Plus, spin == "plus");
                    }
                }
            }
        }
        for input in [
            "face guide plus 8 --surface out",
            "face guide plus 8 --surface out --work out",
            "face guide plus 32 --surface f --work w",
            "face gas minus 8 --surface f --work w",
            "face zero rest 8 --surface f --work w",
            "other guide plus 8 --surface f --work w",
            "face guide plus 8 --surface f --work w extra",
        ] {
            assert!(parse(&args(input)).is_err(), "{input}");
        }
        Ok(())
    }

    #[test]
    fn finite_cube_has_no_periodic_images_or_self_force() -> Result<()> {
        let point = |i, x, m| {
            ComovingParticle::from_peculiar_velocity(
                ParticleId::new(EntityId::new(1, i)),
                m,
                [x, 0.5, 0.5],
                [0.; 3],
                1.,
            )
        };
        let points = [point(0, 0.125, 3.)?, point(1, 0.875, 6.)?];
        let force = pairs(&points)?;
        assert_eq!(force.exact_pairs, 1);
        assert_eq!(force.energy, -24.);
        assert_eq!(force.potential, [-8., -4.]);
        assert!((force.acceleration[0][0] - 6. / 0.75_f64.powi(2)).abs() < 1e-14);
        assert_eq!(
            force.acceleration[0],
            force.acceleration[1].map(|x| -2. * x)
        );
        Ok(())
    }

    #[test]
    fn heun_work_closes_the_pair_energy() -> Result<()> {
        // Pair kernel -2, masses (1, 2) -> (3/4, 9/4) across a gas seam.
        // U increases from -4 to -27/8. Each cell gives up 5/16.
        let key = FaceKey3::Interior {
            lo: CellId::new(EntityId::new(1, 0)),
            hi: CellId::new(EntityId::new(1, 1)),
            hi_image: Image3([-1, 0, 0]),
        };
        let mut flux = [0.; 8];
        flux[0] = 0.25;
        let before = [-4., -2.];
        let after = [-4.5, -1.5];
        let forward = face_work(&before, &after, &BTreeMap::from([(key, flux)]))?;
        assert_eq!(forward, [-0.3125; 2]);
        flux[0] = -0.25;
        let reverse = face_work(&after, &before, &BTreeMap::from([(key, flux)]))?;
        assert_eq!(reverse, [0.3125; 2]);
        assert!(face_work(&before[..1], &after, &BTreeMap::from([(key, flux)])).is_err());
        Ok(())
    }

    #[test]
    fn magnetic_step_exchanges_gas_and_potential_energy() -> Result<()> {
        let grid = Grid { side: 8, steps: 32 };
        let mut gas = spinning_gas(grid, Spin::Plus, Seed::Guide)?;
        let mut budget = Budget::new(&gas, Seed::Guide, grid);
        let before = field(&gas, false)?;
        let step = advance(&mut gas, &mut budget, &before, Rule::Face, false, 0.5)?;
        let du = step.field.energy - before.energy;
        assert!(du < 0.);
        assert_eq!(step.ledger.faces().len(), 3 * grid.side.pow(3));
        assert!((du + step.work.face.iter().sum::<f64>()).abs() < 1e-10);
        let energy = totals(gas.cells())[4];
        assert!((du + energy - budget.initial[4]).abs() < 1e-10 * budget.initial[4]);
        for i in 0..gas.cells().len() {
            assert_eq!(
                step.work.closing[i],
                step.work.face[i] - step.work.opening[i]
            );
        }
        Ok(())
    }
}
