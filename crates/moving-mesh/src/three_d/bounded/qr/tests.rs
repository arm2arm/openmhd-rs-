use super::super::D;
use super::*;

// Literal columns of L^T after exact elimination, or of the reduced
// design, from benchmarks/galaxy/bounded-mhd/fit/controls.json.
fn retained(x: f64) -> Factor {
    factor(
        Kind::Constraints,
        &[0, 1],
        &[vec![1., 0., 0.], vec![1., x, 0.]],
    )
    .unwrap()
}

fn encloses(x: Value, value: f64) {
    assert!(
        x.bounds[0] <= value && x.bounds[1] >= value,
        "{x:?} vs {value}"
    );
    assert!(x.bounds[0] <= x.score && x.bounds[1] >= x.score);
}

#[test]
fn identity_and_completion() {
    for swapped in [false, true] {
        let mut cols = [vec![1., 0., 0.], vec![0., 1., 0.]];
        let mut ids = [0, 3];
        if swapped {
            ids.reverse();
            cols.reverse();
        }
        let f = factor(Kind::Constraints, &ids, &cols).unwrap();
        let a = f.audit();
        assert_eq!(a.pivots, [0, 3]);
        assert_eq!(a.steps[0].scores, [(ids[0], 1.), (ids[1], 1.)]);
        assert_eq!(a.metrics.verdict, Verdict::Admissible);
        assert_eq!(a.metrics.kappa_f.score, 2_f64.sqrt() * 2_f64.sqrt());
        encloses(a.metrics.kappa_f, 2.);
        assert_eq!(a.null_signs, [1]);
        for (i, row) in a.r.iter().enumerate() {
            for (j, &x) in row.iter().enumerate() {
                let expected = if i == j { 1. } else { 0. };
                assert_eq!(x.score, expected);
                encloses(x, expected);
            }
        }
        assert_eq!(a.z.len(), 3);
        for (i, row) in a.z.iter().enumerate() {
            assert_eq!(row.len(), 1);
            let expected = if i == 2 { 1. } else { 0. };
            assert_eq!(row[0].score, expected);
            encloses(row[0], expected);
        }
        assert_eq!(f.left_inverse().unwrap_err(), Error::NoInverseAction);
    }
}

#[test]
fn tiny() {
    let f = retained(1. / 1_048_576.);
    let a = f.audit();
    assert_eq!(a.metrics.verdict, Verdict::Admissible);
    assert_eq!(a.metrics.rho.len(), 2);
    assert!(a.metrics.rho[1].bounds[0] > 1e-10);
    assert!(a.metrics.kappa_f.bounds[1] < 1e8);
}

#[test]
fn condition() {
    let f = retained(1. / 67_108_864.);
    let a = f.audit();
    assert_eq!(a.metrics.verdict, Verdict::Condition);
    assert!(a.metrics.kappa_f.bounds[0] > 1e8);
    assert!(a.metrics.rho.iter().all(|x| x.bounds[0] > 1e-10));
    assert_eq!(f.left_inverse().unwrap_err(), Error::NoInverseAction);
    let g = factor(
        Kind::Reduced,
        &[0, 1],
        &[vec![1., 0., 0.], vec![1., 1. / 67_108_864., 0.]],
    )
    .unwrap();
    assert_eq!(g.audit().metrics.verdict, Verdict::Condition);
    assert_eq!(g.left_inverse().unwrap_err(), Error::NoInverseAction);
}

#[test]
fn rank_ratio() {
    let f = retained(1. / 17_179_869_184.);
    let a = f.audit();
    assert_eq!(a.metrics.verdict, Verdict::RankRatio);
    assert!(a.metrics.kappa_f.bounds[0] > 1e8);
    assert!(a.metrics.rho.iter().any(|x| x.bounds[1] < 1e-10));
    assert_eq!(f.left_inverse().unwrap_err(), Error::NoInverseAction);
}

