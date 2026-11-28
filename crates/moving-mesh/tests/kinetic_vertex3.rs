use galaxy_types::{CellId, EntityId};
use moving_mesh::three_d::{
    Boundary3, BoundaryPatch3, Domain3, Generator3, Image3, Vec3,
    kinetic::{
        CircuitRoots3,
        contact::{
            KineticCellPath3, OwnerConstraint3,
            predicates::{KineticPredicate3, PlaneColumn3::*},
        },
    },
};
fn site(id: u64, position: Vec3) -> Generator3 {
    Generator3 {
        id: CellId::new(EntityId::new(2, id)),
        position,
        winding: Image3::ZERO,
    }
}
fn wall(p: u8) -> OwnerConstraint3 {
    OwnerConstraint3::Wall(BoundaryPatch3(p))
}
fn other(s: Generator3, image: [i64; 3]) -> OwnerConstraint3 {
    OwnerConstraint3::Neighbour(s.id, Image3(image))
}
fn path(
    boundary: Boundary3,
    width: Vec3,
    sites: &[Generator3],
    speeds: &[Vec3],
    owner: usize,
    wall_speed: Vec3,
) -> KineticCellPath3 {
    KineticCellPath3::new(
        Domain3 {
            anchor: [0.; 3],
            width,
            boundary,
        },
        wall_speed,
        sites,
        speeds,
        sites[owner].id,
        1.,
        50000,
    )
    .unwrap()
}
/// The literal coefficients below are small exactly representable dyadics.
fn values(p: &KineticPredicate3) -> Vec<f64> {
    p.coefficients()
        .map(|(s, e, m)| {
            let mag = m.iter().rev().fold(0u64, |n, &w| (n << 32) + u64::from(w));
            (s as f64) * (mag as f64) * 2.0_f64.powi(e)
        })
        .collect()
}

#[test]
fn bounded_wall_scaling_and_bisector_reproduce_known_cramer_coordinates() {
    let s = [site(1, [0.25; 3]), site(2, [0.75, 0.25, 0.25])];
    let planes = path(Boundary3::Bounded, [1.; 3], &s, &[[0.; 3]; 2], 0, [0.; 3])
        .predicate_rows(2.)
        .unwrap();
    let neighbor = other(s[1], [0; 3]);
    let keys = [neighbor, wall(3), wall(5)];
    let vertex = planes.vertex_basis(keys).unwrap();
    assert_eq!(values(&vertex.determinant), [4.]);
    assert_eq!(
        vertex.numerators.each_ref().map(values),
        [vec![1.], vec![3.], vec![3.]]
    );
    for k in keys {
        assert!(values(&vertex.slack(k).unwrap()).is_empty());
    }
    for key in [wall(0), wall(1)] {
        let slack = vertex.slack(key).unwrap();
        let block = planes
            .minor(&[keys[0], keys[1], keys[2], key], &[X, Y, Z, Offset])
            .unwrap();
        assert_eq!(values(&slack), [4.]);
        assert_eq!(values(&slack), values(&block));
    }
    let swapped = planes.vertex_basis([wall(3), neighbor, wall(5)]).unwrap();
    assert_eq!(values(&swapped.determinant), [-4.]);
    assert_eq!(values(&swapped.slack(wall(1)).unwrap()), [-4.]);
}

#[test]
fn translating_walls_and_uniform_boost_keep_actual_vertex_drift() {
    let s = [site(1, [0.25, 0.4, 0.5])];
    for boost in [[0.; 3], [4., -2., 1.]] {
        let local = [0.125, 0., 0.];
        let speed = std::array::from_fn(|i| boost[i] + local[i]);
        let planes = path(Boundary3::Bounded, [1.; 3], &s, &[speed], 0, boost)
            .predicate_rows(2.)
            .unwrap();
        let v = planes.vertex_basis([wall(1), wall(3), wall(5)]).unwrap();
        assert_eq!(values(&v.determinant), [8.]);
        assert_eq!(values(&v.numerators[0]), [6., -1.]);
        assert_eq!(values(&v.slack(wall(0)).unwrap()), [16.]);
    }
}

