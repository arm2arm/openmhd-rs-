use galaxy_types::{CellId, EntityId};
use moving_mesh::three_d::{
    Boundary3, Domain3, Generator3, GeometryError3, HalfSpaceOracle3, Image3, Vec3,
    kinetic::inventory::{MinimumAt3, OwnerPlanes3, PlaneDecision3, owner_plane_inventory3},
};
use std::collections::BTreeSet;

fn site(id: u64, position: Vec3) -> Generator3 {
    Generator3 {
        id: CellId::new(EntityId::new(1, id)),
        position,
        winding: Image3::ZERO,
    }
}
fn domain(width: Vec3) -> Domain3 {
    Domain3 {
        anchor: [0.; 3],
        width,
        boundary: Boundary3::Periodic,
    }
}
fn decision(p: &OwnerPlanes3, id: CellId, image: [i64; 3]) -> PlaneDecision3 {
    p.neighbours
        .iter()
        .find(|r| r.neighbour == id)
        .unwrap()
        .images()
        .find(|&(n, _)| n == Image3(image))
        .unwrap()
        .1
}
fn owner(d: Domain3, g: &[Generator3], w: &[Vec3]) -> OwnerPlanes3 {
    owner_plane_inventory3(d, [0.; 3], g, w, g[0].id, 1., 20000).unwrap()
}

#[test]
fn raw_cl3_box_keeps_six_axis_images_and_labels_all_lower_dimensional_contacts() {
    let g = [site(1, [0.5; 3])];
    let p = owner(domain([1.; 3]), &g, &[[0.; 3]]);
    assert!(p.walls.is_empty());
    let row = &p.neighbours[0];
    assert_eq!((row.lower, row.upper), (Image3([-3; 3]), Image3([3; 3])));
    assert_eq!(row.images().count(), 342);
    let count = |v| row.images().filter(|&(_, kind)| kind == v).count();
    assert_eq!(count(PlaneDecision3::AxisSelf), 6);
    assert_eq!(count(PlaneDecision3::DistantSelf), 316);
    assert_eq!(count(PlaneDecision3::SelfContact { dimension: 1 }), 12);
    assert_eq!(count(PlaneDecision3::SelfContact { dimension: 0 }), 8);
    assert!(row.images().all(|(n, _)| n != Image3::ZERO));
    assert!(matches!(
        owner_plane_inventory3(domain([1.; 3]), [0.; 3], &g, &[[0.; 3]], g[0].id, 1., 341),
        Err(GeometryError3::ResourceLimit(_))
    ));
    assert_eq!(
        owner_plane_inventory3(domain([1.; 3]), [0.; 3], &g, &[[0.; 3]], g[0].id, 1., 342).unwrap(),
        p
    );
}

#[test]
fn strict_pruning_retains_exact_box_tangency_and_distinguishes_each_adjacent_word() {
    let d = domain([1., 2., 1.]);
    let mut g = [site(1, [0.125, 0.25, 0.5]), site(2, [0.625, 0.75, 0.5])];
    let w = [[0.; 3]; 2];
    let tangent = g[1].position[0].to_bits();
    for (bits, keep) in [(tangent - 1, true), (tangent, true), (tangent + 1, false)] {
        g[1].position[0] = f64::from_bits(bits);
        let evidence = decision(&owner(d, &g, &w), g[1].id, [1, 0, 0]);
        assert_eq!(evidence.kept(), keep);
        if keep {
            assert!(matches!(
                evidence,
                PlaneDecision3::Candidate {
                    minimum: MinimumAt3::Start,
                    ..
                }
            ));
        }
    }
}

#[test]
fn interior_minimum_retains_competitor_excluded_at_both_endpoint_clouds() {
    let d = domain([1., 2., 1.]);
    let g = [site(1, [0.125, 0.25, 0.5]), site(2, [0.625, 0.25, 0.5])];
    // For n=(1,0,0), g(s)=3/4 + 4s²-4s. Positive at 0 and 1, negative at 1/2.
    let steady = owner(d, &g, &[[0.; 3]; 2]);
    assert!(!decision(&steady, g[1].id, [1, 0, 0]).kept());
    assert!(!decision(&steady, g[1].id, [1, 1, 0]).kept());
    let p = owner(d, &g, &[[0.; 3], [0., 2., 0.]]);
    assert!(matches!(
        decision(&p, g[1].id, [1, 0, 0]),
        PlaneDecision3::Candidate {
            minimum: MinimumAt3::Interior,
            ..
        }
    ));
}

#[test]
fn long_paths_keep_distant_image_indices_and_common_motion_and_lifts_cancel() {
    let d = domain([1.; 3]);
    let mut g = [site(9, [0.125, 0.25, 0.5]), site(2, [0.875, 0.5, 0.5])];
    let w = [[0.; 3], [6., 0., 0.]];
    let p = owner(d, &g, &w);
    let neighbour = p
        .neighbours
        .iter()
        .find(|r| r.neighbour == g[1].id)
        .unwrap();
    assert_eq!((neighbour.lower.0[0], neighbour.upper.0[0]), (-9, 2));
    assert!(decision(&p, g[1].id, [-6, 0, 0]).kept());
    for s in &mut g {
        s.winding = Image3([i64::MAX, i64::MIN, 1 << 56]);
    }
    let boosted = [[8., -4., 2.], [14., -4., 2.]];
    assert_eq!(p, owner(d, &g, &boosted));
    g.reverse();
    assert_eq!(
        p,
        owner_plane_inventory3(
            d,
            [0.; 3],
            &g,
            &[boosted[1], boosted[0]],
            g[1].id,
            1.,
            20000
        )
        .unwrap()
    );
    g[0].winding.0[0] = i64::MIN;
    assert!(matches!(
        owner_plane_inventory3(
            d,
            [0.; 3],
            &g,
            &[boosted[1], boosted[0]],
            g[1].id,
            1.,
            20000
        ),
        Err(GeometryError3::ImageOverflow)
    ));
}

