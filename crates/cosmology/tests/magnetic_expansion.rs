//! Isolated C2 controls. See benchmarks/cosmology/magnetic-expansion/PROTOCOL.md.
//! Preserve the original reconstruction split as a control for the native
//! fixed-mesh source. Both use the same clock, curl and coupled flux update.

use cosmology::{EntityId, FlatLambdaCdm};
use galaxy_types::CellId;
use mhd_core::{IdealGas, Primitive, dot};
use mhd_vector_pot::{
    moving3::{
        CellMaterial3, CoupledMethods3, FaceReconstruction3, InductionCorrection3, Model3,
        PeriodicMhd3, Result,
    },
    operators3::independent_divergences,
};
use moving_mesh::three_d::{Boundary3, Domain3, Generator3, Image3};
use std::f64::consts::{PI, TAU};

const START: f64 = 0.25;
const END: f64 = 0.3125;
const GAMMA: f64 = 5. / 3.;
const PRESSURE: f64 = 0.005;
const GUIDE: f64 = 0.25;
const EPS: f64 = 1e-5;
const SIDE: usize = 4;

struct Strip {
    n: usize,
    sites: Vec<Generator3>,
    domain: Domain3,
    screen: Option<InductionCorrection3>,
}

impl Strip {
    fn new(n: usize) -> Self {
        Self::with_side(n, SIDE)
    }

    fn with_side(n: usize, side: usize) -> Self {
        let h = 1. / n as f64;
        let width = side as f64 * h;
        Self {
            n,
            screen: None,
            sites: (0..n * side * side)
                .map(|i| Generator3 {
                    id: CellId::new(EntityId::new(1, i as u64)),
                    position: [i % n, i / n % side, i / n / side].map(|j| h * (j as f64 + 0.5)),
                    winding: Image3::ZERO,
                })
                .collect(),
            domain: Domain3 {
                anchor: [0.; 3],
                width: [1., width, width],
                boundary: Boundary3::Periodic,
            },
        }
    }

    fn sinc(&self) -> f64 {
        let angle = PI / self.n as f64;
        angle.sin() / angle
    }

    fn assemble(&self, guide: f64, material: &[CellMaterial3]) -> Result<PeriodicMhd3> {
        PeriodicMhd3::from_material_integrals_with_methods(
            self.domain,
            &self.sites,
            (self.sites.iter().map(|g| (g.id, [0.; 3])).collect(), None),
            Model3 {
                eos: IdealGas::new(GAMMA)?,
                mean_field: [guide, 0., 0.],
                reference_velocity: [0.; 3],
                field_scale: GUIDE,
            },
            CoupledMethods3 {
                face: FaceReconstruction3::CartesianDriftHlld,
                correction: self
                    .screen
                    .unwrap_or(InductionCorrection3::MeshScaledResidual),
                ..CoupledMethods3::default()
            },
            |geometry, owner| {
                let id = geometry.cell(owner)?.generator.id;
                Ok(material[id.entity().counter() as usize])
            },
        )
    }

    fn initial(&self, amplitude: f64) -> Result<PeriodicMhd3> {
        let eos = IdealGas::new(GAMMA)?;
        let volume = (self.n as f64).powi(-3);
        let mut material = Vec::new();
        for site in &self.sites {
            let q = amplitude * self.sinc() * (TAU * site.position[0]).sin();
            let gas = Primitive {
                density: 1.,
                velocity: [0., q, 0.],
                pressure: PRESSURE,
                magnetic: [0.; 3],
            };
            material.push(CellMaterial3 {
                gas_conserved: eos.conservative(gas)?.map(|v| volume * v),
                potential: [0.; 3],
                phi: 0.,
            });
        }
        self.assemble(START.sqrt() * GUIDE, &material)
    }

    fn measured_screen(&self, gas: &PeriodicMhd3, method: InductionCorrection3) -> f64 {
        assert_eq!(gas.induction_correction(), method);
        let scales = gas.induction_screen_scales().unwrap();
        assert_eq!(scales.len(), self.sites.len());
        let expected = match method {
            InductionCorrection3::MeshScaledResidual => (self.sites.len() as f64).powf(-2. / 3.),
            InductionCorrection3::LongestSideResidual => (self.n as f64).powi(-2),
            _ => unreachable!(),
        };
        assert!(scales.iter().all(|s| (s - expected).abs() <= 1e-14));
        scales[0]
    }

