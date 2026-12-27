//! Two closed-form limits of vertical support. The finite stopping-time
//! interpretation and gates are in benchmarks/discs/joint-vertical/PROTOCOL.md.
use galaxy_sim::{
    disc::{Cooling, DiscBox, Limits, Orbit, Physics},
    dust::{Dust, Stopping},
    gas::{Gas, Motion, Primitive, TRACERS},
    layer::Layer,
    vector::{Vec3, add, norm, scale},
};
use std::f64::consts::TAU;

const SIDE: usize = 16;
const HALF: f64 = 3.;
const TRACE: f64 = 1e-5;
const END: f64 = 0.125;
const ORBIT: Orbit = Orbit {
    rate: 1.,
    shear: 1.5,
};
const LIMITS: Limits = Limits {
    courant: 0.3,
    longest: 0.05,
    fall: 0.05,
};

#[derive(Clone, Copy, Debug)]
enum Column {
    Mixture,
    Trace,
}

impl Column {
    fn density(self, z: f64) -> [f64; 2] {
        let slab = z.cosh().powi(-2);
        match self {
            Self::Mixture => [0.5 * slab, 0.5 * slab],
            Self::Trace => [slab, TRACE * slab * slab],
        }
    }

    // g = -4 pi G integral_0^z (rho_g + rho_d) ds. With G = 1/(2 pi)
    // the sech^4 term contributes -2 (tanh(z) - tanh(z)^3 / 3).
    fn field(self, z: f64) -> [f64; 2] {
        let u = z.tanh();
        let log = z.cosh().ln();
        let extra = match self {
            Self::Mixture => 0.,
            Self::Trace => TRACE,
        };
        [
            -2. * (u + extra * (u - u.powi(3) / 3.)),
            2. * log + extra * (4. * log + u * u) / 3.,
        ]
    }

    fn stopping(self) -> f64 {
        match self {
            Self::Mixture => 1e-4,
            Self::Trace => 0.01,
        }
    }

    fn start(self, n: usize, gravity: bool) -> DiscBox {
        let h = 2. * HALF / n as f64;
        let width = SIDE as f64 * h;
        let domain = ORBIT.domain([width, width, 2. * HALF], true);
        let sites = (0..SIDE * SIDE * n)
            .map(|i| [i % SIDE, i / SIDE % SIDE, i / (SIDE * SIDE)].map(|j| h * (j as f64 + 0.5)))
            .collect();
        // At equal loading it is the pressureless dust and gas *together*
        // that are supported by the gas pressure, P = rho_g + rho_d.
        let speed2 = match self {
            Self::Mixture => 2.,
            Self::Trace => 1.,
        };
        let flow = |x: Vec3| [0., ORBIT.flow(&domain, x[0]), 0.];
        let gas = Gas::new(domain, 5. / 3., Motion::Flow, sites, |x| {
            let density = self.density(x[2] - HALF)[0];
            Primitive {
                density,
                velocity: flow(x),
                pressure: speed2 * density,
                tracers: [0.; TRACERS],
            }
        })
        .unwrap();
        let mut dust = Dust::new(&gas, Stopping::Constant(self.stopping()), |x| {
            let z = x[2] - HALF;
            let mut velocity = flow(x);
            velocity[2] = self.stopping() * self.field(z)[0];
            (self.density(z)[1], velocity)
        });
        if matches!(self, Self::Trace) {
            dust.diffusion = self.stopping();
        }
        let layer = Layer {
            grid: [SIDE, SIDE, n],
            softening: (4. / 15.) * h,
            split: 1.2,
            cutoff: 5.1,
        };
        let physics = Physics {
            vertical: false,
            gravity: gravity.then_some((layer, 1. / TAU)),
            cooling: Cooling::Isothermal(speed2),
        };
        DiscBox::from_fluids(ORBIT, LIMITS, physics, gas, Some(dust)).unwrap()
    }
}

