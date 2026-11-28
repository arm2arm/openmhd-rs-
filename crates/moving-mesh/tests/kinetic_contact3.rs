use galaxy_types::{CellId, EntityId};
use moving_mesh::three_d::{
    Boundary3, BoundaryPatch3, Domain3, Generator3, GeometryError3, HalfSpaceOracle3, Image3, Vec3,
    kinetic::contact::{FaceContact3, KineticCellPath3, OwnerConstraint3},
};

fn site(i: u64, position: Vec3) -> Generator3 {
    Generator3 {
        id: CellId::new(EntityId::new(1, i)),
        position,
        winding: Image3::ZERO,
    }
}
fn domain(boundary: Boundary3) -> Domain3 {
    Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary,
    }
}
fn neighbour(g: Generator3, image: [i64; 3]) -> OwnerConstraint3 {
    OwnerConstraint3::Neighbour(g.id, Image3(image))
}
fn path(b: Boundary3, g: &[Generator3], v: &[Vec3], i: usize) -> KineticCellPath3 {
    KineticCellPath3::new(domain(b), [0.; 3], g, v, g[i].id, 1., 40000).unwrap()
}
fn offsets(c: &FaceContact3) -> Vec<Vec3> {
    c.vertices()
        .iter()
        .map(|v| v.owner_offset().unwrap())
        .collect()
}
fn double_area_x(p: &[Vec3]) -> f64 {
    p.iter()
        .zip(p.iter().cycle().skip(1))
        .map(|(a, b)| a[1] * b[2] - a[2] * b[1])
        .sum()
}

#[test]
fn own_images_distinguish_facet_edge_vertex_and_empty_with_outward_order() {
    let g = site(3, [0.5; 3]);
    let path = path(Boundary3::Periodic, &[g], &[[2., -3., 0.]], 0);
    let cell = path.at(3, 3).unwrap();
    for axis in [-1, 1] {
        let c = cell.contact(neighbour(g, [axis, 0, 0])).unwrap();
        assert_eq!(c.dimension(), Some(2));
        assert_eq!(c.vertices().len(), 4);
        assert_eq!(double_area_x(&offsets(&c)), 2. * axis as f64);
    }
    let edge = cell.contact(neighbour(g, [1, 1, 0])).unwrap();
    assert_eq!(edge.dimension(), Some(1));
    assert_eq!(offsets(&edge), [[0.5, 0.5, -0.5], [0.5, 0.5, 0.5]]);
    let point = cell.contact(neighbour(g, [1, 1, 1])).unwrap();
    assert_eq!(point.dimension(), Some(0));
    assert_eq!(offsets(&point), [[0.5; 3]]);
    for img in [[2, 0, 0], [i64::MAX, 0, 0]] {
        assert_eq!(cell.contact(neighbour(g, img)).unwrap().dimension(), None);
    }
}

#[test]
fn exact_nonsimple_birth_has_no_face_then_a_point_then_a_positive_square() {
    let g = [
        site(1, [0.75, 0.5, 0.5]),
        site(2, [0.25, 0.5, 0.5]),
        site(3, [0.5, 0.75, 0.5]),
        site(4, [0.5, 0.25, 0.5]),
        site(5, [0.5, 0.5, 0.25]),
        site(6, [0.5, 0.5, 0.8125]),
    ];
    let mut v = [[0.; 3]; 6];
    v[5][2] = -0.125;
    for (i, j, sign) in [(4, 5, 1.), (5, 4, -1.)] {
        let trajectory = path(Boundary3::Bounded, &g, &v, i);
        let query = neighbour(g[j], [0; 3]);
        assert_eq!(
            trajectory
                .at(0, 0)
                .unwrap()
                .contact(query)
                .unwrap()
                .dimension(),
            None
        );
        let event = trajectory.at(1, 1).unwrap().contact(query).unwrap();
        assert_eq!(event.dimension(), Some(0));
        assert_eq!(offsets(&event), [[0., 0., 0.25 * sign]]);
        let face = trajectory.at(1, 0).unwrap().contact(query).unwrap();
        assert_eq!(face.dimension(), Some(2));
        let p = offsets(&face);
        assert_eq!(p.len(), 4);
        assert!(
            p.iter().all(|pt| pt[2] == sign * 0.21875
                && pt[0].abs() == 0.03125
                && pt[1].abs() == 0.03125)
        );
    }
}

#[test]
fn moving_walls_use_relative_velocity_and_keep_their_physical_patch_identity() {
    let g = site(4, [0.375, 0.5, 0.5]);
    let trajectory = KineticCellPath3::new(
        domain(Boundary3::Bounded),
        [0.125, 0., 0.],
        &[g],
        &[[0.25, 0., 0.]],
        g.id,
        1.,
        6,
    )
    .unwrap();
    for (tag, lower, upper) in [(0, -0.375, 0.625), (1, -0.4375, 0.5625), (2, -0.5, 0.5)] {
        let cell = trajectory.at(tag, 1).unwrap();
        for (patch, x) in [(0, lower), (1, upper)] {
            let face = cell
                .contact(OwnerConstraint3::Wall(BoundaryPatch3(patch)))
                .unwrap();
            assert_eq!(face.dimension(), Some(2));
            assert!(offsets(&face).iter().all(|p| p[0] == x));
        }
    }
}

