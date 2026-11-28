//! Per-cell time histories for comparison at matching moving-cell endpoints.
use super::*;

#[derive(Clone, Copy, PartialEq)]
pub enum Method {
    Heun,
    Rk4,
    FiniteEndpoint,
}
impl Method {
    pub fn parse(s: &str) -> Result<Self> {
        match s {
            "heun" => Ok(Self::Heun),
            "rk4" => Ok(Self::Rk4),
            "endpoint-v1" => Ok(Self::FiniteEndpoint),
            _ => Err("unknown temporal method".into()),
        }
    }
}

fn write_state(
    label: &str,
    sim: &PeriodicMhd3,
    cells: &[CellState3],
    field: &[Vec3],
    origin: AuxiliaryOrigin3,
    gauge: Vec3,
) {
    row(
        &format!("{label}_GAUGE"),
        [sim.time()]
            .into_iter()
            .chain(gauge)
            .chain(origin.position)
            .chain(origin.winding.0.map(|k| k as f64)),
    );
    for ((c, s), &b) in sim.geometry().cells().iter().zip(cells).zip(field) {
        let center: Vec3 = std::array::from_fn(|k| {
            c.generator.position[k] + c.centroid_offset[k] + c.generator.winding.0[k] as f64
        });
        row(
            label,
            [
                sim.time(),
                c.generator.id.entity().counter() as f64,
                c.volume,
            ]
            .into_iter()
            .chain(center)
            .chain(s.conserved)
            .chain(s.potential)
            .chain([s.phi])
            .chain(b),
        );
    }
}
fn accepted(label: &str, sim: &PeriodicMhd3) {
    write_state(
        label,
        sim,
        sim.cells(),
        sim.field(),
        sim.origin(),
        sim.gauge_offset(),
    );
}

pub fn run(case: Case, steps: usize, method: Method) -> Result<()> {
    let first = if case.n == 4 { 8 } else { 16 };
    let heun = [first, 2 * first, 4 * first, 8 * first, 16 * first];
    let valid = match method {
        Method::Heun | Method::FiniteEndpoint => heun.contains(&steps),
        Method::Rk4 => [512, 1024, 2048].contains(&steps),
    };
    if !valid || !matches!(case.n, 4 | 6) {
        return Err("unregistered temporal step count or spatial mesh".into());
    }
    let dt = END / steps as f64;
    let mut sim = initialize(case)?;
    accepted("INITIAL", &sim);
    for j in 1..=steps {
        let limit = sim.timestep_limit();
        match method {
            Method::Heun | Method::FiniteEndpoint => {
                let legacy = method == Method::FiniteEndpoint;
                let report = if j == 1 || legacy {
                    let (report, p) = if legacy {
                        sim.step_finite_endpoint_control(dt)?
                    } else {
                        sim.step_with_predictor(dt)?
                    };
                    if j == 1 {
                        write_state(
                            "PREDICTOR",
                            &sim,
                            &p.cells,
                            &p.field,
                            p.origin,
                            p.gauge_offset,
                        );
                    }
                    report
                } else {
                    sim.step(dt)?
                };
                for (k, s) in [report.predictor, report.corrector].into_iter().enumerate() {
                    row(
                        if legacy {
                            "ENDPOINT_STAGE"
                        } else {
                            "HEUN_STAGE"
                        },
                        [
                            j as f64,
                            k as f64,
                            sim.time(),
                            limit,
                            s.solve.true_residual,
                            s.auxiliary_intervals as f64,
                            s.max_gcl_residual,
                            s.min_density,
                            s.min_pressure,
                        ],
                    );
                }
            }
            Method::Rk4 => {
                let residuals = sim.step_rk4_reference(dt)?;
                row(
                    "RK4_STAGE",
                    [j as f64, sim.time(), limit].into_iter().chain(residuals),
                );
                if heun.iter().any(|&n| j == steps / n) {
                    accepted("REFERENCE", &sim);
                }
            }
        }
    }
    accepted("FINAL", &sim);
    Ok(())
}
