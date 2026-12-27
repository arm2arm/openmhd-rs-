//! Frozen O1 geometry controls. No polynomial solve or coupled step.
use galaxy_types::{CellId, EntityId};
use moving_mesh::three_d::{
    Boundary3, BoundaryPatch3 as Plane, Domain3, Vec3,
    bounded::{Attempt, Cell, Error, Field, Graph, Resolution, Support},
};

const BOX: Domain3 = Domain3 {
    anchor: [-16.; 3],
    width: [32.; 3],
    boundary: Boundary3::Bounded,
};

fn id(i: usize) -> CellId {
    CellId::new(EntityId::new(0xbf17_0000_0000_0001, i as u64))
}

fn cells(points: impl IntoIterator<Item = Vec3>) -> Vec<Cell> {
    points
        .into_iter()
        .enumerate()
        .map(|(i, centre)| Cell {
            id: id(i),
            centre,
            volume: 1.,
            diameter: 2.,
            neighbours: vec![],
            walls: vec![],
        })
        .collect()
}

fn link(graph: &mut [Cell], i: usize, j: usize) {
    graph[i].neighbours.push(id(j));
    graph[j].neighbours.push(id(i));
}

fn first(graph: &[Cell]) -> Result<Support, Error> {
    Graph::new(BOX, graph)?.support(id(0), Field::VectorPotential, Attempt::First)
}

// Literal graphs ring2, ring4 and ring6 in bounded-mhd/fit/support.json.
fn ring(attempt: Attempt, depth: usize, radius: f64) {
    let mut batch = cells([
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
        [radius, 0., 0.],
        [radius, 1. / 16., 0.],
        [0., -1., -1.],
    ]);
    for i in 1..=10 {
        link(&mut batch, if i < depth { i - 1 } else { 0 }, i);
    }
    link(&mut batch, depth - 1, 11);
    link(&mut batch, 0, 12);
    link(&mut batch, 11, 13);
    let select = |input: &[Cell]| {
        Graph::new(BOX, input)
            .unwrap()
            .support(id(0), Field::CleaningScalar, attempt)
            .unwrap()
    };
    let result = select(&batch);
    assert_eq!(attempt.rings_radius(), (depth, radius as u8));
    assert_eq!(
        result.rows.iter().map(|r| r.owner).collect::<Vec<_>>(),
        (0..12).map(id).collect::<Vec<_>>()
    );
    assert_eq!(result.rows[11].weight_squared, 1. / (1. + radius * radius));
    batch.reverse();
    for cell in &mut batch {
        cell.neighbours.reverse();
    }
    assert_eq!(select(&batch), result);
}

#[test]
fn two_rings() {
    ring(Attempt::First, 2, 4.);
}

#[test]
fn four_rings() {
    ring(Attempt::Second, 4, 6.);
}

#[test]
fn six_rings() {
    ring(Attempt::Last, 6, 8.);
}

#[test]
fn radius_is_not_a_traversal_cut() {
    let mut input = cells([
        [0.; 3],
        [5., 0., 0.],
        [0., 0., 1.],
        [4., 2f64.powi(-30), 0.],
    ]);
    link(&mut input, 0, 1);
    link(&mut input, 1, 2);
    link(&mut input, 0, 3);
    let support = first(&input).unwrap();
    assert_eq!(
        support.rows.iter().map(|x| x.owner).collect::<Vec<_>>(),
        [id(0), id(2)]
    );
}

#[test]
fn capacity_keeps_the_complete_diagnostic() {
    let mut input = cells((0..=256).map(|i| [f64::from(i) / 256., 0., 0.]));
    for i in (1..=256).rev() {
        link(&mut input, 0, i);
    }
    assert_eq!(
        first(&input),
        Err(Error::BoundaryStencilCapacity((0..=256).map(id).collect()))
    );
    input.pop();
    input[0].neighbours.remove(0);
    assert_eq!(first(&input).unwrap().rows.len(), 256);
}