#[test]
fn seam_faces_keep_both_image_keys_at_large_common_winding() {
    let mut g = [site(4, [0.875, 0.5, 0.5]), site(8, [0.125, 0.5, 0.5])];
    g[0].winding = Image3([i64::MAX - 1, 0, 0]);
    g[1].winding = Image3([i64::MAX, 0, 0]);
    for (i, j, sign) in [(0, 1, 1_i64), (1, 0, -1)] {
        let path = path(Boundary3::Periodic, &g, &[[4., -1., 0.]; 2], i);
        let cell = path.at(1, 1).unwrap();
        for (image, offset, direction) in [(0, 0.125, 1.), (-sign, -0.375, -1.)] {
            let f = cell.contact(neighbour(g[j], [image, 0, 0])).unwrap();
            let pts = offsets(&f);
            assert_eq!(pts.len(), 4);
            assert!(pts.iter().all(|p| p[0] == offset * sign as f64));
            assert_eq!(double_area_x(&pts), 2. * direction * sign as f64);
        }
        assert_eq!(
            cell.contact(neighbour(g[j], [sign, 0, 0]))
                .unwrap()
                .dimension(),
            None
        );
    }
}

#[test]
fn same_positive_plane_with_two_neighbour_ids_is_rejected() {
    let g = [
        site(1, [0.25, 0.5, 0.5]),
        site(2, [0.75, 0.5, 0.5]),
        site(3, [0.75, 0.5, 0.5]),
    ];
    let path = path(Boundary3::Bounded, &g, &[[0.; 3]; 3], 0);
    let cell = path.at(0, 0).unwrap();
    for n in &g[1..] {
        assert!(matches!(
            cell.contact(neighbour(*n, [0; 3])),
            Err(GeometryError3::InvalidTopology(
                "ambiguous positive kinetic face"
            ))
        ));
    }
}

#[test]
fn clipped_piece_matches_all_static_backend_incident_facet_vertices() {
    let g = [
        site(4, [0.375, 0.3125, 0.25]),
        site(3, [0.25, 0.6875, 0.625]),
        site(2, [0.75, 0.5, 0.375]),
        site(1, [0.625, 0.8125, 0.75]),
    ];
    let v = [[0.; 3]; 4];
    let d = domain(Boundary3::Bounded);
    let mesh = HalfSpaceOracle3::build(d, &g).unwrap();
    let mut visited = 0;
    for i in 0..g.len() {
        let path = path(Boundary3::Bounded, &g, &v, i);
        let cell = path.at(7, 3).unwrap();
        let record = mesh.cell(mesh.cell_by_id(g[i].id).unwrap()).unwrap();
        for inc in &record.incidences {
            let face = &mesh.faces()[inc.face as usize];
            let key = match face.key {
                moving_mesh::three_d::FaceKey3::Boundary { patch, .. } => {
                    OwnerConstraint3::Wall(patch)
                }
                _ => {
                    let (id, n) = inc.neighbour.unwrap();
                    OwnerConstraint3::Neighbour(id, n)
                }
            };
            let actual = cell.contact(key).unwrap();
            let local = offsets(&actual);
            assert_eq!(actual.dimension(), Some(2));
            assert_eq!(local.len(), face.polygon.len());
            for q in &face.polygon {
                assert!(local.iter().any(|x| {
                    (0..3).all(|k| (x[k] - (q[k] + inc.chart_translation[k])).abs() <= 4e-15)
                }));
            }
            visited += 1;
        }
    }
    assert!(visited > 20);
}

#[test]
fn bad_times_keys_collisions_and_raw_inventory_limits_return_errors() {
    let g = site(2, [0.5; 3]);
    let p = path(Boundary3::Periodic, &[g], &[[0.; 3]], 0);
    for (k, bits) in [(2, 0), (0, 61)] {
        assert!(p.at(k, bits).is_err());
    }
    let cell = p.at(1, 1).unwrap();
    for key in [
        neighbour(g, [0; 3]),
        neighbour(site(3, [0.1; 3]), [0; 3]),
        OwnerConstraint3::Wall(BoundaryPatch3(0)),
    ] {
        assert!(cell.contact(key).is_err());
    }
    assert!(matches!(
        KineticCellPath3::new(
            domain(Boundary3::Periodic),
            [0.; 3],
            &[g],
            &[[0.; 3]],
            g.id,
            1.,
            341
        ),
        Err(GeometryError3::ResourceLimit(_))
    ));
    let pair = [site(1, [0.25, 0.5, 0.5]), site(2, [0.75, 0.5, 0.5])];
    assert!(matches!(
        KineticCellPath3::new(
            domain(Boundary3::Periodic),
            [0.; 3],
            &pair,
            &[[1., 0., 0.], [0.; 3]],
            pair[0].id,
            1.,
            10000
        ),
        Err(GeometryError3::CoincidentGenerators { .. })
    ));
}
