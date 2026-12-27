//! Short transient only. Release after the controls in
//! benchmarks/discs/sheet-stress/PROTOCOL.md. For the optional duration
//! ladder see benchmarks/discs/sheet-balance/PROTOCOL.md. No saturation inference.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{
        Config, Disc, Gravity, Initial, ShearingBox, Transport,
        stress::{Sample, Window},
    },
};
use moving_mesh::parallel::with_threads;
use std::f64::consts::TAU;

const L: f64 = 8.;
const N: usize = 32;
const AREA: f64 = L * L;
const DT: f64 = 1. / 64.;
const COLUMNS: &str = "t steps density pressure q reynolds maxwell gravity viscous alpha kinetic magnetic potential cooled rho_min p_min budget net_gravity gravity_balance mean_b centred face";
const MEANS: &str = "start end pressure q reynolds maxwell gravity viscous alpha weighted prediction shear_power cooling_law cooling storage residual";

fn record(label: &str, values: &[f64]) -> Result<(), String> {
    if values.iter().any(|x| !x.is_finite()) {
        return Err(format!("nonfinite {label}"));
    }
    let parts: Vec<_> = values.iter().map(|x| format!("{x:.16e}")).collect();
    println!("{label} {}", parts.join(" "));
    Ok(())
}

fn observe(sim: &ShearingBox, steps: usize) -> Result<Sample, String> {
    observe_at(sim, steps, DT)
}

fn observe_at(sim: &ShearingBox, steps: usize, dt: f64) -> Result<Sample, String> {
    let a = Sample::measure(sim)?;
    let d = sim.diagnostics()?;
    let t = a.stress;
    let h = L / sim.snapshot().config.cells[0] as f64;
    let peak = |xs: &[f64]| xs.iter().copied().map(f64::abs).fold(0., f64::max);
    let impulse = peak(&sim.snapshot().exchange.gravity[1..4]) / AREA;
    let budget = peak(&d.budget) / AREA;
    record(
        "ROW",
        &[
            a.time,
            steps as f64,
            a.density,
            a.pressure,
            a.toomre,
            t.reynolds,
            t.maxwell,
            t.gravity,
            t.viscous,
            a.alpha(),
            a.kinetic,
            a.magnetic,
            a.potential,
            a.cooled,
            d.minimum_density,
            d.minimum_pressure,
            budget,
            impulse,
            d.gravity_balance / AREA,
            peak(&d.mean),
            h * d.centred,
            h * d.face,
        ],
    )?;
    if !(a.time == steps as f64 * dt
        && d.minimum_pressure > 0.
        && d.minimum_density > 0.
        && (a.density - 1.).abs() < 1e-10
        && budget < 1e-10
        && impulse < 1e-10
        && d.gravity_balance.abs() / AREA < 1e-5
        && a.magnetic == 0.
        && t.maxwell == 0.
        && peak(&d.mean) == 0.
        && d.centred == 0.
        && d.face == 0.)
    {
        return Err(format!("pilot state check failed at step {steps}"));
    }
    Ok(a)
}

fn report(rows: &[Sample]) -> Result<(), String> {
    let w = Window::average(rows)?;
    let t = w.stress;
    record(
        "WINDOW",
        &[
            rows[0].time,
            rows[rows.len() - 1].time,
            w.pressure,
            w.toomre,
            t.reynolds,
            t.maxwell,
            t.gravity,
            t.viscous,
            w.alpha,
            w.pressure_weighted_alpha,
            w.equilibrium_alpha,
            w.shear_power,
            w.cooling_law,
            w.cooling,
            w.storage,
            w.residual,
        ],
    )?;
    if !(w.cooling > 0.
        && (w.cooling_law / w.cooling - 1.).abs() < 0.001
        && w.residual.abs() < 0.1 * w.cooling)
    {
        return Err("failed finite-window energy account".into());
    }
    Ok(())
}

fn initialize(name: &str) -> Result<ShearingBox, String> {
    initialize_grid(name, N)
}

