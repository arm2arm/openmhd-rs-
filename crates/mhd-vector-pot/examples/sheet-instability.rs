//! One linear, self-gravitating wave on the affine Voronoi sheet.
//! See benchmarks/discs/sheet-instability/PROTOCOL.md for the frozen cases.

use mhd_vector_pot::{
    moving3::OrbitalShear3,
    shearing::{Config, Disc, Gravity, Initial, ShearingBox},
};
use moving_mesh::parallel::with_threads;
use std::f64::consts::{PI, TAU};

const AMPLITUDE: f64 = 1e-5;
const GAMMA: f64 = 5. / 3.;
const SHEAR: f64 = 1.5;
const COLUMNS: &str = "t steps dc ds uc us vc vs pc ps bxc bxs byc bys residual rho_min p_min mass px py pz energy gravity_balance net_gravity mean_error centred face";

#[derive(Clone, Copy)]
enum Mode {
    Axis { toomre: f64 },
    Swing { magnetic: bool },
}

impl Mode {
    fn toomre(self) -> f64 {
        match self {
            Self::Axis { toomre } => toomre,
            Self::Swing { .. } => 1.1358,
        }
    }

    fn duration(self) -> usize {
        match self {
            Self::Axis { toomre } if toomre < 1. => 2,
            Self::Axis { .. } => 10,
            Self::Swing { .. } => 3,
        }
    }

    fn phase(self, t: f64, x: f64, y: f64) -> f64 {
        match self {
            Self::Axis { .. } => x,
            Self::Swing { .. } => (-2. + SHEAR * t) * x + y,
        }
    }

    fn start(self, n: usize, boost: bool) -> Result<ShearingBox, String> {
        let config = Config {
            cells: [n, n, 1],
            lengths: [TAU, TAU, 1.],
            orbit: OrbitalShear3 {
                rate: 1.,
                shear: SHEAR,
            },
            gamma: GAMMA,
            mean: if matches!(self, Self::Swing { magnetic: true }) {
                [0.15, 0.3, 0.]
            } else {
                [0.; 3]
            },
            vertical_speed: if boost { 0.25 } else { 0. },
        };
        let disc = Disc {
            gravity: Gravity::Sheet(1. / (PI * self.toomre())),
            beta: None,
            regularize: false,
        };
        ShearingBox::new_disc(config, disc, |[x, y, _]| {
            let (s, c) = self.phase(0., x, y).sin_cos();
            let [u, v] = match self {
                // Growing mode or right-going wave, with kappa = c_s = k = 1.
                Self::Axis { toomre } => {
                    let w2 = 2. - 2. / toomre;
                    let u = if w2 < 0. {
                        -(-w2).sqrt() * s
                    } else {
                        w2.sqrt() * c
                    };
                    [u, (2. - SHEAR) * s]
                }
                Self::Swing { .. } => [0.5 * s, -0.25 * s],
            };
            Initial {
                density: 1. + AMPLITUDE * c,
                pressure: 1. / GAMMA + AMPLITUDE * c,
                peculiar: [AMPLITUDE * u, AMPLITUDE * v, 0.],
                potential: [0.; 3],
                phi: 0.,
            }
        })
    }

