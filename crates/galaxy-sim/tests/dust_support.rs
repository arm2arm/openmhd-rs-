//! Terminal drift and prescribed support in the production two-fluid box.
//! Registration and units in benchmarks/discs/dust-support/PROTOCOL.md.
use galaxy_sim::{
    disc::{Cooling, DiscBox, Limits, Orbit, Physics},
    dust::{Dust, Stopping},
    gas::{Gas, Motion, Primitive, TRACERS},
    vector::Vec3,
};

const GAMMA: f64 = 5. / 3.;
const EPSILON: f64 = 1e-5;
const HALF: f64 = 2.;
const LIMITS: Limits = Limits {
    courant: 0.3,
    longest: 0.05,
    fall: 0.05,
};
const ORBIT: Orbit = Orbit {
    rate: 1.,
    shear: 1.5,
};
const ALPHA: f64 = 0.02;
const ST: f64 = 0.02;

fn sites(n: usize) -> Vec<Vec3> {
    let dz = 2. * HALF / n as f64;
    (0..16 * n)
        .map(|i| [i % 4, i / 4 % 4, i / 16].map(|j| (j as f64 + 0.5) * dz))
        .collect()
}

fn masses(disc: &DiscBox) -> [f64; 2] {
    [
        disc.gas.total().mass,
        disc.dust.as_ref().unwrap().total().mass,
    ]
}

fn advance(disc: &mut DiscBox, end: f64) -> f64 {
    let initial = masses(disc);
    let mut largest = 0.0_f64;
    while disc.time < end {
        let start = disc.time;
        disc.step(end).unwrap();
        assert!(disc.time > start && disc.time <= end);
        largest = largest.max(disc.time - start);
    }
    let [gas, dust] = masses(disc);
    let dg = (gas / initial[0] - 1.).abs();
    let dd = (dust / initial[1] - 1.).abs();
    println!("ADVANCE {} {largest:.12e} {dg:.12e} {dd:.12e}", disc.steps);
    assert!(dg < 1e-10 && dd < 1e-10);
    for (i, d) in disc.dust.as_ref().unwrap().cells.iter().enumerate() {
        let gas = disc.gas.primitive(i);
        assert!(gas.density > 0. && gas.pressure > 0. && d.mass >= 0.);
        assert!(
            gas.velocity
                .into_iter()
                .chain(d.velocity())
                .all(f64::is_finite)
        );
    }
    largest
}

#[derive(Clone, Copy, Debug)]
enum Column {
    Settling,
    Constant,
    Epstein,
}

impl Column {
    fn effective_square(self) -> f64 {
        match self {
            Self::Settling => 1.,
            _ => 1. + ALPHA,
        }
    }

    // Integrate d ln(rho_d/rho_g)/dz = -z tau(z) / D with epsilon(0)
    // fixed before sampling. The settling control instead starts from rest.
    fn profile(self, z: f64) -> [f64; 2] {
        let exponent = 0.5 * z * z / self.effective_square();
        let gas = (-exponent).exp();
        let dust = match self {
            Self::Settling => (-0.5 * (z / 0.65).powi(2)).exp(),
            Self::Constant => gas * (-0.5 * ST / ALPHA * z * z).exp(),
            Self::Epstein => {
                gas * (-ST / ALPHA * self.effective_square() * exponent.exp_m1()).exp()
            }
        };
        [gas, EPSILON * dust]
    }

    fn start(self, n: usize, diffusion: f64) -> DiscBox {
        let width = 8. * HALF / n as f64;
        let domain = ORBIT.domain([width, width, 2. * HALF], true);
        let speed2 = self.effective_square();
        let flow = |x: Vec3| [0., ORBIT.flow(&domain, x[0]), 0.];
        let gas = Gas::new(domain, GAMMA, Motion::Flow, sites(n), |x| {
            let [density, _] = self.profile(x[2] - HALF);
            Primitive {
                density,
                pressure: speed2 * density,
                velocity: flow(x),
                tracers: [0.; TRACERS],
            }
        })
        .unwrap();
        // Epstein uses amount / (density * isothermal speed). Account for
        // the prescribed gas support so that tau(0) = ST for both laws.
        let stopping = match self {
            Self::Settling => Stopping::Constant(0.01),
            Self::Constant => Stopping::Constant(ST),
            Self::Epstein => Stopping::Epstein(ST * speed2.sqrt()),
        };
        let mut dust = Dust::new(&gas, stopping, |x| {
            let z = x[2] - HALF;
            let [rho, density] = self.profile(z);
            let mut v = flow(x);
            v[2] = match self {
                Self::Settling => 0.,
                Self::Constant => -ST * z,
                Self::Epstein => -ST * z / rho,
            };
            (density, v)
        });
        dust.diffusion = diffusion;
        let physics = Physics {
            vertical: true,
            gravity: None,
            cooling: Cooling::Isothermal(speed2),
        };
        DiscBox::from_fluids(ORBIT, LIMITS, physics, gas, Some(dust)).unwrap()
    }
}

fn height(disc: &DiscBox) -> f64 {
    let dust = disc.dust.as_ref().unwrap();
    let square: f64 = dust
        .cells
        .iter()
        .enumerate()
        .map(|(i, d)| d.mass * (disc.gas.center(i)[2] - HALF).powi(2))
        .sum();
    (square / dust.total().mass).sqrt()
}

