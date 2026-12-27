use super::super::qr::{
    Value, Verdict,
    weighted::{Refusal, fit},
};
use super::super::{Boundary3, BoundaryPatch3 as Plane, Cell, Domain3, Vec3};
use super::*;
use galaxy_types::EntityId;

const BOX: Domain3 = Domain3 {
    anchor: [-16.; 3],
    width: [32.; 3],
    boundary: Boundary3::Bounded,
};
const A: Field = Field::VectorPotential;
const PHI: Field = Field::CleaningScalar;

fn id(i: usize) -> CellId {
    CellId::new(EntityId::new(0xbf17_0000_0000_0001, i as u64))
}

fn star(points: impl IntoIterator<Item = Vec3>) -> Vec<Cell> {
    let mut result: Vec<_> = points
        .into_iter()
        .enumerate()
        .map(|(i, centre)| Cell {
            id: id(i),
            centre,
            volume: 1.,
            diameter: 2.,
            neighbours: if i == 0 { vec![] } else { vec![id(0)] },
            walls: vec![],
        })
        .collect();
    result[0].neighbours = (1..result.len()).map(id).collect();
    result
}

fn unit8(field: Field) -> Design {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Bounded,
    };
    let mut cells = Vec::new();
    for i in 0..8 {
        let bits = [i / 4, i / 2 % 2, i % 2];
        cells.push(Cell {
            id: id(i),
            centre: bits.map(|b| 0.25 + 0.5 * b as f64),
            volume: 0.125,
            diameter: 3_f64.sqrt() / 2.,
            neighbours: [4, 2, 1].map(|mask| id(i ^ mask)).to_vec(),
            walls: bits
                .iter()
                .enumerate()
                .map(|(k, &bit)| Plane((2 * k + bit) as u8))
                .collect(),
        });
    }
    Graph::new(domain, &cells)
        .unwrap()
        .dyadic_design(id(0), field, Attempt::First)
        .unwrap()
}

fn check_entry(value: Option<Parts<'_>>, expected: f64) {
    assert_eq!(value.unwrap(), D::from_f64(expected).components());
}

#[test]
fn scalar_corner() {
    let q = unit8(PHI);
    assert_eq!(q.rows(), 7);
    assert_eq!(q.constraints().retained.len(), 19);
    assert_eq!(q.constraints().divisor, 3);
    assert_eq!(q.rank(), Rank::Full(1));
    assert_eq!(q.dimension(), 1);
    for (i, w) in [1., 2., 2., 3., 2., 3., 3.].into_iter().enumerate() {
        assert_eq!(q.support().rows[i].owner, id(i));
        check_entry(q.denominator(i), w);
        let [x, y, z] = [i / 4, i / 2 % 2, i % 2].map(|b| b as f64);
        // Here each coordinate is 0 or 1. The numerator is three
        // times the factorial-scaled monomial, even for pure cubes.
        let row = [
            3.,
            3. * x,
            3. * y,
            3. * z,
            1.5 * x,
            3. * x * y,
            3. * x * z,
            1.5 * y,
            3. * y * z,
            1.5 * z,
            0.5 * x,
            1.5 * x * y,
            1.5 * x * z,
            1.5 * x * y,
            3. * x * y * z,
            1.5 * x * z,
            0.5 * y,
            1.5 * y * z,
            1.5 * y * z,
            0.5 * z,
        ];
        for (j, expected) in row.into_iter().enumerate() {
            check_entry(q.entry(i, j), expected);
        }
    }
}

#[test]
fn vector_corner() {
    let q = unit8(A);
    assert_eq!(q.rows(), 21);
    assert_eq!(q.constraints().retained.len(), 27);
    assert_eq!(q.constraints().divisor, 1);
    assert_eq!(q.rank(), Rank::Full(3));
    assert_eq!(q.dimension(), 3);
    for channel in 0..3 {
        for (i, w) in [1., 2., 2., 3., 2., 3., 3.].into_iter().enumerate() {
            assert_eq!(q.support().rows[i].owner, id(i));
            let row = channel * 7 + i;
            check_entry(q.denominator(row), w);
            let [x, y, z] = [i / 4, i / 2 % 2, i % 2].map(|b| b as f64);
            let block = [1., x, y, z, x / 2., y / 2., z / 2., x * y, x * z, y * z];
            for j in 0..30 {
                let value = if j / 10 == channel { block[j % 10] } else { 0. };
                check_entry(q.entry(row, j), value);
            }
        }
    }
}

