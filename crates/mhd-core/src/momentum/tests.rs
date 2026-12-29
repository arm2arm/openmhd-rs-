use super::*;
use crate::riemann_with_pressure_blend;

const X: Vec3 = [1., 0., 0.];
const ZERO: Vec3 = [0.; 3];
const SIGNAL: FaceCompletion = FaceCompletion::SignalWeighted;

fn eos() -> IdealGas {
    IdealGas::new(5. / 3.).unwrap()
}

fn close(a: Vec3, b: Vec3) {
    for (x, y) in a.into_iter().zip(b) {
        assert!(
            (x - y).abs() <= 2e-13 * (1. + x.abs() + y.abs()),
            "{a:?} vs {b:?}"
        );
    }
}

fn parts(s: MomentumSplit) -> [Vec3; 5] {
    [
        s.advection,
        s.gas_pressure,
        s.magnetic_pressure,
        s.tension,
        s.diffusion,
    ]
}

fn solve(
    left: Primitive,
    right: Primitive,
    n: Vec3,
    w: Vec3,
    completion: FaceCompletion,
    omega: f64,
) -> (FaceFlux, MomentumSplit) {
    let (flux, split) =
        riemann_with_momentum_split(eos(), left, right, n, w, completion, omega).unwrap();
    let plain = riemann_with_pressure_blend(eos(), left, right, n, w, completion, omega).unwrap();
    assert_eq!(flux.method, plain.method);
    assert_eq!(flux.fluid.map(f64::to_bits), plain.fluid.map(f64::to_bits));
    for (a, b) in [
        (flux.induction, plain.induction),
        (flux.electromotive, plain.electromotive),
        (flux.velocity, plain.velocity),
        (flux.magnetic, plain.magnetic),
    ] {
        assert_eq!(a.map(f64::to_bits), b.map(f64::to_bits));
    }
    assert_eq!(flux.max_speed.to_bits(), plain.max_speed.to_bits());
    assert_eq!(flux.shock_factor.to_bits(), plain.shock_factor.to_bits());
    close(split.total(), from_fn(|k| flux.fluid[k + 1]));
    (flux, split)
}

#[test]
fn uniform_oblique() {
    let n = [0.6, 0.8, 0.];
    let w = [0.2, -0.1, 0.25];
    let q = Primitive {
        density: 1.5,
        pressure: 2.,
        velocity: [0.75, 0.3, -0.4],
        magnetic: [0.5, 0.4, -0.7],
    };
    let mass = q.density * (dot(q.velocity, n) - dot(w, n));
    for weight in [0., 0.375, 1.] {
        let (_, s) = solve(q, q, n, w, SIGNAL, weight);
        close(s.advection, q.velocity.map(|x| mass * x));
        close(s.gas_pressure, n.map(|x| q.pressure * x));
        close(
            s.magnetic_pressure,
            n.map(|x| 0.5 * dot(q.magnetic, q.magnetic) * x),
        );
        close(s.tension, q.magnetic.map(|x| -dot(q.magnetic, n) * x));
        close(s.diffusion, ZERO);
    }
}

#[test]
fn fan_regions() {
    let base = Primitive {
        density: 1.,
        pressure: 1.,
        velocity: ZERO,
        magnetic: [0.5, 0.25, 0.125],
    };
    // Alfvén speed along the normal is 1/2. Vary only the offset of the fan.
    for (v, resolved, blend, two_wave) in [
        (3., "upwind_l", "upwind_l", "upwind_l"),
        (-3., "upwind_r", "upwind_r", "upwind_r"),
        (0.8, "star_l", "blend_star_l", "hll"),
        (-0.8, "star_r", "blend_star_r", "hll"),
        (0.2, "double_l", "blend_double_l", "hll"),
        (-0.2, "double_r", "blend_double_r", "hll"),
    ] {
        let q = Primitive {
            velocity: [v, 0., 0.],
            ..base
        };
        for (omega, tag) in [(1., resolved), (0.5, blend), (0., two_wave)] {
            assert_eq!(solve(q, q, X, ZERO, SIGNAL, omega).1.branch.tag(), tag);
        }
    }
    for magnetic in [ZERO, [0., 0.25, 0.125]] {
        let q = Primitive {
            velocity: [0.125, 0., 0.],
            magnetic,
            ..base
        };
        let (_, s) = solve(q, q, X, ZERO, SIGNAL, 1.);
        assert_eq!(s.branch, MomentumBranch::StarLeft);
        close(s.tension, ZERO);
    }
}