fn initialize_grid(name: &str, n: usize) -> Result<ShearingBox, String> {
    let gamma = match name {
        "g53" => 5. / 3.,
        "g2" => 2.,
        _ => return Err("usage: sheet-stress g53|g2".into()),
    };
    let config = Config {
        cells: [n, n, 1],
        lengths: [L, L, 1.],
        orbit: OrbitalShear3 {
            rate: 1.,
            shear: 1.5,
        },
        gamma,
        mean: [0.; 3],
        vertical_speed: 0.,
    };
    let disc = Disc {
        gravity: Gravity::Sheet(0.2),
        beta: Some(20.),
        regularize: true,
    };
    let law = Transport {
        viscosity: 0.001,
        conductivity: 0.06,
        resistivity: 0.,
    };
    ShearingBox::new_with_transport(config, disc, law, |[x, y, _]| {
        let c = (TAU * (y - 2. * x) / L).cos();
        let s = (TAU * (x + y) / L).sin();
        let density = 1. + 0.04 * c + 0.02 * s;
        Initial {
            density,
            pressure: density / gamma,
            peculiar: [0.05 * c + 0.03 * s, -0.04 * c + 0.025 * s, 0.],
            potential: [0.; 3],
            phi: 0.,
        }
    })
}

fn run(name: &str) -> Result<(), String> {
    let mut sim = initialize(name)?;
    println!("RUN {name} {N}");
    println!("COLUMNS {COLUMNS}");
    let mut rows = vec![observe(&sim, 0)?];
    for step in 1..=128 {
        sim.step(DT)?;
        if step % 4 == 0 {
            rows.push(observe(&sim, step)?);
        }
    }
    println!("MEANS {MEANS}");
    report(&rows[..=16])?;
    report(&rows[16..])?;
    report(&rows)?;
    let digest = mhd_io::digest(&[&sim.checkpoint()?]);
    let hex: String = digest.iter().map(|b| format!("{b:02x}")).collect();
    println!("COMPLETE {hex}");
    Ok(())
}