fn reduced(
    cols: [Vec<f64>; 3],
    scales: [f64; 3],
    pivots: [usize; 3],
    signs: [i8; 3],
    expected: [[i32; 5]; 3],
    denominator: u64,
) -> Factor {
    let f = factor(Kind::Reduced, &[0, 1, 2], &cols).unwrap();
    let a = f.audit();
    assert_eq!(a.metrics.verdict, Verdict::Admissible);
    assert_eq!(a.sizes.iter().map(|x| x.score).collect::<Vec<_>>(), scales);
    assert_eq!(a.pivots, pivots);
    assert_eq!(
        a.steps.iter().map(|x| x.beta_sign).collect::<Vec<_>>(),
        signs
    );
    let left = f.left_inverse().unwrap();
    assert_eq!(left.len(), 3);
    for (row, want) in left.iter().zip(expected) {
        assert_eq!(row.len(), 5);
        for (&value, numerator) in row.iter().zip(want) {
            let goal = D::from_f64(f64::from(numerator));
            let scaled = value
                .bounds
                .map(|x| D::from_f64(x).mul(&D::dyadic(denominator, 0)).unwrap());
            assert!(scaled[0].cmp(&goal).unwrap().is_le());
            assert!(scaled[1].cmp(&goal).unwrap().is_ge());
            let d = D::dyadic(denominator, 0);
            let delta = D::from_f64(value.score)
                .mul(&d)
                .unwrap()
                .sub(&goal)
                .unwrap();
            let abs = if delta.sign() < 0 { delta.neg() } else { delta };
            let error = abs.mul(&D::dyadic(1_000_000_000_000, 0)).unwrap();
            assert!(error.cmp(&d).unwrap().is_le());
        }
    }
    f
}

#[test]
fn scaled_fit() {
    let f = reduced(
        [
            vec![0., 0., 2., 0., 0.],
            vec![0., -4., 0., 0., 0.],
            vec![-8., 0., 0., 0., 0.],
        ],
        [2., 4., 8.],
        [0, 1, 2],
        [-1, 1, -1],
        [[0, 0, 4, 0, 0], [0, -2, 0, 0, 0], [-1, 0, 0, 0, 0]],
        8,
    );
    encloses(f.audit().metrics.kappa_f, 3.);
}

#[test]
fn repivot() {
    reduced(
        [
            vec![-2., 0., 0., 0., 0.],
            vec![-3., 4., 0., 0., 0.],
            vec![0., 0., 7., 0., 0.],
        ],
        [2., 5., 7.],
        [0, 2, 1],
        [1, -1, 1],
        [[-28, -21, 0, 0, 0], [0, 14, 0, 0, 0], [0, 0, 8, 0, 0]],
        56,
    );
}

#[test]
fn zero_scale_and_rank() {
    let x = vec![1., 0., 0., 0.];
    assert_eq!(
        factor(Kind::Reduced, &[0, 1], &[x.clone(), vec![0.; 4]]).unwrap_err(),
        Error::ZeroScale
    );
    assert_eq!(
        factor(Kind::Reduced, &[0, 1], &[x.clone(), x]).unwrap_err(),
        Error::Rank
    );
}

#[test]
fn decision_edges() {
    use Verdict::*;
    use decision::classify;
    let d = [1., 1.];
    let rho = [[0.5, 1.]];
    let k = [3., 3.];
    // Use outward binary endpoints for this crossing and exact integers
    // for the singleton at the threshold.
    assert_eq!(
        classify(
            &[[
                9.999999999e-11_f64.next_down(),
                1.000000001e-10_f64.next_up()
            ]],
            1,
            k,
            d
        ),
        BoundaryQRDecisionUnresolved
    );
    assert_eq!(
        classify(&rho, 1, [99_999_999., 100_000_001.], d),
        BoundaryQRDecisionUnresolved
    );
    assert_eq!(classify(&[d], 10_000_000_000, [1e8, 1e8], d), Admissible);
    assert_eq!(
        classify(&[d], 1, [2., 2.], [-1e-50, 1e-50]),
        BoundaryQRDecisionUnresolved
    );
    assert_eq!(
        classify(&[d], 1, [2., f64::INFINITY], d),
        BoundaryQRDecisionUnresolved
    );
    assert_eq!(
        classify(&[[0., 0.], [0., 1.]], 1, k, d),
        BoundaryQRDecisionUnresolved
    );
    assert_eq!(
        classify(&[[0., 0.]], 1, [99_999_999., 100_000_001.], d),
        BoundaryQRDecisionUnresolved
    );
}

