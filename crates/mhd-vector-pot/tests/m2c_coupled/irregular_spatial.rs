use super::{domain, init, model};
use mhd_vector_pot::moving3::PeriodicMhd3;
use moving_mesh::three_d::{fit::SampleKey3, *};
use std::collections::BTreeMap;
use std::num::NonZeroUsize;

fn jitter(n: usize) -> Vec<Generator3> {
    let mut state = 20261122_u64;
    (0..n.pow(3))
        .map(|i| {
            let position = [i % n, i / n % n, i / (n * n)].map(|k| {
                state ^= state << 13;
                state ^= state >> 7;
                state ^= state << 17;
                let fraction = (state >> 32) as f64 / 4_294_967_296.;
                (k as f64 + 0.35 + 0.3 * fraction) / n as f64
            });
            Generator3 {
                id: SampleKey3::from_words(9, i as u64, Image3::ZERO).owner,
                position,
                winding: Image3::ZERO,
            }
        })
        .collect()
}

fn close(left: f64, right: f64) {
    assert!(
        (left - right).abs() <= 2e-12 * (1. + left.abs().max(right.abs())),
        "{left} vs {right}"
    );
}

fn compare(reference: &SupportedGeometry3, indexed: &SupportedGeometry3) {
    let (a, b) = (reference.geometry(), indexed.geometry());
    assert_eq!(a.cells().len(), b.cells().len());
    assert_eq!(a.faces().len(), b.faces().len());
    for (l, r) in a.cells().iter().zip(b.cells()) {
        assert_eq!(l.generator, r.generator);
        assert_eq!(l.incidences.len(), r.incidences.len());
        close(l.volume, r.volume);
        close(l.surface_area, r.surface_area);
        close(l.bounding_radius, r.bounding_radius);
        close(
            l.minimum_generator_face_distance,
            r.minimum_generator_face_distance,
        );
        for (x, y) in l.centroid_offset.into_iter().zip(r.centroid_offset) {
            close(x, y);
        }
        for (x, y) in l
            .central_second_moment()
            .unwrap()
            .iter()
            .flatten()
            .zip(r.central_second_moment().unwrap().iter().flatten())
        {
            close(*x, *y);
        }
        for (x, y) in l.incidences.iter().zip(&r.incidences) {
            assert_eq!(
                (x.face, x.sign, x.neighbour, x.chart_translation),
                (y.face, y.sign, y.neighbour, y.chart_translation)
            );
        }
    }
    let velocity: BTreeMap<_, _> = a
        .cells()
        .iter()
        .map(|c| (c.generator.id, [0.25, -0.125, 0.375]))
        .collect();
    let ra = PrescribedPolygonRates3::build(reference, &velocity).unwrap();
    let rb = PrescribedPolygonRates3::build(indexed, &velocity).unwrap();
    for (i, (l, r)) in a.faces().iter().zip(b.faces()).enumerate() {
        assert_eq!(
            (l.key, l.left, l.right, l.right_wrapped_image),
            (r.key, r.left, r.right, r.right_wrapped_image)
        );
        close(l.area, r.area);
        close(l.plane_distance, r.plane_distance);
        for (x, y) in l
            .normal
            .into_iter()
            .chain(l.centroid_offset)
            .zip(r.normal.into_iter().chain(r.centroid_offset))
        {
            close(x, y);
        }
        for (x, y) in l
            .covariance()
            .unwrap()
            .iter()
            .flatten()
            .zip(r.covariance().unwrap().iter().flatten())
        {
            close(*x, *y);
        }
        assert_eq!(l.polygon.len(), r.polygon.len());
        let (fa, fb) = (a.face_ref(i).unwrap(), b.face_ref(i).unwrap());
        let (sa, sb) = (
            reference.vertex_supports(fa).unwrap(),
            indexed.vertex_supports(fb).unwrap(),
        );
        let first = sb.iter().position(|v| v == &sa[0]).unwrap();
        for (j, (vertex, planes)) in l.polygon.iter().zip(sa).enumerate() {
            let k = (first + j) % r.polygon.len();
            assert_eq!(planes, &sb[k]);
            for (x, y) in vertex.iter().zip(r.polygon[k]) {
                close(*x, y);
            }
        }
        let (x, y) = (ra.face(fa).unwrap(), rb.face(fb).unwrap());
        for (s, t) in x
            .centroid_velocity
            .into_iter()
            .chain(x.area_vector_rate)
            .zip(y.centroid_velocity.into_iter().chain(y.area_vector_rate))
        {
            close(s, t);
        }
    }
}

