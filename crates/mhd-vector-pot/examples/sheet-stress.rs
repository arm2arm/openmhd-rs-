//! Short transient only. Release after the controls in
//! benchmarks/discs/sheet-stress/PROTOCOL.md. No saturation inference.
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
    let a = Sample::measure(sim)?;
    let d = sim.diagnostics()?;
    let t = a.stress;
    let h = L / N as f64;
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
    if !(a.time == steps as f64 * DT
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

fn run(name: &str) -> Result<(), String> {
    let gamma = match name {
        "g53" => 5. / 3.,
        "g2" => 2.,
        _ => return Err("usage: sheet-stress g53|g2".into()),
    };
    let config = Config {
        cells: [N, N, 1],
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
    let mut sim = ShearingBox::new_with_transport(config, disc, law, |[x, y, _]| {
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
    })?;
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

fn main() -> Result<(), String> {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [name] = args.as_slice() else {
        return Err("usage: sheet-stress g53|g2".into());
    };
    with_threads(1, || run(name))?
}
