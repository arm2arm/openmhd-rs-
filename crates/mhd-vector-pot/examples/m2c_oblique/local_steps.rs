use super::{ObliqueWave3, PATH_IMAGE_BUDGET, PeriodicMhd3, Result, Vec3, snapshot, words};
use mhd_vector_pot::moving3::local_steps::LocalSteps3;
use std::io::Write;

#[derive(Clone, Copy)]
pub(super) enum Comparison {
    Local(u8),
    Global,
}

impl Comparison {
    pub(super) fn parse(text: &str) -> Result<Self> {
        match text {
            "0" => Ok(Self::Local(0)),
            "1" => Ok(Self::Local(1)),
            "2" => Ok(Self::Local(2)),
            "global" => Ok(Self::Global),
            _ => Err("choose local refinement 0, 1, 2, or global".into()),
        }
    }
}

pub(super) fn run(
    out: &mut impl Write,
    mut sim: PeriodicMhd3,
    wave: ObliqueWave3,
    boost: Vec3,
    comparison: Comparison,
) -> Result<()> {
    let end = 1. / 8.;
    let cells = sim.geometry().cells();
    let gas = sim.primitives();
    let total_volume: f64 = cells.iter().map(|c| c.volume).sum();
    let mean = |value: fn(&mhd_core::Primitive) -> f64| {
        cells
            .iter()
            .zip(gas)
            .map(|(c, q)| c.volume * value(q))
            .sum::<f64>()
            / total_volume
    };
    write!(out, "LOCAL_WAVE_SCALES")?;
    words(
        out,
        [
            mean(|q| q.density),
            mean(|q| q.pressure),
            mean(|q| (5. / 3. * q.pressure / q.density).sqrt()),
            wave.model()?.field_scale,
        ],
    )?;
    let mut step = 0;
    match comparison {
        Comparison::Global => {
            let cap: f64 = 1. / 512.;
            let baseline = sim.cells().iter().fold([0.; 5], |mut sum, c| {
                for (value, x) in sum.iter_mut().zip(c.conserved) {
                    *value += x;
                }
                sum
            });
            while sim.time() < end {
                let mut dt = cap.min(sim.timestep_limit()).min(end - sim.time());
                let mut rejected = 0;
                let (report, predictor) = loop {
                    match sim.step_with_certified_predictor(dt, PATH_IMAGE_BUDGET) {
                        Err(error)
                            if rejected < 16
                                && matches!(
                                    error.to_string().as_str(),
                                    "predictor CFL exceeded" | "corrector CFL exceeded"
                                ) =>
                        {
                            dt *= 0.5;
                            rejected += 1;
                        }
                        result => break result?,
                    }
                };
                step += 1;
                for (stage, state) in [
                    (&report.predictor, predictor.cells.as_slice()),
                    (&report.corrector, sim.cells()),
                ] {
                    let budgets: [f64; 5] = std::array::from_fn(|k| {
                        (state.iter().map(|c| c.conserved[k]).sum::<f64>() - baseline[k])
                            / sim.conservation_scales()[k]
                    });
                    write!(out, "GLOBAL_WAVE_EVENT {step}")?;
                    words(
                        out,
                        [
                            sim.time(),
                            stage.min_density,
                            stage.min_pressure,
                            stage.solve.true_residual,
                        ]
                        .into_iter()
                        .chain(budgets),
                    )?;
                }
            }
        }
        Comparison::Local(level) => {
            let coarse = 1. / f64::from(64u32 << level);
            let caps = cells
                .iter()
                .map(|c| {
                    if c.generator.position[0] < 0.5 {
                        0.5 * coarse
                    } else {
                        coarse
                    }
                })
                .collect();
            let mut local = LocalSteps3::new(sim, end, coarse)?.with_cell_step_caps(caps)?;
            while !local.is_finished() {
                let event = local.advance(PATH_IMAGE_BUDGET)?;
                step += 1;
                write!(
                    out,
                    "LOCAL_WAVE_EVENT {step} {} {} {} {} {}",
                    event.tick,
                    event.ticks,
                    event.committed_mixed_faces,
                    event.projections,
                    event.riemann_solves
                )?;
                words(
                    out,
                    [
                        event.time,
                        event.min_density,
                        event.min_pressure,
                        event.projection_residual,
                    ]
                    .into_iter()
                    .chain(event.budget),
                )?;
            }
            return snapshot(out, local.synchronized(), wave, step, boost);
        }
    }
    snapshot(out, &sim, wave, step, boost)
}
