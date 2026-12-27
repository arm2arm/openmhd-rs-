use super::*;
use Field::{CleaningScalar as Phi, VectorPotential as A};

fn matrix<const N: usize>(rows: &[[f64; N]]) -> Vec<Vec<D>> {
    rows.iter()
        .map(|r| r.iter().copied().map(D::from_f64).collect())
        .collect()
}

fn coefficients(dep: &Dependency, expected: &[(usize, f64)]) {
    assert_eq!(dep.numerators.len(), expected.len());
    for ((i, x), &(j, value)) in dep.numerators.iter().zip(expected) {
        assert_eq!(*i, j);
        let numerator = dep.denominator.mul(&D::from_f64(value)).unwrap();
        assert_eq!(x.components(), numerator.components());
    }
}

#[test]
fn direct_dependencies() {
    let rows = matrix(&[
        [1., 0., 0.],
        [2., 0., 0.],
        [0.; 3],
        [0., 1., 0.],
        [1., -3., 0.],
    ]);
    let (keep, deps) = eliminate(&rows, 3).unwrap();
    assert_eq!(keep, [0, 3]);
    assert_eq!(deps.iter().map(|d| d.row).collect::<Vec<_>>(), [1, 2, 4]);
    coefficients(&deps[0], &[(0, 2.)]);
    coefficients(&deps[1], &[]);
    coefficients(&deps[2], &[(0, 1.), (3, -3.)]);
}

#[test]
fn tiny_pivot() {
    for step in [2f64.powi(-20), f64::from_bits(1)] {
        let rows = matrix(&[[1., 0., 0.], [1., step, 0.], [2., step * 2., 0.]]);
        let (keep, deps) = eliminate(&rows, 3).unwrap();
        assert_eq!(keep, [0, 1]);
        assert_eq!(deps.len(), 1);
        assert_eq!(deps[0].row, 2);
        coefficients(&deps[0], &[(1, 2.)]);
    }
}

fn low(n: u8) -> Vec<(BoundaryPatch3, f64)> {
    (0..n).map(|k| (BoundaryPatch3(2 * k), -0.5)).collect()
}

fn sparse(row: &[D]) -> Vec<(usize, f64)> {
    row.iter()
        .enumerate()
        .filter(|(_, x)| x.sign() != 0)
        .map(|(i, x)| {
            let value = x.rounded_binary64().unwrap();
            assert_eq!(x.components(), D::from_f64(value).components());
            (i, value)
        })
        .collect()
}

#[test]
fn vector_wall() {
    let s = assemble(A, &low(1)).unwrap();
    assert_eq!(s.divisor, 1);
    assert_eq!(s.retained, (0..15).collect::<Vec<_>>());
    assert_eq!(s.raw.len(), 15);
    assert!(s.dependencies.is_empty());
    let expected = [
        vec![(0, 1.), (1, -0.5), (4, 0.125)],
        vec![(2, 1.), (7, -0.5)],
        vec![(3, 1.), (8, -0.5)],
        vec![(5, 1.)],
        vec![(6, 1.)],
        vec![(9, 1.)],
    ];
    let powers = [
        [0, 0, 0],
        [0, 1, 0],
        [0, 0, 1],
        [0, 2, 0],
        [0, 0, 2],
        [0, 1, 1],
    ];
    for channel in [1, 2] {
        for (i, terms) in expected.iter().enumerate() {
            let j = 6 * (channel - 1) + i;
            assert_eq!(
                s.identities[j],
                Identity {
                    plane: BoundaryPatch3(0),
                    trace: Trace::Tangential(channel as u8),
                    tangential: powers[i],
                }
            );
            assert_eq!(
                sparse(&s.raw[j]),
                terms
                    .iter()
                    .map(|(k, x)| (k + channel * 10, *x))
                    .collect::<Vec<_>>()
            );
        }
    }
    for (j, terms) in [vec![(1, 1.), (4, -0.5)], vec![(7, 1.)], vec![(8, 1.)]]
        .iter()
        .enumerate()
    {
        assert_eq!(
            s.identities[j + 12],
            Identity {
                plane: BoundaryPatch3(0),
                trace: Trace::NormalDerivative,
                tangential: powers[j],
            }
        );
        assert_eq!(&sparse(&s.raw[j + 12]), terms);
    }
}

#[test]
fn scalar_edge() {
    let s = assemble(Phi, &low(2)).unwrap();
    assert_eq!(s.retained, (0..9).collect::<Vec<_>>());
    assert_eq!(s.columns - s.retained.len(), 1);
    assert_eq!(s.dependencies.len(), 3);
    for (i, d) in s.dependencies.iter().enumerate() {
        assert_eq!(d.row, 9 + i);
        d.verify(&s.raw, &s.retained).unwrap();
    }
}

#[test]
fn scalar_corner() {
    let s = assemble(Phi, &low(3)).unwrap();
    assert_eq!(s.columns, 20);
    assert_eq!(s.raw.len(), 30);
    assert_eq!(s.retained, (0..16).chain(20..23).collect::<Vec<_>>());
    assert_eq!(s.dependencies.len(), 11);
    assert_eq!(s.divisor, 3);
    // Exact equality after clearing the factor three of the stored L.
    assert_eq!(
        sparse(&s.raw[0]),
        [(0, 3.), (1, -1.5), (4, 0.375), (10, -0.0625)]
    );
    assert_eq!(s.entry(0, 10), Some((-1, -4, &[1u32][..])));
}

#[test]
fn vector_corner() {
    let offset = [-0.25, 0.5, -0.75];
    let input = [0, 3, 4].map(BoundaryPatch3);
    let s = assemble(
        A,
        &std::array::from_fn::<_, 3, _>(|k| (input[k], offset[k])),
    )
    .unwrap();
    assert_eq!(s.raw.len(), 45);
    assert_eq!(s.columns, 30);
    assert_eq!(s.retained.len(), 27);
    assert_eq!(s.dependencies.len(), 18);
    // Each component is the product of the distances to its two
    // tangential planes. Differentiate along the normal to get zero.
    for (axis, (a, b, ab)) in [(1, 2, 9), (0, 2, 8), (0, 1, 7)].into_iter().enumerate() {
        let terms = [
            (0, offset[a] * offset[b]),
            (a + 1, -offset[b]),
            (b + 1, -offset[a]),
            (ab, 1.),
        ];
        for row in &s.raw {
            let mut residual = D::zero();
            for (j, x) in terms {
                residual = residual
                    .add(&row[10 * axis + j].mul(&D::from_f64(x)).unwrap())
                    .unwrap();
            }
            assert_eq!(residual.sign(), 0);
        }
    }
}

#[test]
fn interior_and_bad_inputs() {
    for (field, n) in [(A, 30), (Phi, 10)] {
        let s = assemble(field, &[]).unwrap();
        assert_eq!(s.columns, n);
        assert!(s.raw.is_empty() && s.retained.is_empty() && s.dependencies.is_empty());
    }
    for bad in [
        vec![(6, -1.)],
        vec![(0, 1.)],
        vec![(3, -1.)],
        vec![(1, 0.)],
        vec![(0, f64::NAN)],
        vec![(1, f64::INFINITY)],
        vec![(4, -1.), (0, -1.)],
        vec![(0, -1.), (1, 1.)],
        vec![(2, -1.), (2, -1.)],
    ] {
        let planes = bad
            .into_iter()
            .map(|(i, x)| (BoundaryPatch3(i), x))
            .collect::<Vec<_>>();
        assert_eq!(assemble(Phi, &planes).unwrap_err(), Error::InvalidWallChart);
    }
}