#[test]
fn two_independent_competitors_share_the_exact_six_site_birth() {
    let s = [
        site(1, [0.75, 0.5, 0.5]),
        site(2, [0.25, 0.5, 0.5]),
        site(3, [0.5, 0.75, 0.5]),
        site(4, [0.5, 0.25, 0.5]),
        site(5, [0.5, 0.5, 0.25]),
        site(6, [0.5, 0.5, 0.8125]),
    ];
    let mut w = [[0.; 3]; 6];
    w[5][2] = -0.125;
    let p = path(Boundary3::Bounded, [1.; 3], &s, &w, 4, [0.; 3])
        .predicate_rows(1.)
        .unwrap();
    let key = |j: usize| other(s[j], [0; 3]);
    let v = p.vertex_basis([key(5), key(0), key(2)]).unwrap();
    let px = v.slack(key(1)).unwrap();
    let py = v.slack(key(3)).unwrap();
    let CircuitRoots3::Isolated { roots, .. } = px.roots(16).unwrap() else {
        panic!("finite birth")
    };
    assert_eq!(roots.len(), 1);
    assert_eq!(
        (roots[0].lower, roots[0].upper, roots[0].multiplicity),
        (32768, 32768, 1)
    );
    assert_eq!(py.sign_at_root(&px, 0, 16).unwrap(), 0);
    assert_eq!(v.determinant.sign_at_root(&px, 0, 16).unwrap(), 1);
    for (n, sgn) in [(0, -1), (1, 0), (2, 1)] {
        assert_eq!(px.sign_at_dyadic(n, 1).unwrap(), sgn);
        assert_eq!(py.sign_at_dyadic(n, 1).unwrap(), sgn);
    }
}

#[test]
fn nonsimple_self_contacts_and_lifted_seam_rows_retain_scaled_words() {
    let mut s = [site(1, [1.75, 0.5, 0.5]), site(2, [0.25, 0.5, 0.5])];
    s[0].winding = Image3([i64::MAX - 1, 0, 0]);
    s[1].winding = Image3([i64::MAX, 0, 0]);
    let p = path(
        Boundary3::Periodic,
        [2., 1., 1.],
        &s,
        &[[3., -1., 4.]; 2],
        0,
        [0.; 3],
    )
    .predicate_rows(7.)
    .unwrap();
    for (axis, dx, off) in [([1, 0, 0], 4., 4.), ([-1, 0, 0], -4., 4.)] {
        let k = other(s[0], axis);
        assert_eq!(values(&p.minor(&[k], &[X]).unwrap()), [dx]);
        assert_eq!(values(&p.minor(&[k], &[Offset]).unwrap()), [off]);
    }
    let k = other(s[1], [0; 3]);
    assert_eq!(values(&p.minor(&[k], &[X]).unwrap()), [1.]);
    assert_eq!(values(&p.minor(&[k], &[Offset]).unwrap()), [0.25]);
    let v = p
        .vertex_basis([
            other(s[0], [1, 0, 0]),
            other(s[0], [0, 1, 0]),
            other(s[0], [0, 0, 1]),
        ])
        .unwrap();
    assert_eq!(
        v.slack(other(s[0], [1, 1, 1])).unwrap().roots(12).unwrap(),
        CircuitRoots3::Persistent
    );
}

#[test]
fn deficient_triples_have_persistent_zero_determinants_and_nonzero_lower_minors() {
    let s = [site(1, [0.5; 3])];
    let p = path(Boundary3::Bounded, [1.; 3], &s, &[[0.; 3]], 0, [0.; 3])
        .predicate_rows(1.)
        .unwrap();
    let v = p.vertex_basis([wall(0), wall(1), wall(3)]).unwrap();
    assert_eq!(v.determinant.roots(8).unwrap(), CircuitRoots3::Persistent);
    assert_eq!(
        values(&p.minor(&[wall(0), wall(3)], &[X, Y]).unwrap()),
        [-1.]
    );
    assert_eq!(
        values(&p.minor(&[wall(0), wall(1)], &[X, Offset]).unwrap()),
        [-1.]
    );
    assert!(values(&p.minor(&[wall(0), wall(1)], &[X, Y]).unwrap()).is_empty());
}