const SHORT: [Vec3; 11] = [
    [0., 0., 0.],
    [1., 0., 0.],
    [-1., 0., 0.],
    [0., 1., 0.],
    [0., -1., 0.],
    [0., 0., 1.],
    [0., 0., -1.],
    [1., 1., 0.],
    [1., 0., 1.],
    [0., 1., 1.],
    [-1., -1., 0.],
];

#[test]
fn surplus() {
    let cells = star(SHORT);
    let g = Graph::new(BOX, &cells).unwrap();
    for (field, n) in [(PHI, 11), (A, 33)] {
        let q = g.dyadic_design(id(0), field, Attempt::Last).unwrap();
        assert_eq!(q.rows(), n);
        assert_eq!(q.rank(), Rank::InsufficientSurplus);
    }
}

fn plane_cells() -> Vec<Cell> {
    star([
        [0., 0., 0.],
        [-1., 0., 0.],
        [-1., 1., 0.],
        [0., -1., 0.],
        [-1., -1., 0.],
        [0., 1., 0.],
        [1., -1., 0.],
        [1., 0., 0.],
        [1., 1., 0.],
        [2., -1., 0.],
        [2., 0., 0.],
        [2., 1., 0.],
    ])
}

#[test]
fn plane() {
    let cells = plane_cells();
    let g = Graph::new(BOX, &cells).unwrap();
    for (field, n) in [(PHI, 6), (A, 18)] {
        let q = g.dyadic_design(id(0), field, Attempt::First).unwrap();
        assert_eq!(q.rows(), 2 * n);
        assert_eq!(q.rank(), Rank::Deficient(n));
    }
}

fn thin_cells() -> Vec<Cell> {
    let e = 1. / 134_217_728.;
    star([
        [0., 0., 0.],
        [1., 0., 1.],
        [-1., 0., -1.],
        [0., 1., 0.],
        [0., -1., 0.],
        [0., 0., e],
        [0., 0., -e],
        [1., 1., 1.],
        [1., 0., 1. + e],
        [0., 1., e],
        [-1., -1., -1.],
        [0., -1., -e],
    ])
}

#[test]
fn thin() {
    let cells = thin_cells();
    let q = Graph::new(BOX, &cells)
        .unwrap()
        .dyadic_design(id(0), PHI, Attempt::First)
        .unwrap();
    assert_eq!(q.rank(), Rank::Full(10));
    assert_eq!(
        q.denominator(5).unwrap(),
        D::dyadic((1_u64 << 54) + 1, 54).components()
    );
}

fn ring_cells() -> Vec<Cell> {
    let mut cells =
        star(
            SHORT
                .into_iter()
                .chain([[8., 0., 0.], [8., 1. / 16., 0.], [0., -1., -1.]]),
        );
    for cell in &mut cells {
        cell.neighbours.clear();
    }
    let mut link = |a: usize, b: usize| {
        cells[a].neighbours.push(id(b));
        cells[b].neighbours.push(id(a));
    };
    for i in 1..=5 {
        link(i - 1, i);
    }
    for i in 6..=10 {
        link(0, i);
    }
    link(5, 11);
    link(0, 12);
    link(11, 13);
    cells
}

#[test]
fn ring_six() {
    let cells = ring_cells();
    let g = Graph::new(BOX, &cells).unwrap();
    for (attempt, n) in [(Attempt::First, 8), (Attempt::Second, 10)] {
        let q = g.dyadic_design(id(0), PHI, attempt).unwrap();
        assert_eq!(q.rows(), n);
        assert_eq!(q.rank(), Rank::InsufficientSurplus);
    }
    let q = g.dyadic_design(id(0), PHI, Attempt::Last).unwrap();
    assert_eq!(q.rows(), 12);
    assert!(q.support().rows.iter().map(|r| r.owner).eq((0..12).map(id)));
    assert_eq!(q.rank(), Rank::Full(10));
}

