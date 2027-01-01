//! The carried field against exact solutions of ideal induction.
use super::*;
use crate::{
    gas::{Motion, Primitive, TRACERS},
    system::{Finest, Settings, System},
    vector::cross,
    voronoi::Domain,
};

/// A smooth flow that ends inside the box, with the way back of the gas.
#[derive(Clone, Copy, Debug)]
enum Flow {
    /// Turns about the z axis, fastest in the middle. Shears the field.
    Vortex,
    /// Shrinks towards the middle, x(t) = x₀ g(t), the same everywhere inside.
    Collapse,
}

const TURN: f64 = 1.5;
const REACH: f64 = 0.42;

fn rate(s: f64) -> f64 {
    TURN * (1.0 - s).max(0.0).powi(3)
}

impl Flow {
    /// Velocity at an offset from the middle.
    fn velocity(self, x: Vec3, time: f64) -> Vec3 {
        match self {
            Self::Vortex => scale(rate(dot(x, x) / REACH.powi(2)), [-x[1], x[0], 0.0]),
            Self::Collapse => scale(-0.5 / (1.0 - 0.5 * time), x),
        }
    }

    /// Where the gas at x was at the start.
    fn start(self, x: Vec3, time: f64) -> Vec3 {
        match self {
            Self::Vortex => {
                let (sin, cos) = (-time * rate(dot(x, x) / REACH.powi(2))).sin_cos();
                [cos * x[0] - sin * x[1], sin * x[0] + cos * x[1], x[2]]
            }
            Self::Collapse => scale(1.0 / (1.0 - 0.5 * time), x),
        }
    }

    /// Where gas that starts at x is later.
    fn end(self, x: Vec3, time: f64) -> Vec3 {
        match self {
            Self::Vortex => self.start(x, -time),
            Self::Collapse => scale(1.0 - 0.5 * time, x),
        }
    }

    /// B = det(∇X) (∇X)⁻¹ B₀(X), with differences for ∇X.
    fn field(self, x: Vec3, time: f64) -> Vec3 {
        let e = 1e-5;
        let columns: [Vec3; 3] = std::array::from_fn(|l| {
            let mut step = [0.0; 3];
            step[l] = e;
            let ahead = self.start(add(x, step), time);
            scale(0.5 / e, sub(ahead, self.start(sub(x, step), time)))
        });
        // The rows of det(M) M⁻¹ are the cross products of the columns of M.
        let [a, b, c] = columns;
        let old = seed(self.start(x, time)).1;
        [
            dot(cross(b, c), old),
            dot(cross(c, a), old),
            dot(cross(a, b), old),
        ]
    }
}

/// A field in all directions within a ball: (A, B).
fn seed(x: Vec3) -> (Vec3, Vec3) {
    const RADIUS: f64 = 0.27;
    let along = [1.0, 0.4, -0.3];
    let s = 1.0 - dot(x, x) / RADIUS.powi(2);
    if s <= 0.0 {
        return ([0.0; 3], [0.0; 3]);
    }
    let slope = scale(-8.0 * s.powi(3) / RADIUS.powi(2), x);
    (scale(s.powi(4), along), cross(slope, along))
}

const MIDDLE: Vec3 = [0.5; 3];

#[test]
fn local_curl_and_affine_mean_update() {
    use std::f64::consts::TAU;
    let gas = Gas::new(
        Domain::cube(1.0, true),
        5.0 / 3.0,
        Motion::Flow,
        lattice(14),
        |[x, y, z]| Primitive {
            density: 1.0,
            velocity: [-0.3 * x + 0.4 * z, -0.2 * y, 0.0],
            pressure: 1.0,
            tracers: [0.0; TRACERS],
        },
    )
    .unwrap();
    let wave = Carried::new(&gas, |[x, _, _]| [0.0, (TAU * x).sin() / TAU, 0.0]);
    let exact = |[x, _, _]: Vec3| [0.0, 0.0, (TAU * x).cos()];
    let wide = error(&wave, &gas, exact);
    let local = error(&wave.with_local_curl().unwrap(), &gas, exact);
    println!("periodic curl wide={wide} local={local}");
    assert!(local < wide);

    // At fixed centres the Heun departure map is M = I - dt K + dt² K²/2.
    // For upper triangular M the cofactor acting on z is (-M02 M11, 0, M00 M11).
    let dt = 0.1;
    let m00 = 1.0 + 0.3 * dt + 0.045 * dt * dt;
    let m11 = 1.0 + 0.2 * dt + 0.02 * dt * dt;
    let m02 = -0.4 * dt - 0.06 * dt * dt;
    let expected = [-m02 * m11, 0.0, m00 * m11];
    for local in [false, true] {
        let mut field = Carried::uniform(&gas, [0.0, 0.0, 1.0]).unwrap();
        if local {
            field = field.with_local_curl().unwrap();
        }
        let before = field.before(&gas).unwrap();
        field.advance(&before, &gas, dt).unwrap();
        let (values, failed) = field.field(&gas);
        assert_eq!(failed, 0);
        // Avoid the periodic jump of this non-periodic manufactured velocity.
        let mut checked = 0;
        for (i, b) in values.iter().enumerate() {
            if norm(sub(gas.center(i), MIDDLE)) < 0.1 {
                assert!(norm(sub(*b, expected)) < 1e-11, "{b:?} vs {expected:?}");
                checked += 1;
            }
        }
        assert!(checked > 0);
    }
}