#[test]
fn unsupported_inputs() {
    let fail = |ids: &[usize], cols: &[Vec<f64>]| factor(Kind::Reduced, ids, cols).unwrap_err();
    assert_eq!(fail(&[], &[]), Error::InvalidInput);
    assert_eq!(
        fail(&[0, 1], &[vec![1., 0.], vec![1.]]),
        Error::InvalidInput
    );
    assert_eq!(fail(&[0, 1], &[vec![1.], vec![1.]]), Error::InvalidInput);
    assert_eq!(
        fail(&[0, 0], &[vec![1., 0.], vec![0., 1.]]),
        Error::InvalidInput
    );
    for x in [f64::INFINITY, f64::NAN, f64::from_bits(1), f64::MAX] {
        assert_eq!(fail(&[0], &[vec![x]]), Error::BoundaryQRDecisionUnresolved);
    }
}

fn grid_unit() -> D {
    D::from_components(1, -288, &[1]).unwrap()
}

fn endpoints(q: Interval) -> [D; 2] {
    let (a, b) = q.endpoints();
    [a.exact().unwrap(), b.exact().unwrap()]
}

fn same(q: Interval, lo: &D, hi: &D) {
    let [a, b] = endpoints(q);
    assert_eq!(a.components(), lo.components());
    assert_eq!(b.components(), hi.components());
}

#[test]
fn grid_rounding() {
    let u = grid_unit();
    let z = D::zero();
    for x in [&u, &u.neg(), &z] {
        same(Interval::enclose(x).unwrap(), x, x);
    }
    same(Interval::enclose(&u.half()).unwrap(), &z, &u);
    same(Interval::enclose(&u.half().neg()).unwrap(), &u.neg(), &z);
    let at = D::from_components(1, -256, &[1]).unwrap();
    let value = at.add(&u.half()).unwrap();
    same(
        Interval::enclose(&value).unwrap(),
        &at,
        &at.add(&u).unwrap(),
    );
    assert_eq!(
        Interval::enclose(&D::from_components(1, 224, &[1]).unwrap()).unwrap_err(),
        Error::BoundaryQRDecisionUnresolved
    );
}

#[test]
fn directed_roots() {
    let two = D::dyadic(2, 0);
    let [lo, hi] = endpoints(Interval::integer(2).root().unwrap());
    assert!(lo.mul(&lo).unwrap().cmp(&two).unwrap().is_lt());
    assert!(hi.mul(&hi).unwrap().cmp(&two).unwrap().is_gt());
    assert_eq!(hi.sub(&lo).unwrap().components(), grid_unit().components());
    let three = D::dyadic(3, 0);
    let [lo, hi] = endpoints(Interval::integer(3).reciprocal().unwrap());
    assert!(lo.mul(&three).unwrap().cmp(&D::one()).unwrap().is_lt());
    assert!(hi.mul(&three).unwrap().cmp(&D::one()).unwrap().is_gt());
    assert_eq!(hi.sub(&lo).unwrap().components(), grid_unit().components());
    same(Interval::integer(4).root().unwrap(), &two, &two);
    let eighth = D::dyadic(1, 3);
    same(Interval::integer(8).reciprocal().unwrap(), &eighth, &eighth);
}

#[test]
fn separate_hulls() {
    let tiny = 1. / ((1_u64 << 60) as f64);
    let lost = ONE
        .add(Value::input(tiny).unwrap())
        .unwrap()
        .sub(ONE)
        .unwrap();
    let d = D::dyadic(1, 60);
    assert_eq!(lost.score, 0.);
    assert_eq!(lost.bounds, [0., tiny]);
    same(*lost.proof(), &d, &d);
    assert_eq!(
        ONE.div(lost).unwrap_err(),
        Error::BoundaryQRDecisionUnresolved
    );
}

#[test]
fn signed_interval_products() {
    let span = |a, b| Interval::between(&D::from_f64(a), &D::from_f64(b)).unwrap();
    let x = span(-2., 3.);
    let y = span(-4., 5.);
    assert_eq!(x.mul(y).unwrap(), span(-12., 15.));
    assert_eq!(x.neg(), span(-3., 2.));
    assert_eq!(
        span(2., 4.).reciprocal().unwrap().mul(x).unwrap(),
        span(-1., 1.5)
    );
    assert_eq!(
        x.reciprocal().unwrap_err(),
        Error::BoundaryQRDecisionUnresolved
    );
}