fn imbalance(disc: &DiscBox) -> f64 {
    let mut total = [0.; 3];
    let mut sum = 0.;
    let grains = &disc.dust.as_ref().unwrap().cells;
    for (i, d) in grains.iter().enumerate() {
        let force = scale(d.mass + disc.gas.cells[i].mass, disc.pull[i]);
        sum += norm(force);
        total = add(total, force);
    }
    norm(total) / sum
}

fn static_ladder(case: Column) {
    let mut previous = [f64::INFINITY; 5];
    for n in [24, 48] {
        let disc = case.start(n, true);
        let grains = &disc.dust.as_ref().unwrap().cells;
        let prepared = disc.gas.prepare();
        let z = |i| disc.gas.center(i)[2] - HALF;
        // Fix the additive potential constant at the first positive plane.
        let origin = (0..grains.len())
            .find(|&i| (z(i) - HALF / n as f64).abs() < 1e-12)
            .unwrap();
        let anchor = case.density(z(origin));
        let p0 = case.field(z(origin))[1];
        let power = match case {
            Column::Mixture => [1., 1.],
            Column::Trace => [1., 2.],
        };
        let mut peak = [0.0_f64; 2];
        let mut diff = [0.0_f64; 2];
        let mut shape = [0.; 2];
        let mut mass = [0.; 2];
        let mut horizontal = 0.0_f64;
        let (mut defect, mut scale) = (0., 0.);
        for (i, d) in grains.iter().enumerate() {
            let height = z(i);
            let [g, phi] = case.field(height);
            let [gx, gy, gz] = disc.pull[i];
            let jump = disc.potential[i] - disc.potential[origin];
            assert!([gx, gy, gz, jump].into_iter().all(f64::is_finite));
            horizontal = horizontal.max(gx.hypot(gy));
            for (j, (value, exact)) in [(gz, g), (jump, phi - p0)].into_iter().enumerate() {
                peak[j] = peak[j].max(exact.abs());
                diff[j] = diff[j].max((value - exact).abs());
            }
            let volume = disc.gas.mesh.shapes[i].volume;
            let gas = disc.gas.cells[i].mass;
            for (j, m) in [gas, d.mass].into_iter().enumerate() {
                let inferred = anchor[j] * (-power[j] * jump).exp();
                shape[j] += (m - inferred * volume).abs();
                mass[j] += m;
            }
            if height.abs() <= 2.5 {
                // A pressure force on gas alone must support both masses.
                let a = prepared.pressed(i)[2] * gas / (gas + d.mass);
                defect += (gas + d.mass) * (a + gz).powi(2);
                scale += (gas + d.mass) * g * g;
            }
        }
        let errors = [
            diff[0] / peak[0],
            diff[1] / peak[1],
            shape[0] / mass[0],
            shape[1] / mass[1],
            (defect / scale).sqrt(),
        ];
        let [force, potential, gas, dust, balance] = errors;
        let net = imbalance(&disc);
        println!(
            "STATIC {case:?} {n} {force:.12e} {potential:.12e} {gas:.12e} {dust:.12e} {balance:.12e} {horizontal:.12e} {net:.12e}"
        );
        let limits = if n == 24 {
            [0.015, 0.015, 0.04, 0.04, 0.08]
        } else {
            [0.005, 0.005, 0.012, 0.012, 0.03]
        };
        assert!(horizontal < 2e-12 && net < 1e-10);
        for j in 0..5 {
            assert!(
                errors[j] < limits[j] && errors[j] < previous[j],
                "{case:?} {n} channel {j}"
            );
        }
        previous = errors;
    }
}

fn totals(disc: &DiscBox) -> ([f64; 2], [f64; 2]) {
    let mut mass = [0.; 2];
    let mut moment = [0.; 2];
    for (i, d) in disc.dust.as_ref().unwrap().cells.iter().enumerate() {
        let z = disc.gas.center(i)[2] - HALF;
        for (j, m) in [disc.gas.cells[i].mass, d.mass].into_iter().enumerate() {
            mass[j] += m;
            moment[j] += m * z * z;
        }
    }
    (mass, std::array::from_fn(|j| (moment[j] / mass[j]).sqrt()))
}

