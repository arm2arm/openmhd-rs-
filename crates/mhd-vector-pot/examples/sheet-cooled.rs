//! Axisymmetric perturbation and two laminar controls on the contact sheet.
//! See benchmarks/discs/sheet-cooled/PROTOCOL.md for the registered matrix.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox, Transport, stress::Sample},
};
use moving_mesh::parallel::with_threads;
use std::f64::consts::PI;

const L: f64 = 8.;
const S: f64 = 1.5;
const G: f64 = 0.2;
const BETA: f64 = 20.;
const NU: f64 = 0.001;
const K: f64 = 4. * PI / L;
const Q0: f64 = 1.05;
const COLUMNS: &str = "t steps dc ds uc us vc vs pc ps outside density pressure q reynolds maxwell gravity viscous alpha kinetic magnetic potential cooled viscous_heat rho_min rho_max p_min p_max budget net_gravity gravity_balance mean_b centred face";

#[derive(Clone, Copy)]
struct Case {
    gamma: f64,
    n: usize,
    frequency: usize,
    end: usize,
    epsilon: f64,
    fixed: bool,
}

impl Case {
    fn parse(name: &str, side: &str, mode: &str) -> Result<Self, String> {
        let usage = "sheet-cooled g2|g53 {16|32|64 wave | 32 null|fixed|weak | 32|64|128 half | 64 quarter|faint}";
        let gamma = match name {
            "g2" => 2.,
            "g53" => 5. / 3.,
            _ => return Err(usage.into()),
        };
        let n = match (side, mode) {
            ("16", "wave") => 16,
            ("64", "wave" | "half" | "quarter" | "faint") => 64,
            ("128", "half") => 128,
            ("32", "wave" | "half" | "weak" | "null" | "fixed") => 32,
            _ => return Err(usage.into()),
        };
        Ok(Self {
            gamma,
            n,
            frequency: match mode {
                "half" | "faint" => 256,
                "quarter" => 512,
                _ => 128,
            },
            end: if mode == "fixed" { 1 } else { 6 },
            epsilon: match mode {
                "null" | "fixed" => 0.,
                "weak" | "faint" => 5e-6,
                _ => 1e-5,
            },
            fixed: mode == "fixed",
        })
    }

    fn dt(self) -> f64 {
        1. / self.frequency as f64
    }

    // Two exact half losses around one interval of constant shear heating.
    fn background(self, t: f64) -> f64 {
        let z = self.dt() / BETA;
        let steady = (self.gamma - 1.) * NU * S * S * BETA * z / (2. * (0.5 * z).sinh());
        if self.fixed {
            steady
        } else {
            steady + ((Q0 * PI * G).powi(2) / self.gamma - steady) * (-t / BETA).exp()
        }
    }

    fn start(self) -> Result<ShearingBox, String> {
        let c = Config {
            cells: [self.n, self.n, 1],
            lengths: [L, L, 1.],
            orbit: OrbitalShear3 { rate: 1., shear: S },
            gamma: self.gamma,
            mean: [0.; 3],
            vertical_speed: 0.,
        };
        let disc = Disc {
            gravity: Gravity::Sheet(G),
            beta: Some(BETA),
            regularize: true,
        };
        let law = Transport {
            viscosity: NU,
            conductivity: 0.06,
            resistivity: 0.,
        };
        let p = self.background(0.);
        ShearingBox::new_with_transport(c, disc, law, |[x, _, _]| {
            let (s, c) = (K * x).sin_cos();
            Initial {
                density: 1. + self.epsilon * c,
                pressure: p + self.gamma * p * self.epsilon * c,
                peculiar: [0., self.epsilon * (2. - S) * s / K, 0.],
                potential: [0.; 3],
                phi: 0.,
            }
        })
    }