    // The energy closure adds the new magnetic energy from the reconstructed
    // field. Independently integrate dE*/da = |Bc|²/2 using the old field.
    fn source(
        &self,
        gas: &mut PeriodicMhd3,
        a: f64,
        b: f64,
        work: &mut f64,
        guide: f64,
    ) -> Result<()> {
        let scale = (b / a).sqrt();
        let mut material = Vec::new();
        for (i, cell) in gas.geometry().cells().iter().enumerate() {
            assert_eq!(cell.generator.id, self.sites[i].id);
            let state = gas.cells()[i];
            let field = gas.field()[i];
            let magnetic = 0.5 * cell.volume * dot(field, field);
            *work += (b - a) * magnetic / a;
            let mut gas_conserved = state.conserved;
            gas_conserved[4] -= magnetic;
            material.push(CellMaterial3 {
                gas_conserved,
                potential: state.potential.map(|x| scale * x),
                phi: state.phi * scale.powi(3),
            });
        }
        let next = self.assemble(guide, &material)?;
        for (before, after) in gas.primitives().iter().zip(next.primitives()) {
            assert!((after.pressure / before.pressure - 1.).abs() < 1e-10);
            for (x, y) in before.magnetic.into_iter().zip(after.magnetic) {
                assert!((y / b.sqrt() - x / a.sqrt()).abs() < 1e-11 * GUIDE);
            }
        }
        *gas = next;
        Ok(())
    }
}

fn totals(gas: &PeriodicMhd3) -> [f64; 5] {
    gas.cells().iter().fold([0.; 5], |sum, state| {
        std::array::from_fn(|k| sum[k] + state.conserved[k])
    })
}

// Ideal, linear transverse mode in Einstein–de Sitter. These are continuum
// amplitudes before applying the cell-average window to q and Bc.
fn analytic() -> [f64; 2] {
    let y = (END / START).ln();
    let omega = TAU * GUIDE;
    let kappa = (omega * omega - 1. / 16.).sqrt();
    let (sin, cos) = (kappa * y).sin_cos();
    [
        EPS * (y / 4.).exp() * (cos - sin / (4. * kappa)),
        EPS * (-y / 4.).exp() * omega * sin / (kappa * START.sqrt()),
    ]
}

fn wave_error(strip: &Strip, gas: &PeriodicMhd3) {
    let [q, field] = analytic();
    let mut squares = [0.; 2];
    for (i, cell) in gas.geometry().cells().iter().enumerate() {
        let x = cell.generator.position[0];
        let (sin, cos) = (TAU * x).sin_cos();
        let numerical = gas.primitives()[i].velocity[1];
        let bc = gas.field()[i][1] / END.sqrt();
        squares[0] += (numerical - q * strip.sinc() * sin).powi(2);
        squares[1] += (bc - field * strip.sinc() * cos).powi(2);
        // Keep the full transverse plane so the replay need not assume symmetry.
        println!("MODE {i} {x} {numerical:.17e} {bc:.17e}");
    }
    let limit = match strip.n {
        8 => 0.1,
        16 => 0.03,
        32 => 0.01,
        _ => unreachable!(),
    };
    for (sum, amplitude) in squares.into_iter().zip([q, field]) {
        let error = (2. * sum / strip.sites.len() as f64).sqrt() / (amplitude * strip.sinc());
        assert!(
            error < limit,
            "relative mode error {error:e} at N={}",
            strip.n
        );
    }
}

fn run(n: usize, steps: usize, amplitude: f64) -> Result<()> {
    run_strip(Strip::new(n), steps, amplitude)
}

fn run_strip(strip: Strip, steps: usize, amplitude: f64) -> Result<()> {
    compare_source(strip, steps, amplitude, Split::Reset)
}

fn native_step(
    strip: &Strip,
    gas: &mut PeriodicMhd3,
    a: f64,
    mid: f64,
    b: f64,
    dt: f64,
    work: &mut f64,
) -> Result<(f64, [f64; 2])> {
    let mut source = |gas: &mut PeriodicMhd3, from: f64, to: f64| -> Result<()> {
        let old = gas.primitives().to_vec();
        let time = gas.time();
        *work += gas.expand_fixed_mhd(from, to)?;
        assert_eq!(gas.time(), time);
        for (u, v) in old.iter().zip(gas.primitives()) {
            assert!((v.pressure / u.pressure - 1.).abs() < 1e-10);
            for (x, y) in u.magnetic.into_iter().zip(v.magnetic) {
                assert!((y / to.sqrt() - x / from.sqrt()).abs() < 1e-11 * GUIDE);
            }
        }
        Ok(())
    };
    source(gas, a, mid)?;
    let cfl = dt / gas.timestep_limit();
    assert!(cfl > 0. && cfl <= 1.);
    if let Some(method) = strip.screen {
        strip.measured_screen(gas, method);
    }
    let report = gas.step(dt)?;
    source(gas, mid, b)?;
    Ok((
        cfl,
        [
            report.predictor.solve.true_residual,
            report.corrector.solve.true_residual,
        ],
    ))
}

