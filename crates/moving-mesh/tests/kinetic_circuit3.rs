use galaxy_types::{CellId, EntityId};
use moving_mesh::three_d::{
    Generator3, GeometryError3, Image3, Vec3,
    kinetic::{CircuitRoots3, DyadicRoot3, circumsphere_events3},
};

fn sites(points: [Vec3; 5]) -> [Generator3; 5] {
    std::array::from_fn(|i| Generator3 {
        id: CellId::new(EntityId::new(9, i as u64 + 1)),
        position: points[i],
        winding: Image3::ZERO,
    })
}

fn clock(cloud: &[Generator3; 5], v: &[Vec3; 5], bits: u8) -> CircuitRoots3 {
    circumsphere_events3(cloud, v, [32.; 3], 1., bits).unwrap()
}

fn as_roots(c: CircuitRoots3) -> (u8, i8, Vec<DyadicRoot3>) {
    let CircuitRoots3::Isolated {
        degree,
        start_sign,
        roots,
        ..
    } = c
    else {
        panic!("expected a finite root list")
    };
    (degree, start_sign, roots)
}

fn sphere() -> [Generator3; 5] {
    // The first four points lie on the sphere of radius five, centered at (12,12,12).
    sites([
        [17., 12., 12.],
        [12., 17., 12.],
        [7., 12., 12.],
        [12., 12., 17.],
        [6., 4., 12.],
    ])
}

#[test]
fn enters_and_leaves_the_sphere_between_positive_endpoint_samples() {
    let c = sphere();
    let mut v = [[0.; 3]; 5];
    v[4] = [12., 16., 0.];
    let CircuitRoots3::Isolated {
        degree,
        roots,
        start_sign,
        end_sign,
        ..
    } = clock(&c, &v, 40)
    else {
        panic!("finite roots")
    };
    assert_eq!(degree, 2);
    assert_ne!(start_sign, 0);
    assert_eq!(start_sign, end_sign);
    let t = 1_u64 << 38;
    assert_eq!(
        roots,
        [
            DyadicRoot3 {
                lower: t,
                upper: t,
                multiplicity: 1
            },
            DyadicRoot3 {
                lower: 3 * t,
                upper: 3 * t,
                multiplicity: 1
            }
        ]
    );
}

#[test]
fn degree_five_moving_tetrahedron_has_the_registered_one_third_root() {
    // det = (1+s)(1+2s)(1+3s)(12s²-s-1)/2, with one non-dyadic root in (0,1).
    let c = sites([
        [0.; 3],
        [1., 0., 0.],
        [0., 1., 0.],
        [0., 0., 1.],
        [1., 0.5, 0.5],
    ]);
    let v = [
        [0.; 3],
        [1., 0., 0.],
        [0., 2., 0.],
        [0., 0., 3.],
        [3., 0., 0.],
    ];
    let (degree, sign, r) = as_roots(clock(&c, &v, 52));
    assert_eq!((degree, sign, r.len()), (5, -1, 1));
    let n = 1_u64 << 52;
    assert_eq!(
        r[0],
        DyadicRoot3 {
            lower: n / 3,
            upper: n / 3 + 1,
            multiplicity: 1
        }
    );
}

#[test]
fn tangency_and_persistent_cosphericity_have_distinct_results() {
    let mut c = sphere();
    c[4].position = [12., 7., 11.];
    let mut v = [[0.; 3]; 5];
    v[4] = [0., 0., 2.];
    let (_, _, r) = as_roots(clock(&c, &v, 16));
    assert_eq!(
        r,
        [DyadicRoot3 {
            lower: 32768,
            upper: 32768,
            multiplicity: 2
        }]
    );
    c[4].position[2] = 12.;
    assert_eq!(
        clock(&c, &[[8., -6., 1.]; 5], 16),
        CircuitRoots3::Persistent
    );
    c[4].position[2] = 10.;
    let (degree, sign, r) = as_roots(clock(&c, &[[8., -6., 1.]; 5], 16));
    assert_eq!(degree, 0);
    assert_ne!(sign, 0);
    assert!(r.is_empty());
}

#[test]
fn periodic_lifts_common_motion_and_row_orientation_preserve_root_times() {
    let mut c = sphere();
    let mut v = [[0.; 3]; 5];
    v[4] = [12., 16., 0.];
    let original = as_roots(clock(&c, &v, 48));
    // Changing just one lift and its representative by one full box restores the same point.
    c[4].position[0] += 32.;
    c[4].winding.0[0] = -1;
    for (s, w) in c.iter_mut().zip(&mut v) {
        s.winding.0[0] += i64::MAX - 2;
        s.winding.0[1] = i64::MIN;
        w[0] += 4.;
        w[1] -= 7.;
    }
    let translated = as_roots(clock(&c, &v, 48));
    assert_eq!(translated, original);
    c.swap(1, 3);
    v.swap(1, 3);
    let reversed = as_roots(clock(&c, &v, 48));
    assert_eq!(reversed.0, original.0);
    assert_eq!(reversed.1, -original.1);
    assert_eq!(reversed.2, original.2);
}

#[test]
fn invalid_path_duplicate_site_and_clock_fail_before_a_root_verdict() {
    let c = sphere();
    let v = [[0.; 3]; 5];
    for bits in [0, 61] {
        assert!(matches!(
            circumsphere_events3(&c, &v, [32.; 3], 1., bits),
            Err(GeometryError3::ResourceLimit(_))
        ));
    }
    assert!(matches!(
        circumsphere_events3(&c, &v, [0.; 3], 1., 16),
        Err(GeometryError3::InvalidDomain)
    ));
    assert!(circumsphere_events3(&c, &v, [32.; 3], f64::NAN, 16).is_err());
    let mut duplicate = c;
    duplicate[4] = c[3];
    assert!(matches!(
        circumsphere_events3(&duplicate, &v, [32.; 3], 1., 16),
        Err(GeometryError3::DuplicateId { .. })
    ));
    duplicate[4].winding.0[0] = 1;
    let mut bad = v;
    bad[4][0] = 1.;
    assert!(matches!(
        circumsphere_events3(&duplicate, &bad, [32.; 3], 1., 16),
        Err(GeometryError3::InvalidTopology(_))
    ));
    bad[2][1] = f64::INFINITY;
    assert!(matches!(
        circumsphere_events3(&c, &bad, [32.; 3], 1., 16),
        Err(GeometryError3::NonFiniteGenerator { .. })
    ));
}
