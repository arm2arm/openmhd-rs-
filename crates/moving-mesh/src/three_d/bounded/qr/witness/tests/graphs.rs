//! Same input geometry and synthetic ID order as the private design tests.
//! No matrix, pivot or enclosure is loaded from a comparison packet.

use crate::three_d::bounded::{
    Attempt, Boundary3, BoundaryPatch3, Cell, Domain3, Field, Graph, Vec3, design::Design,
};
use galaxy_types::{CellId, EntityId};

fn id(i: usize) -> CellId {
    CellId::new(EntityId::new(0xbf17_0000_0000_0001, i as u64))
}

fn graph(points: &[Vec3], edges: impl IntoIterator<Item = (usize, usize)>) -> Vec<Cell> {
    let mut cells: Vec<_> = points
        .iter()
        .enumerate()
        .map(|(i, &centre)| Cell {
            id: id(i),
            centre,
            volume: 1.,
            diameter: 2.,
            neighbours: vec![],
            walls: vec![],
        })
        .collect();
    for (i, j) in edges {
        cells[i].neighbours.push(id(j));
        cells[j].neighbours.push(id(i));
    }
    cells
}

pub(super) fn interior(cells: &[Cell], attempt: Attempt) -> Design {
    let domain = Domain3 {
        anchor: [-16.; 3],
        width: [32.; 3],
        boundary: Boundary3::Bounded,
    };
    Graph::new(domain, cells)
        .unwrap()
        .dyadic_design(id(0), Field::CleaningScalar, attempt)
        .unwrap()
}

pub(super) fn thin() -> Design {
    let e = 1. / 134_217_728.;
    let points = [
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
    ];
    let cells = graph(&points, (1..points.len()).map(|i| (0, i)));
    interior(&cells, Attempt::First)
}

pub(super) fn ring() -> Vec<Cell> {
    let points = [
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
        [8., 0., 0.],
        [8., 1. / 16., 0.],
        [0., -1., -1.],
    ];
    let edges = (1..=5)
        .map(|i| (i - 1, i))
        .chain((6..=10).map(|i| (0, i)))
        .chain([(5, 11), (0, 12), (11, 13)]);
    graph(&points, edges)
}

pub(super) fn corner(field: Field) -> Design {
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Bounded,
    };
    let cells: Vec<_> = (0..8)
        .map(|i| {
            let bits = [i / 4, i / 2 % 2, i % 2];
            Cell {
                id: id(i),
                centre: bits.map(|b| 0.25 + 0.5 * b as f64),
                volume: 0.125,
                diameter: 3_f64.sqrt() / 2.,
                neighbours: [4, 2, 1].map(|mask| id(i ^ mask)).to_vec(),
                walls: bits
                    .into_iter()
                    .enumerate()
                    .map(|(k, bit)| BoundaryPatch3((2 * k + bit) as u8))
                    .collect(),
            }
        })
        .collect();
    Graph::new(domain, &cells)
        .unwrap()
        .dyadic_design(id(0), field, Attempt::First)
        .unwrap()
}
