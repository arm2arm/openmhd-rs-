//! Finite-amplitude radial compression with or without two leading waves.
//! Every invocation replays from the analytic seed on the contact sheet.
//! The external review decides whether to release a longer interval.
use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox, StageWork, Transport, stress::Sample},
};
use moving_mesh::parallel::with_threads;
use std::f64::consts::{FRAC_PI_2, PI, TAU};

#[path = "sheet_onset/cadence.rs"]
mod cadence;
#[path = "sheet_onset/dyadic.rs"]
mod dyadic;
#[path = "sheet_onset/limits.rs"]
mod limits;
#[path = "sheet_onset/work.rs"]
mod work;

const N: usize = 128;
const RATE: usize = 256;
const DT: f64 = 1. / RATE as f64;
const L: f64 = 8.;
const S: f64 = 1.5;
const G: f64 = 0.2;
const C0: f64 = 1.05 * PI * G;
const K: f64 = 2. * TAU / L;
const EPSILON: f64 = 0.01;
const AMPLITUDE: f64 = 0.02 * C0;
const COLUMNS: &str = "t steps density pressure q reynolds maxwell gravity viscous alpha kinetic magnetic potential cooled viscous_heat rho_min rho_max p_min p_max budget net_gravity gravity_balance mean_b centred face variance variance_y blend_work blend_peak";
const USAGE: &str = "sheet-onset g2|g53 axis|lead|phase 6|12|18, limits g2|g53 lead|phase, dyadic|cadence|balanced g2|g53 axis|lead|phase 256|512 6|12|18, trace g2|g53 axis|lead|phase 256|512 6, stage-work g2|g53 axis 256|512 18, strip g2|g53 axis 256|512 18 128|192|256, or square g2|g53 axis 512|1024 6|12|18 128|192|256";

#[derive(Clone, Copy)]
struct Case {
    gamma: f64,
    phase: Option<f64>,
    end: usize,
}

impl Case {
    fn parse(name: &str, mode: &str, end: &str) -> Result<Self, String> {
        let gamma = match name {
            "g2" => 2.,
            "g53" => 5. / 3.,
            _ => return Err(USAGE.into()),
        };
        let phase = match mode {
            "axis" => None,
            "lead" => Some(0.),
            "phase" => Some(FRAC_PI_2),
            _ => return Err(USAGE.into()),
        };
        let end = match end {
            "6" => 6,
            "12" => 12,
            "18" => 18,
            _ => return Err(USAGE.into()),
        };
        Ok(Self { gamma, phase, end })
    }

    fn seed(self, x: f64, y: f64) -> Initial {
        let (s, c) = (K * x).sin_cos();
        let p = C0 * C0 / self.gamma;
        let mut peculiar = [0., EPSILON * (2. - S) * s / K, 0.];
        if let Some(phase) = self.phase {
            // Each velocity is perpendicular to its initial wavevector (-m,1).
            // k_x(t) changes sign at m/S, at times 2 and 4 respectively.
            for (m, angle) in [(3., 0.), (6., phase)] {
                let theta = (TAU / L) * (y - m * x) + angle;
                let u = AMPLITUDE * theta.cos() / (1. + m * m).sqrt();
                peculiar[0] += u;
                peculiar[1] += m * u;
            }
        }
        Initial {
            density: 1. + EPSILON * c,
            pressure: p + self.gamma * p * EPSILON * c,
            peculiar,
            potential: [0.; 3],
            phi: 0.,
        }
    }

    fn start(self, n: usize) -> Result<ShearingBox, String> {
        self.lattice(n, n, L)
    }

    fn strip(self, nx: usize) -> Result<ShearingBox, String> {
        if self.phase.is_some() || self.end != 18 || !matches!(nx, 128 | 192 | 256) {
            return Err(USAGE.into());
        }
        self.lattice(nx, nx / 32, L / 32.)
    }

    fn lattice(self, nx: usize, ny: usize, ly: f64) -> Result<ShearingBox, String> {
        let config = Config {
            cells: [nx, ny, 1],
            lengths: [L, ly, 1.],
            orbit: OrbitalShear3 { rate: 1., shear: S },
            gamma: self.gamma,
            mean: [0.; 3],
            vertical_speed: 0.,
        };
        let disc = Disc {
            gravity: Gravity::Sheet(G),
            beta: Some(20.),
            regularize: true,
        };
        let law = Transport {
            viscosity: 0.001,
            conductivity: 0.06,
            resistivity: 0.,
        };
        ShearingBox::new_with_transport(config, disc, law, |[x, y, _]| self.seed(x, y))
    }
}

#[derive(Default)]
struct Blend {
    work: f64,
    peak: f64,
}

impl Blend {
    fn observe(&mut self, stages: [StageWork; 3]) -> Result<(), String> {
        self.observe_interval(stages, DT)
    }

