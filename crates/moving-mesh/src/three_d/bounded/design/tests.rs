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

#[test]
fn plane() {
    let cells = star([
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
    ]);
    let g = Graph::new(BOX, &cells).unwrap();
    for (field, n) in [(PHI, 6), (A, 18)] {
        let q = g.dyadic_design(id(0), field, Attempt::First).unwrap();
        assert_eq!(q.rows(), 2 * n);
        assert_eq!(q.rank(), Rank::Deficient(n));
    }
}

#[test]
fn thin() {
    let e = 1. / 134_217_728.;
    let cells = star([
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
    ]);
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

#[test]
fn ring_six() {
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