fn evolve(case: Column, n: usize, gravity: bool) -> [f64; 2] {
    let mut disc = case.start(n, gravity);
    let (initial, height) = totals(&disc);
    let mut net = 0.0_f64;
    while disc.time < END {
        let before = disc.time;
        disc.step(END).unwrap();
        assert!(disc.time > before && disc.time <= END);
        if gravity {
            let error = imbalance(&disc);
            assert!(error.is_finite());
            net = net.max(error);
        }
    }
    let (mass, final_height) = totals(&disc);
    let mut l1 = [0.; 2];
    let (mut speed, mut outward, mut drift, mut norm) = (0., 0., 0., 0.);
    for (i, d) in disc.dust.as_ref().unwrap().cells.iter().enumerate() {
        let q = disc.gas.primitive(i);
        let z = disc.gas.center(i)[2] - HALF;
        let v = disc.gas.mesh.shapes[i].volume;
        let gas = disc.gas.cells[i].mass;
        assert!(q.density > 0. && q.pressure > 0. && d.mass >= 0.);
        assert!(
            q.velocity
                .into_iter()
                .chain(d.velocity())
                .all(f64::is_finite)
        );
        for (j, m) in [gas, d.mass].into_iter().enumerate() {
            l1[j] += (m - case.density(z)[j] * v).abs();
        }
        speed += gas * q.velocity[2].powi(2);
        outward += gas * z * q.velocity[2];
        if z.abs() <= 2. {
            let terminal = case.stopping() * case.field(z)[0];
            drift += d.mass * (d.velocity()[2] - q.velocity[2] - terminal).powi(2);
            norm += d.mass * terminal * terminal;
        }
    }
    let [g, d] = std::array::from_fn(|j| l1[j] / mass[j]);
    let [hg, hd] = std::array::from_fn(|j| final_height[j] / height[j]);
    let [mg, md] = std::array::from_fn(|j| (mass[j] / initial[j] - 1.).abs());
    let rms = (speed / mass[0]).sqrt();
    let wind = (drift / norm).sqrt();
    let expansion = outward / mass[0];
    println!(
        "HOLD {case:?} {n} {gravity} {} {g:.12e} {d:.12e} {hg:.12e} {hd:.12e} {rms:.12e} {wind:.12e} {expansion:.12e} {mg:.12e} {md:.12e} {net:.12e}",
        disc.steps
    );
    assert!(mg < 1e-10 && md < 1e-10 && net < 1e-10);
    if gravity {
        let (shape, velocity, slip) = if n == 24 {
            (0.02, 0.03, 0.15)
        } else {
            (0.01, 0.015, 0.08)
        };
        assert!(g < shape && d < shape && (hg - 1.).abs() < shape && (hd - 1.).abs() < shape);
        assert!(rms < velocity && wind < slip);
    } else {
        assert!(expansion > 0. && rms > 0.05 && hg > 1.);
    }
    [g, d]
}

fn hold_ladder(case: Column) {
    let mut previous = [f64::INFINITY; 2];
    for n in [24, 48] {
        let held = evolve(case, n, true);
        evolve(case, n, false);
        assert!(held[0] < previous[0] && held[1] < previous[1]);
        previous = held;
    }
}

#[test]
fn mixture_static() {
    static_ladder(Column::Mixture);
}

#[test]
fn trace_static() {
    static_ladder(Column::Trace);
}

#[test]
#[cfg_attr(debug_assertions, ignore = "run the registered hold in release mode")]
fn mixture_hold() {
    hold_ladder(Column::Mixture);
}

#[test]
#[cfg_attr(debug_assertions, ignore = "run the registered hold in release mode")]
fn trace_hold() {
    hold_ladder(Column::Trace);
}