    fn observe_interval(&mut self, stages: [StageWork; 3], dt: f64) -> Result<(), String> {
        // Stage powers already include shear and divide by box area.
        // The three evaluations are at offsets (0, 1, 1/2) of a step.
        let b = stages.map(|stage| stage.face - stage.riemann);
        if !b.into_iter().all(f64::is_finite) || !(dt.is_finite() && dt > 0.) {
            return Err("nonfinite stage blend power".into());
        }
        self.work += dt * (b[0] + b[1] + 4. * b[2]) / 6.;
        for power in b {
            self.peak = self.peak.max(power.abs());
        }
        Ok(())
    }

    fn sample(&mut self) -> [f64; 2] {
        [self.work, std::mem::take(&mut self.peak)]
    }
}

fn variances(rho: &[f64], mean: f64, n: usize) -> [f64; 2] {
    // x is fastest. A column's shear changes its y origin but preserves
    // its sample weights. Subtract a common offset for exactly uniform y.
    let mut along_y = 0.;
    for x in 0..n {
        let column = || rho[x..].iter().step_by(n);
        let base = rho[x];
        let local = base + column().map(|r| r - base).sum::<f64>() / (rho.len() / n) as f64;
        along_y += column().map(|r| (r - local).powi(2)).sum::<f64>();
    }
    let total = rho.iter().map(|r| (r - mean).powi(2)).sum::<f64>();
    [total, along_y].map(|v| v / rho.len() as f64)
}

fn numbers(values: &[f64]) -> String {
    values
        .iter()
        .map(|v| format!("{v:.16e}"))
        .collect::<Vec<_>>()
        .join(" ")
}

fn sample(sim: &ShearingBox, blend: &mut Blend) -> Result<[f64; 27], String> {
    let s = Sample::measure(sim)?;
    let d = sim.diagnostics()?;
    let gas = sim.primitives()?;
    let rho: Vec<_> = gas.iter().map(|p| p.density).collect();
    let n = sim.snapshot().config.cells[0];
    let [variance, variance_y] = variances(&rho, s.density, n);
    let [work, peak] = blend.sample();
    let max_abs = |xs: &[f64]| xs.iter().copied().map(f64::abs).fold(0., f64::max);
    let e = sim.snapshot().exchange;
    let h = L / n as f64;
    let lengths = sim.snapshot().config.lengths;
    let area = lengths[0] * lengths[1];
    let row = [
        s.density,
        s.pressure,
        s.toomre,
        s.stress.reynolds,
        s.stress.maxwell,
        s.stress.gravity,
        s.stress.viscous,
        s.alpha(),
        s.kinetic,
        s.magnetic,
        s.potential,
        s.cooled,
        e.viscous_heat / area,
        d.minimum_density,
        rho.into_iter().fold(0., f64::max),
        d.minimum_pressure,
        gas.iter().map(|p| p.pressure).fold(0., f64::max),
        max_abs(&d.budget) / area,
        max_abs(&e.gravity[1..4]) / area,
        d.gravity_balance / area,
        max_abs(&d.mean),
        h * d.centred,
        h * d.face,
        variance,
        variance_y,
        work,
        peak,
    ];
    if !row.into_iter().all(f64::is_finite) {
        return Err("nonfinite onset sample".into());
    }
    Ok(row)
}

fn digest(data: &[u8]) -> String {
    mhd_io::digest(&[data])
        .iter()
        .map(|b| format!("{b:02x}"))
        .collect()
}

fn verified_checkpoint(sim: &ShearingBox) -> Result<String, String> {
    let saved = sim.checkpoint()?;
    if ShearingBox::restart(&saved)?.checkpoint()? != saved {
        return Err("sheet restart changed checkpoint bytes".into());
    }
    Ok(digest(&saved))
}

