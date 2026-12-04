//! Short certified temporal and frame comparisons on the registered jitter fixture.
use super::*;
use mhd_vector_pot::moving3::CellState3;

const END: f64 = 1. / 512.;
const HEUN_STEPS: [usize; 5] = [1, 2, 4, 8, 16];
const RK4_STEPS: [usize; 2] = [32, 64];

#[derive(Clone, Copy)]
pub(super) struct AffineCase {
    steps: usize,
    reference: bool,
    boost_index: usize,
    induction: InductionTransport3,
    donor_trace: bool,
    project_initial_field: bool,
}

impl AffineCase {
    pub(super) fn parse(mode: &str, steps: &str, boost: &str) -> Result<Self> {
        let steps = steps.parse()?;
        let boost_index = boost.parse()?;
        let (reference, induction, donor_trace, project_initial_field) = match mode {
            "shared-face-cubic-affine-heun" => {
                (false, InductionTransport3::LinearUpwind, false, false)
            }
            "shared-face-cubic-affine-rk4" => {
                (true, InductionTransport3::LinearUpwind, false, false)
            }
            "shared-face-cubic-affine-donor-trace" => {
                (true, InductionTransport3::LinearUpwind, true, false)
            }
            "shared-face-cubic-directional-heun" => {
                (false, InductionTransport3::DirectionalUpwind, false, false)
            }
            "shared-face-cubic-directional-rk4" => {
                (true, InductionTransport3::DirectionalUpwind, false, false)
            }
            "shared-face-cubic-projected-heun" => {
                (false, InductionTransport3::DirectionalUpwind, false, true)
            }
            "shared-face-cubic-projected-rk4" => {
                (true, InductionTransport3::DirectionalUpwind, false, true)
            }
            _ => return Err("unknown cubic affine selection".into()),
        };
        let registered = if reference {
            boost_index == 0 && RK4_STEPS.contains(&steps) && (!donor_trace || steps == 64)
        } else {
            (boost_index == 0 && HEUN_STEPS.contains(&steps))
                || (steps == 4 && (1..=2).contains(&boost_index))
        };
        if !registered {
            return Err("unregistered cubic affine time or boost selection".into());
        }
        Ok(Self {
            steps,
            reference,
            boost_index,
            induction,
            donor_trace,
            project_initial_field,
        })
    }

    pub(super) fn boost(self) -> Vec3 {
        [[0.; 3], [2., -1., 0.5], [10., 7., -3.]][self.boost_index]
    }

    pub(super) fn induction(self) -> InductionTransport3 {
        self.induction
    }

    pub(super) fn project_initial_field(self) -> bool {
        self.project_initial_field
    }

    fn scheme(self) -> &'static str {
        if self.donor_trace {
            "m2c-oblique-shared-face-cubic-donor-trace-v1"
        } else if self.project_initial_field {
            "m2c-oblique-shared-face-cubic-projected-affine-v1"
        } else if self.induction == InductionTransport3::DirectionalUpwind {
            "m2c-oblique-shared-face-cubic-directional-affine-v1"
        } else {
            "m2c-oblique-shared-face-cubic-affine-v1"
        }
    }
}

fn donor_trace(out: &mut impl Write, sim: &PeriodicMhd3, step: usize) -> Result<()> {
    for row in sim.potential_donor_observations()? {
        let FaceKey3::Interior { lo, hi, hi_image } = row.face else {
            return Err("nonperiodic donor trace".into());
        };
        let [ix, iy, iz] = hi_image.0;
        write!(
            out,
            "AFFINE_DONOR {step} {} {} {} {ix} {iy} {iz} {}",
            row.owner.entity(),
            lo.entity(),
            hi.entity(),
            u8::from(row.forward),
        )?;
        words(
            out,
            [sim.time(), row.centroid_contraction, row.rate_weight]
                .into_iter()
                .chain(row.neighbour_minus_owner),
        )?;
    }
    Ok(())
}

fn state(
    out: &mut impl Write,
    label: &str,
    step: usize,
    sim: &PeriodicMhd3,
    cells: &[CellState3],
    field: &[Vec3],
) -> Result<()> {
    let geometry = sim.geometry();
    write!(out, "AFFINE_STATE {label} {step} {}", cells.len())?;
    words(out, [sim.time()])?;
    for ((c, q), &b) in geometry.cells().iter().zip(cells).zip(field) {
        let g = c.generator;
        let [ix, iy, iz] = g.winding.0;
        write!(out, "AFFINE_CELL {} {ix} {iy} {iz}", g.id.entity())?;
        words(
            out,
            g.position
                .into_iter()
                .chain(c.centroid_offset)
                .chain([c.volume])
                .chain(q.conserved)
                .chain(q.potential)
                .chain([q.phi])
                .chain(b),
        )?;
    }
    writeln!(out, "END_AFFINE_STATE {label} {step}")?;
    Ok(())
}

pub(super) fn run(
    out: &mut impl Write,
    mut sim: PeriodicMhd3,
    wave: ObliqueWave3,
    case: AffineCase,
) -> Result<()> {
    if sim.cells().len() != 27 {
        return Err("the cubic affine time comparison requires 27 generators".into());
    }
    let dt = END / case.steps as f64;
    let method = if case.reference { "rk4" } else { "heun" };
    write!(
        out,
        "{} {wave:?} {method} {} {} {}",
        case.scheme(),
        case.steps,
        case.boost_index,
        moving_mesh::parallel::team_size(),
    )?;
    words(out, [dt, END])?;
    snapshot(out, &sim, wave, 0, case.boost())?;
    state(out, "initial", 0, &sim, sim.cells(), sim.field())?;
    for step in 1..=case.steps {
        if case.reference {
            let solve = sim.step_rk4_certified_reference(dt, PATH_IMAGE_BUDGET)?;
            write!(out, "AFFINE_RK4 {step}")?;
            words(out, [sim.time()].into_iter().chain(solve))?;
            if case.donor_trace && step >= case.steps / 2 {
                donor_trace(out, &sim, step)?;
            }
            if HEUN_STEPS.iter().any(|&count| step == case.steps / count) {
                state(out, "reference", step, &sim, sim.cells(), sim.field())?;
            }
        } else {
            let (report, predictor) = sim.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET)?;
            if step == 1 {
                state(
                    out,
                    "predictor",
                    step,
                    &sim,
                    &predictor.cells,
                    &predictor.field,
                )?;
            }
            for (name, stage) in [
                ("predictor", report.predictor),
                ("corrector", report.corrector),
            ] {
                write!(out, "AFFINE_STAGE {step} {name} {}", stage.solve.iterations)?;
                words(
                    out,
                    [
                        sim.time(),
                        stage.solve.true_residual,
                        stage.max_gcl_residual,
                        stage.max_relative_sweep_correction,
                        stage.min_density,
                        stage.min_pressure,
                    ]
                    .into_iter()
                    .chain(stage.mean_field),
                )?;
                for (cell, energy) in sim.geometry().cells().iter().zip(&stage.magnetic_transfers) {
                    write!(
                        out,
                        "AFFINE_ENERGY {step} {name} {}",
                        cell.generator.id.entity()
                    )?;
                    words(out, *energy)?;
                }
            }
            // Keep each accepted cell so the energy ledger can be replayed per step.
            state(out, "accepted", step, &sim, sim.cells(), sim.field())?;
        }
    }
    snapshot(out, &sim, wave, case.steps, case.boost())?;
    Ok(())
}