#[test]
fn terminal_drift() {
    // At 25 stopping times, compare with the small-grain terminal limit,
    // not the finite-inertia damped oscillator used in tests/dust.rs.
    for (n, limit, shrink_limit) in [(24, 0.12, 0.002), (48, 0.06, 0.001)] {
        let mut disc = Column::Settling.start(n, 0.);
        let first = height(&disc);
        let largest = advance(&mut disc, 0.25);
        let (mut error, mut norm, mut moment) = (0., 0., 0.);
        for (i, d) in disc.dust.as_ref().unwrap().cells.iter().enumerate() {
            let z = disc.gas.center(i)[2] - HALF;
            if z.abs() <= 1.5 {
                let drift = d.velocity()[2] - disc.gas.cells[i].velocity()[2];
                let terminal = -0.01 * z;
                error += d.mass * (drift - terminal).powi(2);
                norm += d.mass * terminal * terminal;
                moment += d.mass * drift * terminal;
            }
        }
        let rms = (error / norm).sqrt();
        let ratio = height(&disc) / first;
        let target = (-0.01 * disc.time).exp();
        println!("TERMINAL {n} {rms:.12e} {ratio:.12e} {target:.12e} {largest:.12e}");
        assert!(moment > 0. && rms < limit, "{n} rms {rms}");
        assert!(
            ratio < 1. && (ratio - target).abs() < shrink_limit,
            "{n} height {ratio}"
        );
    }
}

fn support(case: Column) {
    // Both runs start from exactly the same gas, dust and terminal velocity.
    // Switching off diffusion must make the reference column contract.
    for (n, limit) in [(24, 0.025), (48, 0.0125)] {
        let mut held = case.start(n, ALPHA);
        let mut free = case.start(n, 0.);
        let initial = height(&held);
        advance(&mut held, 0.5);
        advance(&mut free, 0.5);
        let mut differences = [0.; 2];
        for (i, d) in held.dust.as_ref().unwrap().cells.iter().enumerate() {
            let reference = case.profile(held.gas.center(i)[2] - HALF);
            let volume = held.gas.mesh.shapes[i].volume;
            for (j, mass) in [held.gas.cells[i].mass, d.mass].into_iter().enumerate() {
                differences[j] += (mass - reference[j] * volume).abs();
            }
        }
        let [gas, dust] = masses(&held);
        let gas_error = differences[0] / gas;
        let dust_error = differences[1] / dust;
        let supported = height(&held) / initial;
        let unsupported = height(&free) / initial;
        println!(
            "SUPPORT {case:?} {n} {gas_error:.12e} {dust_error:.12e} {supported:.12e} {unsupported:.12e}"
        );
        assert!(gas_error < limit && dust_error < limit, "{case:?} n={n}");
        assert!((supported - 1.).abs() < limit);
        assert!(unsupported < 1. && supported - unsupported > 0.003);
    }
}

#[test]
fn constant_support() {
    support(Column::Constant);
}

#[test]
fn epstein_support() {
    support(Column::Epstein);
}

#[test]
fn ratio_diffusion() {
    // A pressure-balanced, motionless column with nonuniform gas density.
    // Constant concentration must give zero flux. A tilted concentration
    // tests both interior directions and the closed end faces.
    let orbit = Orbit { shear: 0., ..ORBIT };
    let domain = orbit.domain([1., 1., 4.], true);
    let h = 0.25;
    let dt = 0.001;
    let diffusion = 0.04;
    let rho = |z: f64| 1. + 0.2 * (z - HALF);
    for slope in [0., 0.1] {
        let ratio = |z: f64| EPSILON * (1. + slope * (z - HALF));
        let gas = Gas::new(domain, GAMMA, Motion::Fixed, sites(16), |x| Primitive {
            density: rho(x[2]),
            pressure: 1.,
            velocity: [0.; 3],
            tracers: [0.; TRACERS],
        })
        .unwrap();
        let mut dust = Dust::new(&gas, Stopping::Constant(0.1), |x| {
            (rho(x[2]) * ratio(x[2]), [0.; 3])
        });
        dust.diffusion = diffusion;
        let mut disc = DiscBox::from_fluids(orbit, LIMITS, Physics::NONE, gas, Some(dust)).unwrap();
        advance(&mut disc, dt);
        assert_eq!(disc.steps, 1);
        let mut peak = 0.0_f64;
        for (i, d) in disc.dust.as_ref().unwrap().cells.iter().enumerate() {
            let z = disc.gas.center(i)[2];
            let flux = |face: f64| {
                if face < 0.5 * h || face > 2. * HALF - 0.5 * h {
                    0.
                } else {
                    -diffusion * rho(face) * EPSILON * slope
                }
            };
            let exact = rho(z) * ratio(z) + dt / h * (flux(z - 0.5 * h) - flux(z + 0.5 * h));
            let found = d.mass / disc.gas.mesh.shapes[i].volume;
            let error = (found / exact - 1.).abs();
            assert!(error.is_finite());
            peak = peak.max(error);
        }
        println!("RATIO {slope} {peak:.12e}");
        assert!(peak < 1e-11);
    }
}