    fn measure(self, sim: &ShearingBox) -> Result<Vec<f64>, String> {
        let sample = Sample::measure(sim)?;
        let d = sim.diagnostics()?;
        let gas = sim.primitives()?;
        let base = self.background(sample.time);
        // The homogeneous controls use absolute units, including for leakage.
        let scale = if self.epsilon == 0. { 1. } else { self.epsilon };
        let weight = 2. / gas.len() as f64;
        let mut mode = [0.; 8];
        let (mut rho_max, mut p_max) = (0_f64, 0_f64);
        let fields = |i: usize| {
            let p = gas[i];
            let x = sim.mesh().position(i)[0];
            let [u, v, w] = p.velocity;
            let values = [p.density - 1., u, v + S * x, p.pressure - base];
            ((K * x).sin_cos(), values.map(|v| v / scale), w / scale)
        };
        for (i, p) in gas.iter().enumerate() {
            let ((s, c), values, _) = fields(i);
            for (pair, field) in mode.as_chunks_mut::<2>().0.iter_mut().zip(values) {
                pair[0] += weight * field * c;
                pair[1] += weight * field * s;
            }
            rho_max = rho_max.max(p.density);
            p_max = p_max.max(p.pressure);
        }
        // Form the residual directly to retain small signals near the null.
        let mut outside = 0.;
        for i in 0..gas.len() {
            let ((s, c), values, vertical) = fields(i);
            outside += weight * vertical.powi(2);
            for (pair, field) in mode.as_chunks::<2>().0.iter().zip(values) {
                outside += weight * (field - pair[0] * c - pair[1] * s).powi(2);
            }
        }
        let peak = |v: &[f64]| v.iter().copied().map(f64::abs).fold(0., f64::max);
        let area = L * L;
        let h = L / self.n as f64;
        let e = sim.snapshot().exchange;
        let mut row = mode.to_vec();
        row.extend([
            outside.sqrt(),
            sample.density,
            sample.pressure,
            sample.toomre,
            sample.stress.reynolds,
            sample.stress.maxwell,
            sample.stress.gravity,
            sample.stress.viscous,
            sample.alpha(),
            sample.kinetic,
            sample.magnetic,
            sample.potential,
            sample.cooled,
            e.viscous_heat / area,
            d.minimum_density,
            rho_max,
            d.minimum_pressure,
            p_max,
            peak(&d.budget) / area,
            peak(&e.gravity[1..4]) / area,
            d.gravity_balance / area,
            peak(&d.mean),
            h * d.centred,
            h * d.face,
        ]);
        if row.iter().any(|x| !x.is_finite()) {
            return Err("nonfinite sheet measurement".into());
        }
        Ok(row)
    }
}