#[test]
fn inexact_chart() {
    let reject = |domain, cells: &[Cell]| {
        let g = Graph::new(domain, cells).unwrap();
        g.support(id(0), PHI, Attempt::First).unwrap();
        assert_eq!(
            g.dyadic_design(id(0), PHI, Attempt::First).unwrap_err(),
            Error::InexactChart
        );
    };
    let mut cells = star([[0.; 3]]);
    cells[0].volume = 2.;
    reject(BOX, &cells);
    let eps = 1. / ((1_u64 << 60) as f64);
    reject(BOX, &star([[eps, 0., 0.], [1., 0., 0.]]));
    let mut corner = star([[0.5; 3]]);
    corner[0].walls = vec![Plane(1)];
    reject(
        Domain3 {
            anchor: [eps, 0., 0.],
            width: [1.; 3],
            boundary: Boundary3::Bounded,
        },
        &corner,
    );
}

#[test]
fn quotient_rounding() {
    let third = |n: D| Value::rational(&n, 3).unwrap();
    let z = third(D::zero());
    assert_eq!(z.bounds, [0., 0.]);
    assert_eq!(z.score, 0.);
    let sixth = 1_f64 / 6.;
    for sign in [1., -1.] {
        let q = third(D::from_f64(sign / 2.));
        assert_eq!(q.score, sign * sixth);
        let mut endpoints = [sign * sixth, sign * sixth.next_up()];
        if sign < 0. {
            endpoints.reverse();
        }
        assert_eq!(q.bounds, endpoints);
    }
    let numerator = D::dyadic((1_u64 << 53) + 1, 53);
    let exact = (1_f64 / 3.).next_up();
    assert_eq!(
        D::from_f64(exact)
            .mul(&D::dyadic(3, 0))
            .unwrap()
            .components(),
        numerator.components()
    );
    let x = third(numerator);
    assert_eq!(x.score, exact);
    assert_eq!(x.bounds, [exact, exact]);
    let first = 1_f64;
    let second = first.next_up();
    let last = second.next_up();
    for (offset, bracket, expected) in [(1, [first, second], first), (3, [second, last], last)] {
        let n = D::dyadic((1_u64 << 53) + offset, 53);
        let x = Value::rational(&n, 1).unwrap();
        assert_eq!(x.score, expected);
        assert_eq!(x.bounds, bracket);
    }
}

fn corner_map(field: Field, polys: &[&[f64]], samples: &[[f64; 7]], sums: [f64; 3]) {
    let design = unit8(field);
    let map = fit(&design).unwrap();
    assert_eq!(
        map.constraint.as_ref().unwrap().audit().metrics.verdict,
        Verdict::Admissible
    );
    assert_eq!(map.reduced.audit().metrics.verdict, Verdict::Admissible);
    let n = polys[0].len();
    assert_eq!(map.k.len(), polys.len() * n);
    assert_eq!(map.root_weights.len(), samples.len() * 7);
    let denom = sums[0] + sums[1] / 2_f64.sqrt() + sums[2] / 3_f64.sqrt();
    let mut max_error = 0_f64;
    for (i, row) in map.k.iter().enumerate() {
        assert_eq!(row.len(), samples.len() * 7);
        for (j, &x) in row.iter().enumerate() {
            let mask = j % 7;
            let w = 1. / f64::from(1 + mask.count_ones()).sqrt();
            assert_eq!(map.root_weights[j].score, w.sqrt());
            let expected = if i / n == j / 7 {
                polys[i / n][i % n] * samples[j / 7][mask] * w / denom
            } else {
                0.
            };
            assert!(x.bounds[0] <= x.score && x.score <= x.bounds[1]);
            max_error = max_error.max((x.score - expected).abs());
        }
    }
    println!("maximum_entry_error {max_error:.17e}");
    assert!(max_error <= 1e-10);
}