// Checkpoints are taken at a complete source–flux–source boundary.
// The external expansion phase and accumulated work belong to the caller.
fn image(gas: &PeriodicMhd3, a: f64, work: f64) -> Result<Vec<u8>> {
    gas.checkpoint_bytes(&[a.to_le_bytes(), work.to_le_bytes()].concat())
}

#[derive(PartialEq)]
enum Split {
    Reset,
    RatioControl,
    Native,
}

fn compare_source(strip: Strip, steps: usize, amplitude: f64, split: Split) -> Result<()> {
    let mut guide = START.sqrt() * GUIDE;
    let mut harmonic = |a: f64, b: f64| {
        if split == Split::RatioControl {
            guide *= (b / a).sqrt();
            guide
        } else {
            b.sqrt() * GUIDE
        }
    };
    let mut restarted = None;
    let n = strip.n;
    let background = FlatLambdaCdm::new(1., 1., 3. / (8. * PI))?;
    let mut gas = strip.initial(amplitude)?;
    let initial = totals(&gas);
    let volume: f64 = strip.domain.width.iter().product();
    let mut work = 0.;
    let mut tau = 0.;
    let mut a = START;
    let screened = |gas: &PeriodicMhd3, residuals: [f64; 2]| {
        strip.screen.map(|method| {
            let scale = strip.measured_screen(gas, method);
            assert!(residuals.iter().all(|x| (0.0..=1e-9).contains(x)));
            (method, scale, residuals)
        })
    };
    for j in 1..=steps {
        let b = START * (END / START).powf(j as f64 / steps as f64);
        let dt = background.step_factors(a, b)?.1;
        // The middle of the *drift time* interval, not of the scale factors.
        let mid = (2. / (a.sqrt().recip() + b.sqrt().recip())).powi(2);
        let (cfl, solve) = if split == Split::Native {
            let trial = native_step(&strip, &mut gas, a, mid, b, dt, &mut work)?;
            let solve = screened(&gas, trial.1);
            assert_eq!(gas.time(), tau + dt);
            if j == steps / 2 {
                let bytes = image(&gas, b, work)?;
                let (copy, data) = PeriodicMhd3::from_checkpoint(&bytes)?;
                assert_eq!(data.len(), 16);
                let scale = f64::from_le_bytes(data[..8].try_into()?);
                let saved = f64::from_le_bytes(data[8..].try_into()?);
                assert!(image(&copy, scale, saved)? == bytes);
                if let Some((method, expected, _)) = solve {
                    assert_eq!(strip.measured_screen(&copy, method), expected);
                }
                restarted = Some((copy, scale, saved));
            } else if let Some((copy, scale, saved)) = &mut restarted {
                assert_eq!(*scale, a);
                let other = native_step(&strip, copy, *scale, mid, b, dt, saved)?;
                *scale = b;
                assert_eq!(other, trial);
                assert_eq!(screened(copy, other.1), solve);
                assert!(image(copy, *scale, *saved)? == image(&gas, b, work)?);
                println!(
                    "CONTINUE {j} {:.17e} {b:.17e} {:.17e}",
                    copy.time(),
                    *saved / volume
                );
            }
            (trial.0, solve)
        } else {
            strip.source(&mut gas, a, mid, &mut work, harmonic(a, mid))?;
            let ratio = dt / gas.timestep_limit();
            assert!(ratio > 0. && ratio <= 1., "CFL ratio {ratio}");
            let report = gas.step(dt)?;
            let solve = screened(
                &gas,
                [
                    report.predictor.solve.true_residual,
                    report.corrector.solve.true_residual,
                ],
            );
            strip.source(&mut gas, mid, b, &mut work, harmonic(mid, b))?;
            (ratio, solve)
        };
        a = b;
        tau += dt;
        assert!((tau - 2. * (START.sqrt().recip() - a.sqrt().recip())).abs() < 1e-13);

        let [mass, px, py, pz, energy] = totals(&gas).map(|v| v / volume);
        let delta = energy - initial[4] / volume;
        let source = work / volume;
        assert!((mass - 1.).abs() < 1e-10);
        assert!([px, py, pz].iter().all(|v| v.abs() < 1e-10));
        assert!((delta - source).abs() < 1e-10 * initial[4] / volume);
        let mut mean = [0.; 3];
        let mut max_transverse = 0.0_f64;
        for q in gas.primitives() {
            assert!(q.density > 0. && q.pressure > 0.);
            for (sum, v) in mean.iter_mut().zip(q.magnetic) {
                *sum += v / a.sqrt() / strip.sites.len() as f64;
            }
            if amplitude == 0. {
                assert!((q.density - 1.).abs() < 1e-10);
                assert!((q.pressure / PRESSURE - 1.).abs() < 1e-10);
                assert!(q.velocity.iter().all(|v| v.abs() < 1e-10));
                assert!((q.magnetic[0] / (a.sqrt() * GUIDE) - 1.).abs() < 1e-10);
                let relative = q.magnetic[1].hypot(q.magnetic[2]) / (a.sqrt() * GUIDE);
                assert!(relative < 1e-10);
                max_transverse = max_transverse.max(relative);
            }
        }
        assert!((mean[0] / GUIDE - 1.).abs() < 1e-10);
        assert!(mean[1].hypot(mean[2]) < 1e-10 * GUIDE);
        if amplitude == 0. {
            assert!((source - 0.5 * (a - START) * GUIDE.powi(2)).abs() < 1e-13);
            println!("TRANSVERSE {j} {max_transverse:.17e}");
        }
        let d = &independent_divergences(gas.geometry(), &[gas.field()])?[0];
        let [ls, arithmetic, limited] = [&d.cell_ls, &d.face_mean, &d.face_limited].map(|rows| {
            assert!(rows.len() == strip.sites.len() && rows.iter().all(|x| x.is_finite()));
            rows.iter().map(|x| x.abs()).fold(0., f64::max) / (n as f64 * a.sqrt() * GUIDE)
        });
        if let Some((method, scale, [predictor, corrector])) = solve {
            assert_eq!(strip.measured_screen(&gas, method), scale);
            let mut ac = 0.0_f64;
            let mut phic = 0.0_f64;
            for cell in gas.cells() {
                for component in cell.potential {
                    assert!(component.is_finite());
                    ac = ac.max(component.abs() / a.sqrt());
                }
                assert!(cell.phi.is_finite());
                phic = phic.max(cell.phi.abs() / a.powf(1.5));
            }
            println!(
                "SOLVE {j} {scale:.17e} {predictor:.17e} {corrector:.17e} {ac:.17e} {phic:.17e}"
            );
        }
        println!(
            "EXPAND {n} {j} {a:.17e} {tau:.17e} {cfl:.17e} {mass:.17e} {px:.17e} {py:.17e} {pz:.17e} {delta:.17e} {source:.17e} {ls:.17e} {arithmetic:.17e} {limited:.17e}"
        );
        assert!(ls.max(arithmetic).max(limited) < 1e-9);
    }
    if amplitude != 0. {
        wave_error(&strip, &gas);
    }
    Ok(())
}

