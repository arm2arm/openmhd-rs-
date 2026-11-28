//! S21/S22 on the accepted cells and independent RK4 integration of magnetic power.
use super::*;
#[derive(Clone, Copy, PartialEq)]
pub enum Method {
    Heun,
    Rk4,
    Rk4Gcl,
}
impl Method {
    pub fn parse(s: &str) -> Result<Self> {
        match s {
            "heun" => Ok(Self::Heun),
            "rk4" => Ok(Self::Rk4),
            "rk4-gcl" => Ok(Self::Rk4Gcl),
            _ => Err("unknown magnetic power quadrature".into()),
        }
    }
}

fn endpoints(sim: &PeriodicMhd3, bin: usize) {
    for (i, c) in sim.geometry().cells().iter().enumerate() {
        row(
            "ENERGY_STATE",
            [
                bin as f64,
                sim.time(),
                c.generator.id.entity().counter() as f64,
                c.volume,
            ]
            .into_iter()
            .chain(sim.cells()[i].conserved)
            .chain(sim.field()[i])
            .chain([sim.primitives()[i].pressure]),
        );
    }
}

fn heun_rows(
    j: usize,
    sim: &PeriodicMhd3,
    trial: &PredictorState3,
    report: &StepReport3,
    eos: IdealGas,
) -> Result<()> {
    for (stage, s) in [&report.predictor, &report.corrector]
        .into_iter()
        .enumerate()
    {
        row(
            "ENERGY_STAGE",
            [
                j as f64,
                stage as f64,
                sim.time(),
                s.solve.true_residual,
                s.max_gcl_residual,
                s.min_density,
                s.min_pressure,
            ]
            .into_iter()
            .chain(s.mean_field),
        );
        for (i, c) in sim.geometry().cells().iter().enumerate() {
            let (q, b, p) = if stage == 0 {
                let q = trial.cells[i].conserved;
                let b = trial.field[i];
                let p = eos.recover(q.map(|v| v / c.volume), b)?.pressure;
                (q, b, p)
            } else {
                (
                    sim.cells()[i].conserved,
                    sim.field()[i],
                    sim.primitives()[i].pressure,
                )
            };
            row(
                "ENERGY_CELL",
                [
                    j as f64,
                    stage as f64,
                    c.generator.id.entity().counter() as f64,
                    c.volume,
                ]
                .into_iter()
                .chain(q)
                .chain(b)
                .chain([p])
                .chain(s.magnetic_transfers[i]),
            );
        }
    }
    Ok(())
}

pub fn run(case: Case, steps: usize, method: Method) -> Result<()> {
    let allowed = match method {
        Method::Heun => [8, 16, 32, 64, 128].contains(&steps),
        Method::Rk4 | Method::Rk4Gcl => [128, 256, 512].contains(&steps),
    };
    if case.n != 4
        || case.boost != [0.; 3]
        || !matches!(case.field, Field::ForceFree | Field::LowBeta)
        || !allowed
    {
        return Err("unknown energy-partition case".into());
    }
    let eos = IdealGas::new(5. / 3.)?;
    let mut sim = initialize(case)?;
    let dt = END / steps as f64;
    let n = sim.cells().len();
    let mut sums = vec![([0.; 3], [0.; 3]); n];
    endpoints(&sim, 0);
    for j in 1..=steps {
        if method == Method::Heun {
            let (report, pred) = sim.step_with_predictor(dt)?;
            heun_rows(j, &sim, &pred, &report, eos)?;
        } else {
            let q = if method == Method::Rk4Gcl {
                sim.step_rk4_gcl_partition_reference(dt)?
            } else {
                sim.step_rk4_partition_reference(dt)?
            };
            row(
                "ENERGY_RK4_STAGE",
                [j as f64, sim.time()].into_iter().chain(q.residuals),
            );
            for ((sum, err), v) in sums.iter_mut().zip(q.transfers) {
                for k in 0..3 {
                    let y = v[k] - err[k];
                    let next = sum[k] + y;
                    err[k] = (next - sum[k]) - y;
                    sum[k] = next;
                }
            }
        }
        if j % (steps / 4) == 0 {
            let bin = j / (steps / 4);
            if matches!(method, Method::Rk4 | Method::Rk4Gcl) {
                for (c, (sum, _)) in sim.geometry().cells().iter().zip(&sums) {
                    row(
                        "ENERGY_BIN",
                        [bin as f64, c.generator.id.entity().counter() as f64]
                            .into_iter()
                            .chain(*sum),
                    );
                }
                sums.fill(([0.; 3], [0.; 3]));
            }
            endpoints(&sim, bin);
        }
    }
    Ok(())
}