#[test]
fn rotational_completion() {
    // At the contact, the selected double-star tangential B is the right
    // field. Signal weighting replaces that field only for EMF completion.
    let l = Primitive {
        density: 1.,
        pressure: 0.1,
        velocity: [0., 0.1, 0.],
        magnetic: [1., 0.1, 0.],
    };
    let r = Primitive {
        velocity: [0., 0., 0.1],
        magnetic: [1., 0., 0.1],
        ..l
    };
    for completion in [
        FaceCompletion::Intermediate,
        SIGNAL,
        FaceCompletion::SymmetricHll,
    ] {
        let (f, s) = solve(l, r, X, ZERO, completion, 1.);
        assert_eq!(s.branch, MomentumBranch::DoubleLeft);
        close(s.tension, [-1., 0., -0.1]);
        close(s.magnetic_pressure, [0.505, 0., 0.]);
        close(s.gas_pressure, [0.1, 0., 0.]);
        if completion == SIGNAL {
            close(f.magnetic, [1., 0.05, 0.05]);
        }
    }
}

#[test]
fn ale_hll_jump() {
    let mut l = Primitive {
        density: 1.,
        pressure: 0.75,
        velocity: [1.25, 2., -0.5],
        magnetic: [0.4, 0.1, 0.2],
    };
    let mut r = Primitive {
        density: 0.5,
        pressure: 0.4,
        velocity: [-0.125, -0.4, 1.],
        magnetic: [-0.2, 0.3, 0.2],
    };
    let w = [0.125, 0.25, -0.375];
    let (_, s) = solve(l, r, X, w, SIGNAL, 0.);
    assert_eq!(s.branch, MomentumBranch::Hll);
    // Evaluate the jump directly in lab momenta, independently of the ALE boost.
    l.magnetic[0] = 0.1;
    r.magnetic[0] = 0.1;
    let c = eos().fast_speed(l, X).max(eos().fast_speed(r, X));
    let vl = l.velocity[0] - w[0];
    let vr = r.velocity[0] - w[0];
    let sl = vr - c;
    let sr = vl + c;
    let mix = |a: f64, b: f64| (sr * a - sl * b) / (sr - sl);
    close(
        s.diffusion,
        from_fn(|k| sl * sr / (sr - sl) * (r.density * r.velocity[k] - l.density * l.velocity[k])),
    );
    close(
        s.advection,
        from_fn(|k| {
            mix(
                l.density * vl * l.velocity[k],
                r.density * vr * r.velocity[k],
            )
        }),
    );
    close(
        s.tension,
        from_fn(|k| -0.1 * mix(l.magnetic[k], r.magnetic[k])),
    );
    close(s.gas_pressure, [mix(l.pressure, r.pressure), 0., 0.]);
    close(
        s.magnetic_pressure,
        [
            0.5 * mix(dot(l.magnetic, l.magnetic), dot(r.magnetic, r.magnetic)),
            0.,
            0.,
        ],
    );
}

#[test]
fn blend_and_reversal() {
    let l = Primitive {
        density: 1.2,
        pressure: 1.,
        velocity: [0.15, -0.4, 0.2],
        magnetic: [0.35, 0.2, -0.1],
    };
    let r = Primitive {
        density: 0.95,
        pressure: 0.9,
        velocity: [0.1, 0.25, -0.15],
        magnetic: [0.45, -0.1, 0.2],
    };
    let omega = 0.375;
    let a = solve(l, r, X, ZERO, SIGNAL, 1.).1;
    let b = solve(l, r, X, ZERO, SIGNAL, 0.).1;
    let s = solve(l, r, X, ZERO, SIGNAL, omega).1;
    let rev = solve(r, l, X.map(|x| -x), ZERO, SIGNAL, omega).1;
    assert_eq!(s.branch, MomentumBranch::BlendDoubleLeft);
    assert_eq!(rev.branch, MomentumBranch::BlendDoubleRight);
    for ((x, y), (u, v)) in parts(a)
        .into_iter()
        .zip(parts(b))
        .zip(parts(s).into_iter().zip(parts(rev)))
    {
        close(u, from_fn(|k| omega * x[k] + (1. - omega) * y[k]));
        close(u, v.map(|t| -t));
    }
}

#[test]
fn fallback_and_rejection() {
    let q = Primitive {
        density: 1.,
        pressure: 1e-6,
        velocity: ZERO,
        magnetic: X,
    };
    for omega in [0.25, 1.] {
        let (_, s) = solve(q, q, X, ZERO, SIGNAL, omega);
        assert_eq!(s.branch.tag(), "fallback");
        close(s.magnetic_pressure, [0.5, 0., 0.]);
        close(s.tension, [-1., 0., 0.]);
    }
    for (n, weight) in [(ZERO, 1.), (X, -0.1), (X, 1.1), (X, f64::NAN)] {
        assert_eq!(
            riemann_with_momentum_split(eos(), q, q, n, ZERO, SIGNAL, weight).unwrap_err(),
            riemann_with_pressure_blend(eos(), q, q, n, ZERO, SIGNAL, weight).unwrap_err()
        );
    }
}