#[test]
fn homogeneous_expansion() -> Result<()> {
    run(8, 16, 0.)
}

#[test]
fn alfven_8() -> Result<()> {
    run(8, 16, EPS)
}

#[test]
fn alfven_16() -> Result<()> {
    run(16, 32, EPS)
}

#[test]
fn alfven_32() -> Result<()> {
    run(32, 64, EPS)
}

#[test]
fn alfven_16_half_step() -> Result<()> {
    run(16, 64, EPS)
}

// Static decomposition of the initial induction rate. No source remap,
// predictor, time step or endpoint is taken in these three controls.
fn initial_rate(n: usize, side: usize) -> Result<()> {
    let strip = Strip::with_side(n, side);
    let gas = strip.initial(EPS)?;
    let rates = gas.induction_rate_diagnostics()?;
    let amplitude = START.sqrt() * GUIDE * TAU * EPS * strip.sinc();
    let mut norm = 0.;
    let mut dot_mode = [0.; 3];
    let mut squares = [0.; 3];
    for (i, site) in strip.sites.iter().enumerate() {
        assert_eq!(site.id, gas.geometry().cells()[i].generator.id);
        assert!(rates.geometry[i].iter().all(|x| x.abs() < 1e-14));
        let exact = amplitude * (TAU * site.position[0]).cos();
        norm += exact * exact;
        let raw = rates.raw[i][1];
        let target = rates.target[i][1];
        let corrected = raw + rates.correction[i][1];
        for (k, value) in [raw, target, corrected].into_iter().enumerate() {
            assert!(value.is_finite());
            dot_mode[k] += (value - exact) * exact;
            squares[k] += (value - exact).powi(2);
        }
    }
    let [raw, target, corrected] = dot_mode.map(|v| v / norm);
    let [er, et, ec] = squares.map(|v| (v / norm).sqrt());
    let residual = rates.solve.true_residual;
    println!(
        "RATE {n} {side} {raw:.17e} {target:.17e} {corrected:.17e} {er:.17e} {et:.17e} {ec:.17e} {residual:.17e}"
    );
    assert!(residual.is_finite() && residual <= 1e-9);
    assert!([er, et, ec].iter().all(|x| x.is_finite()));
    assert!(target > -1. && corrected > -1.);
    assert_eq!(gas.time(), 0.);
    Ok(())
}