    fn measure(self, sim: &ShearingBox, steps: usize) -> Result<(), String> {
        let d = sim.diagnostics()?;
        let snap = sim.snapshot();
        let mean = snap.config.mean_at(snap.time);
        let gas = sim.primitives()?;
        let weight = 2. / gas.len() as f64;
        let mut mode = [0.; 12];
        let mut norm = 0.;
        for (i, p) in gas.iter().enumerate() {
            let [x, y, _] = sim.mesh().position(i);
            let (s, c) = self.phase(snap.time, x, y).sin_cos();
            let [u, v, w] = p.velocity;
            let [bx, by, bz] = p.magnetic;
            let values = [
                p.density - 1.,
                u,
                v + SHEAR * x,
                p.pressure - 1. / GAMMA,
                bx - mean[0],
                by - mean[1],
            ];
            for (pair, field) in mode.as_chunks_mut::<2>().0.iter_mut().zip(values) {
                let scaled = field / AMPLITUDE;
                pair[0] += weight * c * scaled;
                pair[1] += weight * s * scaled;
                norm += weight * scaled * scaled;
            }
            norm += weight
                * (((w - snap.config.vertical_speed) / AMPLITUDE).powi(2)
                    + (bz / AMPLITUDE).powi(2));
        }
        // Orthogonal projection on the full periodic lattice. Retain the
        // energy of the discarded mean, other modes and vertical components.
        let residual2 = norm - mode.iter().map(|x| x * x).sum::<f64>();
        if residual2 < -1e-10 * norm {
            return Err("inconsistent sheet wave projection".into());
        }
        let max_abs = |v: &[f64]| v.iter().copied().map(f64::abs).fold(0., f64::max);
        let net = max_abs(&snap.exchange.gravity[1..4]);
        let mean_error = (0..3)
            .map(|k| (d.mean[k] - mean[k]).abs())
            .fold(0., f64::max);
        let h = TAU / snap.config.cells[0] as f64;
        let checks = [
            residual2.max(0.).sqrt(),
            d.minimum_density,
            d.minimum_pressure,
            d.budget[0],
            d.budget[1],
            d.budget[2],
            d.budget[3],
            d.budget[4],
            d.gravity_balance,
            net,
            mean_error,
            h * d.centred,
            h * d.face,
        ];
        if !norm.is_finite() || mode.iter().chain(&checks).any(|x| !x.is_finite()) {
            return Err("nonfinite sheet wave diagnostic".into());
        }
        let values = mode.iter().chain(&checks).map(|x| format!("{x:.16e}"));
        println!(
            "ROW {:.2} {steps} {}",
            snap.time,
            values.collect::<Vec<_>>().join(" ")
        );
        Ok(())
    }
}

fn run(args: &[String]) -> Result<(), String> {
    let usage = "sheet-instability grow625|grow800|wave1250|wave2000|swing|magnetic 16|32|64 standard|half|boost|restart";
    let [name, size, variant] = args else {
        return Err(usage.into());
    };
    let mode = match name.as_str() {
        "grow625" => Mode::Axis { toomre: 0.625 },
        "grow800" => Mode::Axis { toomre: 0.8 },
        "wave1250" => Mode::Axis { toomre: 1.25 },
        "wave2000" => Mode::Axis { toomre: 2. },
        "swing" | "magnetic" => Mode::Swing {
            magnetic: name == "magnetic",
        },
        _ => return Err(usage.into()),
    };
    let n: usize = size.parse().map_err(|_| usage)?;
    match (name.as_str(), n, variant.as_str()) {
        (_, 16 | 32 | 64, "standard")
        | ("grow800", 32, "half" | "boost")
        | ("magnetic", 32, "restart") => {}
        _ => return Err(usage.into()),
    }
    let stride = if variant == "half" { 2 * n } else { n };
    let dt = 0.25 / stride as f64;
    let mut sim = mode.start(n, variant == "boost")?;
    println!("RUN {name} {n} {variant}");
    println!("COLUMNS {COLUMNS}");
    mode.measure(&sim, 0)?;
    for tick in 1..=4 * mode.duration() {
        for _ in 0..stride {
            sim.step(dt)?;
        }
        if variant == "restart" && tick == 5 {
            let saved = sim.checkpoint()?;
            sim = ShearingBox::restart(&saved)?;
            if saved != sim.checkpoint()? {
                return Err("restart changed the sheet checkpoint".into());
            }
        }
        mode.measure(&sim, tick * stride)?;
    }
    let digest = mhd_io::digest(&[&sim.checkpoint()?]);
    let hex: String = digest.iter().map(|b| format!("{b:02x}")).collect();
    println!("COMPLETE {hex}");
    Ok(())
}

fn main() -> Result<(), String> {
    with_threads(1, || run(&std::env::args().skip(1).collect::<Vec<_>>()))?
}