fn digest(data: &[u8]) -> String {
    mhd_io::digest(&[data])
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

fn numbers(values: &[f64]) -> String {
    values
        .iter()
        .map(|v| format!("{v:.16e}"))
        .collect::<Vec<_>>()
        .join(" ")
}

fn run(args: &[String]) -> Result<(), String> {
    let [name, side, mode] = args else {
        return Err("sheet-cooled NAME N MODE".into());
    };
    let case = Case::parse(name, side, mode)?;
    let executable = std::env::current_exe()
        .and_then(std::fs::read)
        .map_err(|e| e.to_string())?;
    let mut sim = case.start()?;
    println!(
        "SHEET_COOLED_V1 {name} {side} {mode} {}",
        digest(&executable)
    );
    println!("COLUMNS {COLUMNS}");
    for step in 0..=case.end * case.frequency {
        if step > 0 {
            sim.step_contact(case.dt())
                .map_err(|e| format!("step {step}: {e}"))?;
        }
        if step % (case.frequency / 16) == 0 {
            let row = case.measure(&sim)?;
            println!("ROW {:.16e} {step} {}", sim.snapshot().time, numbers(&row));
        }
    }
    // Keep an independent check of the signed modes from the lab-frame integrals.
    println!("CELLS {}", sim.snapshot().state.len());
    for cell in &sim.snapshot().state {
        println!("CELL {}", numbers(&cell.conserved));
    }
    println!("COMPLETE {}", digest(&sim.checkpoint()?));
    Ok(())
}

fn main() -> Result<(), String> {
    with_threads(1, || run(&std::env::args().skip(1).collect::<Vec<_>>()))?
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn registered_cases_and_invalid_arguments() {
        for name in ["g2", "g53"] {
            for n in ["16", "32", "64"] {
                assert_eq!(Case::parse(name, n, "wave").unwrap().dt(), 1. / 128.);
            }
            assert_eq!(Case::parse(name, "32", "half").unwrap().dt(), 1. / 256.);
            assert_eq!(Case::parse(name, "32", "weak").unwrap().epsilon, 5e-6);
            assert_eq!(Case::parse(name, "32", "null").unwrap().epsilon, 0.);
            assert!(Case::parse(name, "32", "fixed").unwrap().fixed);
        }
        for (name, n, mode) in [
            ("g2", "8", "wave"),
            ("g2", "128", "wave"),
            ("g2", "16", "fixed"),
            ("g1", "32", "wave"),
            ("g53", "32", "legacy"),
        ] {
            assert!(Case::parse(name, n, mode).is_err());
        }
    }

    #[test]
    fn refined_modes_keep_the_physics_and_change_one_control() -> Result<(), String> {
        for name in ["g2", "g53"] {
            let wave = Case::parse(name, "64", "wave")?;
            for n in ["32", "64", "128"] {
                let half = Case::parse(name, n, "half")?;
                assert_eq!(half.n.to_string(), n);
                assert_eq!(half.dt(), wave.dt() / 2.);
                assert_eq!(half.epsilon, wave.epsilon);
                assert_eq!(half.gamma, wave.gamma);
                assert_eq!(half.end, 6);
                assert!(!half.fixed);
            }
            let faint = Case::parse(name, "64", "faint")?;
            let quarter = Case::parse(name, "64", "quarter")?;
            assert_eq!(faint.epsilon, wave.epsilon / 2.);
            assert_eq!(faint.dt(), wave.dt() / 2.);
            assert_eq!(quarter.epsilon, wave.epsilon);
            assert_eq!(quarter.dt(), wave.dt() / 4.);
            for mode in ["quarter", "faint"] {
                for n in ["16", "32", "128"] {
                    assert!(Case::parse(name, n, mode).is_err());
                }
            }
        }
        Ok(())
    }

    #[test]
    fn axisymmetric_projection_keeps_the_signed_seed() -> Result<(), String> {
        let case = Case::parse("g53", "16", "wave")?;
        let sim = case.start()?;
        let row = case.measure(&sim)?;
        assert_eq!(row.len() + 2, COLUMNS.split_whitespace().count());
        let expected = [1., 0., 0., 0., 0., 1. / PI, (Q0 * PI * G).powi(2), 0., 0.];
        for (x, y) in row.iter().zip(expected) {
            assert!((x - y).abs() < 1e-8);
        }
        Ok(())
    }

    #[test]
    fn fixed_laminar_step_balances_cooling() -> Result<(), String> {
        for name in ["g2", "g53"] {
            let case = Case::parse(name, "32", "fixed")?;
            let mut sim = case.start()?;
            sim.step_contact(case.dt())?;
            let a = Sample::measure(&sim)?;
            let heat = NU * S * S * case.dt();
            assert!((a.pressure - case.background(0.)).abs() < 1e-11);
            assert!((a.cooled - heat).abs() < 1e-11);
            assert!((sim.snapshot().exchange.viscous_heat / (L * L) - heat).abs() < 1e-11);
            assert!(a.stress.reynolds.abs() + a.stress.gravity.abs() < 1e-11);
            assert!((a.stress.viscous - NU * S).abs() < 1e-11);
        }
        Ok(())
    }
}