#[test]
fn invalid_minor_indices_scale_and_dyadic_clock_fail_cleanly() {
    let s = [site(1, [0.5; 3])];
    let t = path(Boundary3::Bounded, [1.; 3], &s, &[[0.; 3]], 0, [0.; 3]);
    for scale in [0., -1., f64::NAN, f64::INFINITY] {
        assert!(t.predicate_rows(scale).is_err());
    }
    let p = t.predicate_rows(1.).unwrap();
    assert_eq!(
        p.constraints().collect::<Vec<_>>(),
        (0..6).map(wall).collect::<Vec<_>>()
    );
    assert!(p.minor(&[], &[]).is_err());
    assert!(p.minor(&[wall(0)], &[X, Y]).is_err());
    assert!(p.minor(&[wall(0), wall(0)], &[X, Y]).is_err());
    assert!(p.minor(&[wall(0), wall(1)], &[X, X]).is_err());
    assert!(p.minor(&[wall(6)], &[X]).is_err());
    assert!(p.minor(&[other(s[0], [1, 0, 0])], &[X]).is_err());
    let v = p.minor(&[wall(0)], &[X]).unwrap();
    assert!(v.sign_at_dyadic(3, 1).is_err());
    assert!(v.sign_at_dyadic(0, 61).is_err());
    assert_eq!(v.sign_at_dyadic(1, 0).unwrap(), -1);
}
fn triangular_cloud(occluded: bool) -> (Vec<Generator3>, Vec<Vec3>) {
    let center = [0.5; 3];
    let r = 1. / 16.;
    let coords = [
        [1., 0., 0.],
        [-0.6, 0.8, 0.],
        [-0.6, -0.8, 0.],
        [0., 0., -1.],
        [-0.5, 0., 0.9375],
    ];
    let mut s: Vec<_> = coords
        .into_iter()
        .enumerate()
        .map(|(i, y)| site(i as u64, std::array::from_fn(|k| center[k] + r * y[k])))
        .collect();
    if occluded {
        s.push(site(91, [0.5, 0.5, 0.501]));
    }
    let mut w = vec![[0.; 3]; s.len()];
    w[4][0] = 1.5 * r;
    (s, w)
}

#[test]
fn triangular_contact_interval_is_certified_from_both_owner_charts() {
    let (s, w) = triangular_cloud(false);
    let k = |i: usize| other(s[i], [0; 3]);
    let sides = [k(0), k(1), k(2)];
    let d = path(Boundary3::Bounded, [1.; 3], &s, &w, 3, [0.; 3])
        .predicate_rows(1.)
        .unwrap();
    let e = path(Boundary3::Bounded, [1.; 3], &s, &w, 4, [0.; 3])
        .predicate_rows(1.)
        .unwrap();
    let dc = d.transient_triangle(k(4), sides, 48).unwrap();
    let ec = e.transient_triangle(k(3), sides, 48).unwrap();
    assert_eq!(dc.roots, ec.roots);
    assert_eq!(dc.guard_checks, 18);
    assert_eq!(ec.guard_checks, 18);
    assert_eq!(dc.determinant_sign, -ec.determinant_sign);
    for i in 0..2 {
        assert_eq!(
            dc.contact_polynomial
                .sign_at_root(&ec.contact_polynomial, i, 48)
                .unwrap(),
            0
        );
    }
    assert_eq!(
        dc.contact_polynomial.sign_at_dyadic(0, 0).unwrap(),
        -dc.determinant_sign
    );
    assert_eq!(
        dc.contact_polynomial.sign_at_dyadic(3, 3).unwrap(),
        dc.determinant_sign
    );
    let reversed = d.transient_triangle(k(4), [k(2), k(1), k(0)], 48).unwrap();
    assert_eq!(dc.roots, reversed.roots);
    assert_eq!(dc.determinant_sign, -reversed.determinant_sign);
}

#[test]
fn an_occluding_real_generator_invalidates_a_five_site_positive_history() {
    let (s, w) = triangular_cloud(true);
    let k = |i: usize| other(s[i], [0; 3]);
    let d = path(Boundary3::Bounded, [1.; 3], &s, &w, 3, [0.; 3])
        .predicate_rows(1.)
        .unwrap();
    assert!(matches!(
        d.transient_triangle(k(4), [k(0), k(1), k(2)], 40),
        Err(moving_mesh::three_d::GeometryError3::InvalidTopology(
            "another constraint touches or clips the candidate triangle"
        ))
    ));
}

#[test]
fn unbounded_side_intersection_static_and_duplicate_candidates_reject() {
    let (s, w) = triangular_cloud(false);
    let k = |i: usize| other(s[i], [0; 3]);
    let d = path(Boundary3::Bounded, [1.; 3], &s, &w, 3, [0.; 3])
        .predicate_rows(1.)
        .unwrap();
    assert!(
        d.transient_triangle(k(4), [wall(0), wall(1), k(2)], 32)
            .is_err()
    );
    assert!(d.transient_triangle(k(4), [k(0), k(0), k(2)], 32).is_err());
    assert!(d.transient_triangle(k(4), [k(0), k(1), k(2)], 0).is_err());
    let d = path(Boundary3::Bounded, [1.; 3], &s, &[[0.; 3]; 5], 3, [0.; 3])
        .predicate_rows(1.)
        .unwrap();
    assert!(d.transient_triangle(k(4), [k(0), k(1), k(2)], 32).is_err());
}