#[test]
fn scalar_map() {
    corner_map(
        PHI,
        &[&[
            1., 2., 2., 2., 0., 4., 4., 0., 4., 0., 0., 0., 0., 0., 8., 0., 0., 0., 0., 0.,
        ]],
        &[[1., 3., 3., 9., 3., 9., 9.]],
        [1., 27., 243.],
    );
}

#[test]
fn vector_map() {
    corner_map(
        A,
        &[
            &[1., 0., 2., 2., 0., 0., 0., 0., 0., 4.],
            &[1., 2., 0., 2., 0., 0., 0., 0., 4., 0.],
            &[1., 2., 2., 0., 0., 0., 0., 4., 0., 0.],
        ],
        &[
            [1., 3., 3., 9., 1., 3., 3.],
            [1., 3., 1., 3., 3., 9., 3.],
            [1., 1., 3., 3., 3., 3., 9.],
        ],
        [1., 19., 99.],
    );
}

#[test]
fn interior_map() {
    let cells = ring_cells();
    let g = Graph::new(BOX, &cells).unwrap();
    for attempt in [Attempt::First, Attempt::Second] {
        let design = g.dyadic_design(id(0), PHI, attempt).unwrap();
        assert!(matches!(
            fit(&design),
            Err(Refusal::Observations(Rank::InsufficientSurplus))
        ));
    }
    let design = g.dyadic_design(id(0), PHI, Attempt::Last).unwrap();
    let map = fit(&design).unwrap();
    assert!(map.constraint.is_none());
    assert_eq!(map.k.len(), 10);
    let mut max_error = 0_f64;
    for (i, row) in map.k.iter().enumerate() {
        assert_eq!(row.len(), 12);
        for j in 0..10 {
            let mut observed = 0.;
            for (k, entry) in row.iter().enumerate() {
                let [x, y, z] = design.support().rows[k].displacement;
                let basis = [
                    1.,
                    x,
                    y,
                    z,
                    x * x / 2.,
                    y * y / 2.,
                    z * z / 2.,
                    x * y,
                    x * z,
                    y * z,
                ];
                observed += entry.score * basis[j];
            }
            assert!(observed.is_finite());
            let expected = if i == j { 1. } else { 0. };
            max_error = max_error.max((observed - expected).abs());
        }
    }
    println!("maximum_entry_error {max_error:.17e}");
    assert!(max_error <= 1e-10);
}

#[test]
fn deficient_map() {
    let cells = plane_cells();
    let design = Graph::new(BOX, &cells)
        .unwrap()
        .dyadic_design(id(0), PHI, Attempt::First)
        .unwrap();
    assert!(matches!(
        fit(&design),
        Err(Refusal::Observations(Rank::Deficient(6)))
    ));
}

#[test]
fn thin_map() {
    let cells = thin_cells();
    let design = Graph::new(BOX, &cells)
        .unwrap()
        .dyadic_design(id(0), PHI, Attempt::First)
        .unwrap();
    assert_eq!(design.rank(), Rank::Full(10));
    match fit(&design) {
        Err(Refusal::Reduced(a)) => {
            assert_eq!(a.metrics.verdict, Verdict::RankRatio);
            assert_eq!(a.pivots, [0, 2, 1, 7, 6, 5, 3, 9, 4, 8]);
            let last = a.metrics.rho.last().unwrap();
            assert!(a.r[9][9].bounds[0] > 0.);
            assert!(last.bounds[0] > 0. && last.bounds[1] < 1e-10);
            assert!(a.metrics.kappa_f.bounds[0] > 1e8);
            println!("rho_last {:.17e} {:.17e}", last.bounds[0], last.bounds[1]);
            println!("kappa_lower {:.17e}", a.metrics.kappa_f.bounds[0]);
        }
        Err(other) => panic!("wrong rejection {other:?}"),
        Ok(_) => panic!("thin map was admitted"),
    }
}