/// Jittered lattice. The largest move is a fifth of a cell.
pub(super) fn lattice(n: usize) -> Vec<Vec3> {
    seeded_lattice(n, 11)
}

/// The same generator with a specified initial state for independent tile controls.
pub(super) fn seeded_lattice(n: usize, mut state: u64) -> Vec<Vec3> {
    let mut random = || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (state >> 11) as f64 / (1_u64 << 53) as f64
    };
    (0..n.pow(3))
        .map(|i| {
            [i % n, i / n % n, i / (n * n)]
                .map(|k| (k as f64 + 0.5 + 0.4 * (random() - 0.5)) / n as f64)
        })
        .collect()
}

fn gas(sites: Vec<Vec3>, flow: Flow, time: f64) -> Gas {
    let state = |x| Primitive {
        density: 1.0,
        velocity: flow.velocity(sub(x, MIDDLE), time),
        pressure: 1.0,
        tracers: [0.0; TRACERS],
    };
    Gas::new(
        Domain::cube(1.0, false),
        5.0 / 3.0,
        Motion::Flow,
        sites,
        state,
    )
    .unwrap()
}

/// Σ V |B − exact| / Σ V |exact|.
fn error(field: &Carried, gas: &Gas, exact: impl Fn(Vec3) -> Vec3) -> f64 {
    let (b, failed) = field.field(gas);
    assert_eq!(failed, 0);
    let (mut off, mut all) = (0.0, 0.0);
    for (i, b) in b.iter().enumerate() {
        let (volume, exact) = (gas.mesh.shapes[i].volume, exact(gas.center(i)));
        off += volume * norm(sub(*b, exact));
        all += volume * norm(exact);
    }
    off / all
}

/// The exact potential at a later time, in the gauge ∇X · A(X).
fn direct(flow: Flow, gas: &Gas, time: f64) -> Carried {
    Carried::new(gas, |x| {
        let (x, e) = (sub(x, MIDDLE), 1e-5);
        let a = seed(flow.start(x, time)).0;
        std::array::from_fn(|l| {
            let mut step = [0.0; 3];
            step[l] = e;
            let ahead = flow.start(add(x, step), time);
            dot(
                a,
                scale(0.5 / e, sub(ahead, flow.start(sub(x, step), time))),
            )
        })
    })
}

/// Errors of the followed field and of the exact potential on the same last mesh, for a
/// mesh whose sites follow the gas and one that stays.
fn follow(flow: Flow, n: usize, moving: bool, steps: usize) -> [f64; 2] {
    // A longer collapse draws gas from the walls of this small box into the field.
    let end = match flow {
        Flow::Vortex => 0.8,
        Flow::Collapse => 0.5,
    };
    let sites = lattice(n);
    let at = |time: f64| -> Vec<Vec3> {
        // The sites at the walls rest.
        let place = |x: &Vec3| {
            let x = sub(*x, MIDDLE);
            let part = (1.0 - (norm(x) / 0.48).powi(4)).max(0.0);
            add(MIDDLE, shift(x, part, sub(flow.end(x, time), x)))
        };
        sites
            .iter()
            .map(|x| if moving { place(x) } else { *x })
            .collect()
    };
    let mut now = gas(sites.clone(), flow, 0.0);
    let mut field = Carried::new(&now, |x| seed(sub(x, MIDDLE)).0);
    let dt = end / steps as f64;
    for step in 1..=steps {
        let time = dt * step as f64;
        let before = field.before(&now).unwrap();
        now = gas(at(time), flow, time);
        field.advance(&before, &now, dt).unwrap();
    }
    assert_eq!(field.linear, 0);
    let exact = |x: Vec3| flow.field(sub(x, MIDDLE), end);
    let direct = direct(flow, &now, end);
    [error(&field, &now, exact), error(&direct, &now, exact)]
}