#[test]
fn jittered_mesh_matches_all_pairs_polygons_supports_and_rates() {
    let sites = jitter(3);
    let a = HalfSpaceOracle3::build_supported_periodic(domain(), &sites).unwrap();
    let b = HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &sites).unwrap();
    compare(&a, &b);
}

#[test]
fn periodic_self_images_and_equidistant_diagonals_are_retained() {
    let sites = jitter(1);
    let a = HalfSpaceOracle3::build_supported_periodic(domain(), &sites).unwrap();
    let b = HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &sites).unwrap();
    compare(&a, &b);
    let mesh = b.geometry();
    assert_eq!(mesh.faces().len(), 3);
    for i in 0..mesh.faces().len() {
        assert!(
            b.vertex_supports(mesh.face_ref(i).unwrap())
                .unwrap()
                .iter()
                .all(|p| p.len() == 7)
        );
    }
}

#[test]
fn rectangular_domain_crossings_and_input_order_preserve_oriented_faces() {
    let mut sites = jitter(3);
    let d = Domain3 {
        anchor: [-1., 2., -0.75],
        width: [2., 0.5, 1.5],
        boundary: Boundary3::Periodic,
    };
    for s in &mut sites {
        for (k, p) in s.position.iter_mut().enumerate() {
            let translated = *p + [0.2, 0.65, 0.35][k];
            s.winding.0[k] = translated.floor() as i64;
            *p = d.anchor[k] + d.width[k] * translated.fract();
        }
    }
    let a = HalfSpaceOracle3::build_supported_periodic(d, &sites).unwrap();
    sites.reverse();
    let b = HalfSpaceOracle3::build_supported_indexed_periodic(d, &sites).unwrap();
    compare(&a, &b);
}

#[test]
fn empty_fine_bins_coarsen_for_a_clustered_mesh() {
    let mut sites = jitter(3);
    for (i, s) in sites.iter_mut().enumerate() {
        if i != 0 {
            s.position = s.position.map(|x| 0.22 + 0.55 * x);
        }
        s.position[2] *= 0.6;
    }
    let a = HalfSpaceOracle3::build_supported_periodic(domain(), &sites).unwrap();
    let b = HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &sites).unwrap();
    compare(&a, &b);
}

#[test]
fn one_and_two_threads_agree_after_input_reversal() {
    let mut sites = jitter(3);
    let a = moving_mesh::parallel::with_team(NonZeroUsize::MIN, || {
        HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &sites)
    })
    .unwrap()
    .unwrap();
    sites.reverse();
    let b = moving_mesh::parallel::with_team(NonZeroUsize::new(2).unwrap(), || {
        HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &sites)
    })
    .unwrap()
    .unwrap();
    compare(&a, &b);
    assert_eq!(
        a.geometry().quality().predicate_operations,
        b.geometry().quality().predicate_operations
    );
    assert_eq!(
        a.geometry().quality().clipping_planes,
        b.geometry().quality().clipping_planes
    );
}

#[test]
fn invalid_domain_and_coincident_generators_are_rejected() {
    let mut s = jitter(2);
    let bounded = Domain3 {
        boundary: Boundary3::Bounded,
        ..domain()
    };
    assert!(matches!(
        HalfSpaceOracle3::build_supported_indexed_periodic(bounded, &s),
        Err(GeometryError3::InvalidDomain)
    ));
    s[1].position = s[0].position;
    assert!(matches!(
        HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &s),
        Err(GeometryError3::CoincidentGenerators { .. })
    ));
}

#[test]
fn irregular_solver_initialization_above_the_all_pairs_limit_obeys_the_profile() {
    let s = jitter(9);
    assert!(matches!(
        HalfSpaceOracle3::build_supported_periodic(domain(), &s),
        Err(GeometryError3::TooManyGenerators {
            count: 729,
            limit: 512
        })
    ));
    let velocity = s.iter().map(|p| (p.id, [0.; 3])).collect();
    let state = PeriodicMhd3::new(domain(), &s, velocity, model(), init);
    if HalfSpaceOracle3::MAX_INDEXED_GENERATORS == 512 {
        assert!(state.is_err());
        assert!(matches!(
            HalfSpaceOracle3::build_supported_indexed_periodic(domain(), &s),
            Err(GeometryError3::TooManyGenerators {
                count: 729,
                limit: 512
            })
        ));
        return;
    }
    let state = state.unwrap();
    assert_eq!(state.geometry().cells().len(), 729);
    assert!(state.geometry().faces().len() > 3 * 729);
    assert!(state.geometry().quality().relative_volume_closure < 1e-12);
    for field in state.field() {
        for (&b, expected) in field.iter().zip(model().mean_field) {
            close(b, expected);
        }
    }
}
