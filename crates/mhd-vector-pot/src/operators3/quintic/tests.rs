use super::*;
use moving_mesh::three_d::Image3;

fn grid(n: usize) -> Vec<Vec3> {
    (0..n.pow(3))
        .map(|i| [i / (n * n), i / n % n, i % n].map(|j| (j as f64 + 0.5) / n as f64))
        .collect()
}

#[test]
fn cardinal_knot_weights_and_partition() {
    for (w, m) in weights(0.).into_iter().zip([1., 26., 66., 26., 1., 0.]) {
        assert!((120. * w - m).abs() < 3e-14);
    }
    for i in 0..=16 {
        let t = f64::from(i) / 16.;
        let w = weights(t);
        assert!(w.iter().all(|&x| x >= 0.));
        assert!((w.iter().sum::<f64>() - 1.).abs() < 1e-15);
        for (u, v) in w.iter().zip(weights(1. - t).iter().rev()) {
            assert!((u - v).abs() < 1e-15);
        }
    }
}

#[test]
fn solve_displaced_permuted_and_shifted_values() {
    let n = 8;
    let mut points = grid(n);
    let mut samples: Vec<_> = (0..n.pow(3))
        .map(|i| [i % 13, i % 17, i % 19].map(|v| v as f64 / 32.))
        .collect();
    let regular = Spline::fit(n, &points, &samples).unwrap();
    assert_eq!(regular.corrections, 0);
    assert!(regular.residual < 1e-13);
    for (i, p) in points.iter_mut().enumerate() {
        p[i % 3] += (i % 7) as f64 / 512.;
    }
    let fit = Spline::fit(n, &points, &samples).unwrap();
    assert!(fit.corrections > 0);
    let gauge = samples[0];
    points.reverse();
    samples.reverse();
    for a in &mut samples {
        *a = plus(*a, 1., [2., -1., 4.]);
    }
    let other = Spline::fit(n, &points, &samples).unwrap();
    for (&x, &a) in points.iter().zip(&samples) {
        let p = x.map(|t| t * n as f64 - 0.5);
        let y = plus(gauge, 1., fit.sample(p));
        let z = plus(
            samples[0],
            1.,
            other.sample(plus(p, n as f64, [1., -1., 2.])),
        );
        assert!(max_norm(&[sub(a, z), sub(z, plus(y, 1., [2., -1., 4.]))]).unwrap() < 1e-12);
    }
}

#[test]
fn constants_are_exact_and_duplicate_bins_fail() {
    let mut p = grid(8);
    let a = vec![[0.125, -0.5, 0.375]; p.len()];
    let fit = Spline::fit(8, &p, &a).unwrap();
    assert_eq!(fit.residual, 0.);
    assert_eq!(fit.sample([1.51, 2.92, 0.75]), [0.; 3]);
    p[1] = p[0].map(|v| v + 1.);
    assert!(matches!(
        Spline::fit(8, &p, &a),
        Err(FitError3::DuplicateSample)
    ));
}

#[test]
fn duffy_integrates_total_degree_fifteen() {
    let factorial = |m: i32| (1..=m).map(f64::from).product::<f64>();
    for i in 0..=15 {
        for j in 0..=15 - i {
            let got = triangle([0.; 3], [1., 0., 0.], [0., 1., 0.], |p| {
                [p[0].powi(i) * p[1].powi(j); 3]
            });
            let exact = 2. * factorial(i) * factorial(j) / factorial(i + j + 2);
            assert!((got[0] / exact - 1.).abs() < 1e-14, "{i} {j} {got:?}");
        }
    }
}

#[test]
fn knot_cut_face_reproduces_polynomial_and_rejects_bad_rings() {
    let n = 16;
    // The central variance of the quintic weights is 1/2, skewness zero.
    let coeff = (0..16_usize.pow(3))
        .map(|i| {
            let x = (i / 256) as f64 - 8.;
            let y = (i / 16 % 16) as f64 - 7.;
            [(x * x - 0.5) * (y * y * y - 1.5 * y), 1., 0.]
        })
        .collect();
    let spline = Spline {
        n,
        coeff,
        residual: 0.,
        corrections: 0,
    };
    let a = 1.25 / 16.;
    let b = 1.50 / 16.;
    let mut ring = [[-a, -b, 0.], [a, -b, 0.], [a, b, 0.], [-a, b, 0.]];
    let mut f = OperatorFace3 {
        left: 0,
        right: Some(1),
        right_image: Image3::ZERO,
        normal: [0., 0., 1.],
        centroid: [8.5 / 16.; 3],
        area: 4. * a * b,
    };
    let y = face_mean(&spline, f, &ring).unwrap();
    let exact = (1.25 * 1.25 / 3.) * (1. + 1.50 * 1.50);
    assert!((y[0] - exact).abs() < 2e-14 && (y[1] - 1.).abs() < 2e-14);
    f.centroid[0] += 1.;
    assert_eq!(y, face_mean(&spline, f, &ring).unwrap());
    f.area *= 2.;
    assert!(face_mean(&spline, f, &ring).is_err());
    f.area /= 2.;
    ring.reverse();
    assert!(face_mean(&spline, f, &ring).is_err());
    ring[0][0] = f64::NAN;
    assert!(face_mean(&spline, f, &ring).is_err());
}