#[test]
fn a_vortex_winds_the_field_as_the_exact_solution() {
    for moving in [true, false] {
        let rows = [16, 24, 36].map(|n| follow(Flow::Vortex, n, moving, n));
        let order = (rows[1][0] / rows[2][0]).ln() / 1.5_f64.ln();
        println!("moving {moving}: {rows:.4?} order {order:.2}");
        assert!(order > 1.4, "{rows:?}");
        assert!(
            rows.iter().all(|[own, best]| *own < 1.45 * best),
            "{rows:?}"
        );
    }
    // The error comes from the cells and not from the steps.
    let [few, many] = [12, 48].map(|steps| follow(Flow::Vortex, 24, true, steps)[0]);
    assert!((few / many - 1.0).abs() < 0.02, "{few} {many}");
}

#[test]
fn a_collapse_strengthens_the_field_as_the_exact_solution() {
    // On a mesh at rest the field shrinks to fewer cells, and the error grows more.
    for (moving, limit) in [(true, 1.45), (false, 1.6)] {
        let rows = [24, 36].map(|n| follow(Flow::Collapse, n, moving, n));
        println!("moving {moving}: {rows:.4?}");
        assert!(
            rows.iter().all(|[own, best]| *own < limit * best),
            "{rows:?}"
        );
        assert!(rows[1][0] < 0.65 * rows[0][0], "{rows:?}");
    }
}

/// The real gas solver, with cells that split, merge and change their order. The gas
/// does not notice the field, and a run goes on from its two files to the last bit.
#[test]
fn the_gas_solver_carries_the_field_through_splits_mergers_and_a_restart() {
    let flow = Flow::Vortex;
    let state = |x: Vec3| Primitive {
        density: 1.0,
        velocity: flow.velocity(sub(x, MIDDLE), 0.0),
        // Nearly incompressible, so that the vortex goes on turning.
        pressure: 20.0,
        tracers: [0.0; TRACERS],
    };
    let domain = Domain::cube(1.0, false);
    let gas = Gas::new(domain, 5.0 / 3.0, Motion::Flow, lattice(20), state).unwrap();
    let settings = Settings {
        gravity: 1e-9,
        softening: 0.1,
        opening: 0.5,
        lanes: 16,
        courant: 0.3,
        gas_steps: 4,
        fall: 0.025,
        longest_step: 0.01,
        cell_mass: 1.6 / 8000.0,
        largest_volume: 1.0,
    };
    let mut system = System::new(settings, None, gas, Vec::new()).unwrap();
    system.finest = Some(Finest {
        radius: 0.3,
        height: 0.3,
        volume: 0.047_f64.powi(3),
        growth: 0.3,
    });
    let start = |system: &System| Carried::new(&system.gas, |x| seed(sub(x, MIDDLE)).0);
    system.carried = Some(start(&system));
    let end = 0.4;
    let mut saved = None;
    while system.time < end {
        if saved.is_none() && system.time > 0.5 * end {
            let state = system.to_bytes();
            let field = system.carried.as_ref().unwrap().to_bytes(&state);
            assert!(Carried::from_bytes(&field, &state[1..]).is_err());
            assert!(Carried::from_bytes(&field[1..], &state).is_err());
            saved = Some((state, field));
        }
        system.step(end).unwrap();
    }
    assert!(system.ledger.split > 100 && system.ledger.merged > 100);
    let field = system.carried.as_ref().unwrap();
    let exact = |x: Vec3| flow.field(sub(x, MIDDLE), end);
    let own = error(field, &system.gas, exact);
    let best = error(&direct(flow, &system.gas, end), &system.gas, exact);
    println!(
        "steps {} split {} merged {} linear {} error {own:.4} exact potential {best:.4}",
        system.steps, system.ledger.split, system.ledger.merged, field.linear
    );
    assert!(own < 1.5 * best, "{own} {best}");
    let sum = field.summary(&system.gas, MIDDLE);
    println!("{sum:?}");
    assert!(sum.failed == 0 && sum.divergence.iter().all(|d| *d < 0.3));

    let (state, bytes) = saved.unwrap();
    for with in [true, false] {
        let mut again = System::from_bytes(&state, None).unwrap();
        again.carried = with.then(|| Carried::from_bytes(&bytes, &state).unwrap());
        while again.time < end {
            again.step(end).unwrap();
        }
        assert!(again.to_bytes() == system.to_bytes(), "{with}");
        assert!(!with || again.carried == system.carried);
    }
}