#[test]
fn alfven_initial_rate_16() -> Result<()> {
    initial_rate(16, 4)
}

#[test]
fn alfven_initial_rate_32() -> Result<()> {
    initial_rate(32, 4)
}

#[test]
fn alfven_initial_rate_32_wide() -> Result<()> {
    initial_rate(32, 8)
}

// Same axial resolution and endpoint as the original N=32 case.
// Preserve both transverse lengths of the N=16 box.
#[test]
fn alfven_32_wide() -> Result<()> {
    run_strip(Strip::with_side(32, 8), 64, EPS)
}

#[test]
fn alfven_32_wide_half_step() -> Result<()> {
    run_strip(Strip::with_side(32, 8), 128, EPS)
}

#[test]
fn native_homogeneous() -> Result<()> {
    compare_source(Strip::new(8), 16, 0., Split::Native)
}

#[test]
fn native_alfven_8() -> Result<()> {
    compare_source(Strip::new(8), 16, EPS, Split::Native)
}

#[test]
fn reset_ratio_alfven_8() -> Result<()> {
    compare_source(Strip::new(8), 16, EPS, Split::RatioControl)
}

// Compare the two screens on the reset split, then hold the longest-side
// screen fixed while switching to the native source with a midpoint restart.
macro_rules! screen_cases {
    ($volume:ident, $extent:ident, $live:ident, $n:expr, $side:expr, $steps:expr, $amplitude:expr) => {
        #[test]
        fn $volume() -> Result<()> {
            let mut strip = Strip::with_side($n, $side);
            strip.screen = Some(InductionCorrection3::MeshScaledResidual);
            run_strip(strip, $steps, $amplitude)
        }
        #[test]
        fn $extent() -> Result<()> {
            let mut strip = Strip::with_side($n, $side);
            strip.screen = Some(InductionCorrection3::LongestSideResidual);
            run_strip(strip, $steps, $amplitude)
        }
        #[test]
        fn $live() -> Result<()> {
            let mut strip = Strip::with_side($n, $side);
            strip.screen = Some(InductionCorrection3::LongestSideResidual);
            compare_source(strip, $steps, $amplitude, Split::Native)
        }
    };
}

screen_cases!(
    volume_homogeneous_expansion,
    extent_homogeneous_expansion,
    live_homogeneous_expansion,
    8,
    4,
    16,
    0.
);
screen_cases!(
    volume_alfven_8,
    extent_alfven_8,
    live_alfven_8,
    8,
    4,
    16,
    EPS
);
screen_cases!(
    volume_alfven_8_half_step,
    extent_alfven_8_half_step,
    live_alfven_8_half_step,
    8,
    4,
    32,
    EPS
);
screen_cases!(
    volume_alfven_16,
    extent_alfven_16,
    live_alfven_16,
    16,
    4,
    32,
    EPS
);
screen_cases!(
    volume_alfven_16_half_step,
    extent_alfven_16_half_step,
    live_alfven_16_half_step,
    16,
    4,
    64,
    EPS
);
screen_cases!(
    volume_alfven_32,
    extent_alfven_32,
    live_alfven_32,
    32,
    4,
    64,
    EPS
);
screen_cases!(
    volume_alfven_32_half_step,
    extent_alfven_32_half_step,
    live_alfven_32_half_step,
    32,
    4,
    128,
    EPS
);
screen_cases!(
    volume_alfven_32_wide,
    extent_alfven_32_wide,
    live_alfven_32_wide,
    32,
    8,
    64,
    EPS
);
screen_cases!(
    volume_alfven_32_wide_half_step,
    extent_alfven_32_wide_half_step,
    live_alfven_32_wide_half_step,
    32,
    8,
    128,
    EPS
);