#[test]
fn target_planes_and_corner_basis() {
    let domain = Domain3 {
        anchor: [-0.5, -1., -1.],
        width: [4.; 3],
        boundary: Boundary3::Bounded,
    };
    let mut input = cells([[3., 0.5, 2.], [2.5, 1.5, 1.75]]);
    link(&mut input, 0, 1);
    input[0].volume = 0.125;
    input[0].walls = vec![Plane(5), Plane(2), Plane(1)];
    input[1].walls = vec![Plane(0), Plane(3)];
    let graph = Graph::new(domain, &input).unwrap();
    for (field, expected) in [
        (
            Field::VectorPotential,
            vec![1., -1., 2., -0.5, 0.5, 2., 0.125, -2., 0.5, -1.],
        ),
        (
            Field::CleaningScalar,
            vec![
                1.,
                -1.,
                2.,
                -0.5,
                0.5,
                -2.,
                0.5,
                2.,
                -1.,
                0.125,
                -1. / 6.,
                1.,
                -0.25,
                -2.,
                1.,
                -0.125,
                8. / 6.,
                -1.,
                0.25,
                -1. / 48.,
            ],
        ),
    ] {
        let support = graph.support(id(0), field, Attempt::Last).unwrap();
        assert_eq!(support.h, 0.5);
        assert_eq!(
            support.walls,
            [(Plane(1), 1.), (Plane(2), -3.), (Plane(5), 2.)]
        );
        let central = &support.rows[0];
        assert_eq!(central.weight_squared, 1.);
        assert_eq!(central.monomials[0], 1.);
        assert!(central.monomials[1..].iter().all(|&x| x == 0.));
        let other = &support.rows[1];
        assert_eq!(other.displacement, [-1., 2., -0.5]);
        assert_eq!(other.weight_squared, 0.16);
        assert_eq!(other.monomials.len(), expected.len());
        for (i, (&x, y)) in other.monomials.iter().zip(expected).enumerate() {
            if field == Field::CleaningScalar && matches!(i, 10 | 16 | 19) {
                assert!((x - y).abs() <= 1e-15);
            } else {
                assert_eq!(x, y);
            }
        }
    }
    let neighbour = graph
        .support(id(1), Field::CleaningScalar, Attempt::Last)
        .unwrap();
    assert_eq!(neighbour.rows[0].monomials.len(), 10);
}

#[test]
fn opposites_and_diameter() {
    let mut input = cells([[0.; 3]]);
    for walls in [vec![0, 1], vec![2, 3], vec![4, 5], vec![5, 2, 1, 0, 3, 4]] {
        input[0].walls = walls.into_iter().map(Plane).collect();
        assert_eq!(
            first(&input),
            Err(Error::BoundaryResolutionUnresolved(Resolution::Opposite))
        );
    }
    input[0].walls.clear();
    input[0].diameter = 8.;
    assert_eq!(first(&input).unwrap().rows.len(), 1);
    input[0].diameter = 129. / 16.;
    assert_eq!(
        first(&input),
        Err(Error::BoundaryResolutionUnresolved(Resolution::Diameter))
    );
}

#[test]
fn bad_graph_and_domain() {
    let mut input = cells([[0.; 3], [1.; 3]]);
    link(&mut input, 0, 1);
    for domain in [
        Domain3 {
            boundary: Boundary3::Periodic,
            ..BOX
        },
        Domain3 {
            width: [f64::INFINITY; 3],
            ..BOX
        },
        Domain3 {
            width: [0.; 3],
            ..BOX
        },
    ] {
        assert!(matches!(
            Graph::new(domain, &input),
            Err(Error::InvalidDomain)
        ));
    }
    assert!(matches!(Graph::new(BOX, &[]), Err(Error::InvalidDomain)));
    let graph = Graph::new(BOX, &input).unwrap();
    assert_eq!(
        graph.support(id(2), Field::CleaningScalar, Attempt::First),
        Err(Error::MissingCell(id(2)))
    );
    let mut invalid = input.clone();
    invalid[1].id = id(0);
    assert_eq!(first(&invalid), Err(Error::DuplicateCell(id(0))));
    for v in [0., -1., f64::NAN, f64::INFINITY] {
        let mut bad = input.clone();
        bad[0].diameter = v;
        assert_eq!(first(&bad), Err(Error::InvalidCell(id(0))));
        bad[0] = input[0].clone();
        bad[0].volume = v;
        assert_eq!(first(&bad), Err(Error::InvalidCell(id(0))));
    }
    for p in [[f64::NAN; 3], [16.; 3], [-17.; 3]] {
        let mut bad = input.clone();
        bad[0].centre = p;
        assert_eq!(first(&bad), Err(Error::InvalidCell(id(0))));
    }
    for walls in [vec![Plane(6)], vec![Plane(1); 2]] {
        let mut bad = input.clone();
        bad[0].walls = walls;
        assert_eq!(first(&bad), Err(Error::InvalidCell(id(0))));
    }
    for neighbours in [vec![id(1); 2], vec![id(0)], vec![]] {
        let mut bad = input.clone();
        bad[0].neighbours = neighbours;
        assert!(matches!(first(&bad), Err(Error::InvalidFace(..))));
    }
    input[0].neighbours.push(id(9));
    assert_eq!(first(&input), Err(Error::MissingCell(id(9))));
}