fn run(args: &[String]) -> Result<(), String> {
    if let [command, name, mode, cap, end, nx] = args {
        return dyadic::run(name, mode, cap, end, dyadic::Series::sized(command, nx)?);
    }
    if let [command, name, mode, cap, end] = args {
        return dyadic::run(name, mode, cap, end, dyadic::Series::parse(command, end)?);
    }
    let [name, mode, end] = args else {
        return Err(USAGE.into());
    };
    if name == "limits" {
        return limits::run(mode, end);
    }
    let case = Case::parse(name, mode, end)?;
    let executable = std::env::current_exe()
        .and_then(std::fs::read)
        .map_err(|e| e.to_string())?;
    let mut sim = case.start(N)?;
    let mut blend = Blend::default();
    println!("SHEET_ONSET_V1 {name} {mode} {end} {}", digest(&executable));
    println!("COLUMNS {COLUMNS}");
    for step in 0..=case.end * RATE {
        if step > 0 {
            let stages = sim
                .step_contact_with_work(DT)
                .map_err(|e| format!("step {step}: {e}"))?;
            blend.observe(stages)?;
        }
        if step % (RATE / 16) == 0 {
            let row = sample(&sim, &mut blend)?;
            println!("ROW {:.16e} {step} {}", sim.snapshot().time, numbers(&row));
        }
        if step > 0 && step % (6 * RATE) == 0 {
            // Check a separate reload and keep the original trajectory intact.
            let checkpoint = verified_checkpoint(&sim)?;
            println!("CELLS {}", sim.snapshot().state.len());
            for cell in &sim.snapshot().state {
                println!("CELL {}", numbers(&cell.conserved));
            }
            println!("CHECKPOINT {checkpoint}");
            if step == case.end * RATE {
                println!("COMPLETE {checkpoint}");
            }
        }
    }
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
            for mode in ["axis", "lead", "phase"] {
                let first = Case::parse(name, mode, "6").unwrap().seed(-1.25, 0.75);
                for end in ["6", "12", "18"] {
                    let case = Case::parse(name, mode, end).unwrap();
                    let seed = case.seed(-1.25, 0.75);
                    assert_eq!(case.end.to_string(), end);
                    assert_eq!(seed.density, first.density);
                    assert_eq!(seed.pressure, first.pressure);
                    assert_eq!(seed.peculiar, first.peculiar);
                }
            }
        }
        for (name, mode, end) in [
            ("g1", "axis", "6"),
            ("g2", "wave", "6"),
            ("g53", "phase", "20"),
            ("g2", "lead", "0"),
        ] {
            assert!(Case::parse(name, mode, end).is_err());
        }
    }

    #[test]
    fn leading_modes_have_the_prescribed_energy_and_stress() -> Result<(), String> {
        // The two leading labels differ by three, so the radial density
        // harmonic at two gives no cross term in either area mean.
        let a = 0.02 * (1.05 * PI * 0.2);
        let radial_speed = 0.01 / PI;
        for name in ["g2", "g53"] {
            for mode in ["axis", "lead", "phase"] {
                let case = Case::parse(name, mode, "6")?;
                let sim = case.start(32)?;
                let s = Sample::measure(&sim)?;
                let added = if mode == "axis" { 0. } else { a * a / 2. };
                assert!((s.kinetic - (radial_speed.powi(2) / 4. + added)).abs() < 1e-13);
                assert!((s.stress.reynolds - added * (3. / 10. + 6. / 37.)).abs() < 1e-13);
                assert!((s.pressure - C0 * C0 / case.gamma).abs() < 1e-13);
                let row = sample(&sim, &mut Blend::default())?;
                assert_eq!(row.len() + 2, COLUMNS.split_whitespace().count());
                assert!((row[23] - 0.5e-4).abs() < 1e-14);
                assert_eq!(&row[24..], &[0.; 3]);
            }
        }
        // At x=0, y=L/4 only the phase-shifted m=6 component survives.
        let phase = Case::parse("g2", "phase", "6")?.seed(0., L / 4.);
        assert!((phase.peculiar[0] + a / 37_f64.sqrt()).abs() < 1e-14);
        assert!((phase.peculiar[1] + 6. * a / 37_f64.sqrt()).abs() < 1e-14);
        Ok(())
    }

    #[test]
    fn variances_separate_axisymmetric_and_oblique_density() {
        assert_eq!(variances(&[2.25, 1.75, 2.25, 1.75], 2., 2), [0.0625, 0.]);
        assert_eq!(variances(&[2.25, 2.25, 1.75, 1.75], 2., 2), [0.0625; 2]);
        assert_eq!(variances(&[1.5, 2., 2., 2.5], 2., 2), [0.125, 0.0625]);
    }

    #[test]
    fn blend_quadrature_and_checkpoint_identity() -> Result<(), String> {
        let stage = |delta| StageWork {
            riemann: 2.,
            face: 2. + delta,
            ..StageWork::default()
        };
        let mut blend = Blend::default();
        blend.observe([stage(1.), stage(-4.), stage(2.)])?;
        assert_eq!(blend.sample(), [5. * DT / 6., 4.]);
        blend.observe([stage(-1.); 3])?;
        let [work, peak] = blend.sample();
        assert!((work + DT / 6.).abs() < 1e-17);
        assert_eq!(peak, 1.);
        assert_eq!(blend.sample(), [work, 0.]);
        assert!(blend.observe([stage(f64::NAN); 3]).is_err());

        let mut observed = Case::parse("g53", "phase", "6")?.start(32)?;
        let mut plain = observed.clone();
        let mut measured = Blend::default();
        measured.observe(observed.step_contact_with_work(DT)?)?;
        plain.step_contact(DT)?;
        assert_eq!(measured.sample(), [0., 0.]);
        assert_eq!(observed.checkpoint()?, plain.checkpoint()?);
        let saved = observed.checkpoint()?;
        assert_eq!(verified_checkpoint(&observed)?, digest(&saved));
        let mut resumed = ShearingBox::restart(&saved)?;
        resumed.step_contact(DT)?;
        observed.step_contact_with_work(DT)?;
        assert_eq!(observed.checkpoint()?, resumed.checkpoint()?);
        Ok(())
    }
}