fn fingerprint(data: &[u8]) -> String {
    mhd_io::digest(&[data])
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

/// Re-evolve from the same analytic seed. Check every shorter interval
/// before starting the next one, including the original pilot windows.
fn balance(name: &str, end: &str, contact: bool) -> Result<(), String> {
    if contact && end != "5" {
        return Err("contact balance is registered through time 5 only".into());
    }
    let frequency = if contact { 128 } else { 64 };
    let dt = 1. / frequency as f64;
    let label = if contact {
        "CONTACT_BALANCE_V1"
    } else {
        "BALANCE_V1"
    };
    let duration = match end {
        "5" => 5,
        "10" => 10,
        "20" => 20,
        _ => return Err("balance endpoints are 5, 10 and 20".into()),
    };
    let mut sim = initialize(name)?;
    let path = std::env::current_exe().map_err(|e| e.to_string())?;
    let executable = std::fs::read(path).map_err(|e| e.to_string())?;
    println!("{label} {name} {N} {duration} {}", fingerprint(&executable));
    println!("COLUMNS {COLUMNS}");
    println!("MEANS {MEANS}");
    let mut rows = vec![observe_at(&sim, 0, dt)?];
    for step in 1..=frequency * duration {
        if contact {
            sim.step_contact(dt)?;
        } else {
            sim.step(dt)?;
        }
        if step % (frequency / 16) != 0 {
            continue;
        }
        let row = observe_at(&sim, step, dt)?;
        if row.cooled <= rows[rows.len() - 1].cooled {
            return Err(format!("non-increasing cooling at step {step}"));
        }
        rows.push(row);
        let last = rows.len() - 1;
        if last % 16 == 0 {
            report(&rows[last - 16..])?;
        }
        // The first half of each duration has already been checked
        // separately by the time its second half is complete.
        if last == 40 {
            report(&rows)?; // [0, 2.5]
        }
        if matches!(last, 32 | 80 | 160 | 320) {
            if last > 32 {
                report(&rows[last / 2..])?;
            }
            report(&rows)?;
            println!(
                "STATE {} {}",
                step / frequency,
                fingerprint(&sim.checkpoint()?)
            );
        }
    }
    // Preserve the actual lab-frame conserved integrals in row order.
    // The independent reader reconstructs the endpoint pressure, peculiar
    // motion, viscous gradients and Fourier gravity from these cells.
    println!("CELLS {}", N * N);
    for cell in &sim.snapshot().state {
        record("CELL", &cell.conserved)?;
    }
    println!("END {duration}");
    Ok(())
}

// Stage powers are instantaneous. Boundaries report the state plus the
// existing cumulative exchanges, all in the same per-area normalization.
fn edge(sim: &ShearingBox, step: usize, frequency: usize) -> Result<(), String> {
    let a = if step.is_multiple_of(frequency / 16) {
        observe_at(sim, step, 1. / frequency as f64)?
    } else {
        Sample::measure(sim)?
    };
    let s = sim.snapshot();
    let e = s.exchange;
    let lab = s.state.iter().map(|c| c.conserved[4]).sum::<f64>() / AREA;
    record(
        &format!("EDGE {step}"),
        &[
            a.time,
            a.energy(),
            a.cooled,
            sim.diagnostics()?.gravity_balance / AREA,
            e.shear_work / AREA,
            e.seam[4] / AREA,
            e.orbit[4] / AREA,
            e.gravity[4] / AREA,
            e.background_work / AREA,
            lab,
        ],
    )
}

enum Work {
    Stage,
    Grid(usize, usize),
    Contact(usize, usize),
}

/// Accounting up to the failed window only. Duplicate the selected trajectory
/// without instrumentation and compare the entire serialized state.
fn stage_work(name: &str, mode: Work) -> Result<(), String> {
    let (n, frequency) = match mode {
        Work::Stage => (N, 64),
        Work::Grid(n @ (32 | 64), rate @ (128 | 256)) => (n, rate),
        Work::Contact(n @ (32 | 64), 128) => (n, 128),
        Work::Grid(..) => {
            return Err("grid work requires side 32 or 64 and 128 or 256 steps per unit".into());
        }
        Work::Contact(..) => {
            return Err("contact work requires side 32 or 64 and 128 steps per unit".into());
        }
    };
    let dt = 1. / frequency as f64;
    let mut sim = initialize_grid(name, n)?;
    let mut plain = sim.clone();
    let path = std::env::current_exe().map_err(|e| e.to_string())?;
    let executable = std::fs::read(path).map_err(|e| e.to_string())?;
    let digest = fingerprint(&executable);
    match mode {
        Work::Stage => println!("STAGE_WORK_V1 {name} {N} 256 {digest}"),
        Work::Grid(..) => println!("GRID_WORK_V1 {name} {n} {frequency} {digest}"),
        Work::Contact(..) => println!("CONTACT_WORK_V1 {name} {n} {frequency} {digest}"),
    }
    println!("COLUMNS {COLUMNS}");
    println!(
        "STAGE_COLUMNS step stage time reynolds trace_adv trace_pressure riemann face face_seam viscous viscous_cell gravity seam orbit gravity_work background lab peculiar"
    );
    println!(
        "EDGE_COLUMNS step time energy cooled gravity_balance shear_work seam orbit gravity_work background lab"
    );
    edge(&sim, 0, frequency)?;
    for step in 1..=4 * frequency {
        let stages = if matches!(mode, Work::Contact(..)) {
            let stages = sim.step_contact_with_work(dt)?;
            plain.step_contact(dt)?;
            stages
        } else {
            let stages = sim.step_with_work(dt)?;
            plain.step(dt)?;
            stages
        };
        let bytes = sim.checkpoint()?;
        if bytes != plain.checkpoint()? {
            return Err(format!(
                "stage observations changed checkpoint at step {step}"
            ));
        }
        for (stage, w) in stages.iter().enumerate() {
            record(
                &format!("STAGE {step} {stage}"),
                &[
                    w.time,
                    w.reynolds,
                    w.trace_adv,
                    w.trace_pressure,
                    w.riemann,
                    w.face,
                    w.face_seam,
                    w.viscous,
                    w.viscous_cell,
                    w.gravity,
                    w.seam,
                    w.orbit,
                    w.gravity_work,
                    w.background,
                    w.lab,
                    w.peculiar,
                ],
            )?;
        }
        edge(&sim, step, frequency)?;
        if step.is_multiple_of(2 * frequency) {
            println!("STATE {} {}", step / frequency, fingerprint(&bytes));
        }
    }
    println!("END 4");
    Ok(())
}

fn main() -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let usage = "usage: sheet-stress g53|g2 or sheet-stress --balance g53|g2 5|10|20 \
                 or sheet-stress --contact-balance g53|g2 5 or sheet-stress --stage-work g53|g2 or --grid-work g53|g2 SIDE RATE \
                 or --contact-work g53|g2 32|64 128";
    with_threads(1, || match args.as_slice() {
        [name] => run(name),
        [flag, name, end] if flag == "--balance" => balance(name, end, false),
        [flag, name, end] if flag == "--contact-balance" => balance(name, end, true),
        [flag, name] if flag == "--stage-work" => stage_work(name, Work::Stage),
        [flag, name, n, rate] if flag == "--grid-work" || flag == "--contact-work" => {
            let work = if flag == "--grid-work" {
                Work::Grid
            } else {
                Work::Contact
            };
            stage_work(
                name,
                work(
                    n.parse().map_err(|_| usage)?,
                    rate.parse().map_err(|_| usage)?,
                ),
            )
        }
        _ => Err(usage.into()),
    })?
}