#[test]
fn unsampled_intersection_periodic_image_and_near_miss_have_distinct_outcomes() {
    let g = [site(1, [0.125, 0.25, 0.5]), site(2, [0.875, 0.25, 0.5])];
    let w = [[0.; 3], [0.75, 0., 0.]];
    assert!(matches!(
        owner_plane_inventory3(domain([1.; 3]), [0.; 3], &g, &w, g[0].id, 1., 10000),
        Err(GeometryError3::CoincidentGenerators { .. })
    ));
    let mut distinct = g;
    distinct[1].position[1] = f64::from_bits(0.25_f64.to_bits() + 1);
    assert!(
        decision(
            &owner(domain([1.; 3]), &distinct, &w),
            distinct[1].id,
            [-1, 0, 0]
        )
        .kept()
    );
}

#[test]
fn bounded_inventory_keeps_six_translating_walls_and_rejects_endpoint_contact() {
    let d = Domain3 {
        boundary: Boundary3::Bounded,
        ..domain([1.; 3])
    };
    let g = [site(4, [0.25; 3]), site(2, [0.75; 3])];
    let w = [[8., -4., 2.]; 2];
    let p = owner_plane_inventory3(d, w[0], &g, &w, g[0].id, 1., 7).unwrap();
    assert_eq!(
        p.walls.iter().map(|x| x.0).collect::<Vec<_>>(),
        [0, 1, 2, 3, 4, 5]
    );
    assert_eq!(p.neighbours.len(), 1);
    assert_eq!(
        p.neighbours[0].images().collect::<Vec<_>>(),
        [(Image3::ZERO, PlaneDecision3::Bounded)]
    );
    let mut contact = w;
    contact[1][0] += 0.25;
    assert!(
        matches!(owner_plane_inventory3(d,w[0],&g,&contact,g[0].id,1.,7),
        Err(GeometryError3::GeneratorOutside{id}) if id==g[1].id)
    );
    assert!(matches!(
        owner_plane_inventory3(d, w[0], &g, &w, g[0].id, 1., 6),
        Err(GeometryError3::ResourceLimit(_))
    ));
}

#[test]
fn every_oriented_positive_face_of_independent_periodic_mesh_is_in_the_inventory() {
    let d = domain([1.; 3]);
    let g: Vec<_> = (0..8)
        .map(|i| {
            site(
                i + 1,
                std::array::from_fn(|k| if i & (1 << k) != 0 { 0.75 } else { 0.25 }),
            )
        })
        .collect();
    let w = vec![[0.5, -0.25, 0.125]; g.len()];
    let mesh = HalfSpaceOracle3::build(d, &g).unwrap();
    for cell in mesh.cells() {
        let p = owner_plane_inventory3(d, [0.; 3], &g, &w, cell.generator.id, 0.25, 8000).unwrap();
        let kept: BTreeSet<_> = p
            .neighbours
            .iter()
            .flat_map(|row| {
                row.images()
                    .filter(|(_, proof)| proof.kept())
                    .map(|(n, _)| (row.neighbour, n))
            })
            .collect();
        assert_eq!(cell.incidences.len(), 6);
        assert!(
            cell.incidences
                .iter()
                .all(|f| kept.contains(&f.neighbour.unwrap()))
        );
    }
}

#[test]
fn malformed_paths_wrong_owner_and_bounded_winding_fail_before_an_inventory() {
    let d = domain([1.; 3]);
    let g = [site(1, [0.5; 3])];
    assert!(matches!(
        owner_plane_inventory3(d, [0.; 3], &g, &[], g[0].id, 1., 500),
        Err(GeometryError3::InvalidTopology(_))
    ));
    assert!(matches!(
        owner_plane_inventory3(d, [0.; 3], &g, &[[0.; 3]], site(99, [0.; 3]).id, 1., 500),
        Err(GeometryError3::InvalidTopology(_))
    ));
    assert!(matches!(
        owner_plane_inventory3(d, [0.; 3], &g, &[[f64::NAN; 3]], g[0].id, 1., 500),
        Err(GeometryError3::NonFiniteGenerator { .. })
    ));
    assert!(matches!(
        owner_plane_inventory3(d, [0.; 3], &[g[0], g[0]], &[[0.; 3]; 2], g[0].id, 1., 2000),
        Err(GeometryError3::DuplicateId { .. })
    ));
    let mut b = g;
    b[0].winding = Image3([0, 1, 0]);
    assert!(matches!(
        owner_plane_inventory3(
            Domain3 {
                boundary: Boundary3::Bounded,
                ..d
            },
            [0.; 3],
            &b,
            &[[0.; 3]],
            g[0].id,
            1.,
            500
        ),
        Err(GeometryError3::BoundedWinding { .. })
    ));
}
