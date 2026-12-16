//! F5–F9 on the literal 27-generator map, with direct endpoint rebuilds.
use mhd_vector_pot::operators3::{
    CubicFaceMoments3, MovingCubicFaceCurl3, MovingSharedFaceCurl3, SharedFaceCurl3,
    periodic_metric_cubic_curl,
};
use moving_mesh::three_d::{
    fit::{CUBIC_TERMS3, FitError3, FitOrder3, SampleKey3},
    operator_mesh::{CellId, MetricRadius3, OperatorMesh3},
    *,
};
use std::collections::BTreeMap;
fn id(i: usize) -> CellId {
    SampleKey3::from_words(0x49, i as u64, Image3::ZERO).owner
}
fn jitter() -> Vec<Vec3> {
    include_str!("fixtures/m2c_shared_jitter.bits")
        .lines()
        .map(|line| {
            let v: Vec<_> = line
                .split_whitespace()
                .map(|word| f64::from_bits(u64::from_str_radix(word, 16).unwrap()))
                .collect();
            v.try_into().unwrap()
        })
        .collect()
}
fn velocity(i: usize) -> Vec3 {
    [
        ((7 * i + 3) % 13) as f64 - 6.,
        ((5 * i + 1) % 11) as f64 - 5.,
        ((3 * i + 2) % 17) as f64 - 8.,
    ]
    .map(|v| v / 128.)
}
fn sample(i: usize) -> Vec3 {
    [
        ((13 * i * i + 3 * i + 7) % 31) as f64 - 15.,
        ((5 * i * i + 17 * i + 3) % 37) as f64 - 18.,
        ((7 * i * i + 11 * i + 5) % 41) as f64 - 20.,
    ]
    .map(|v| v / 16.)
}
fn geometry(sites: &[Vec3], t: f64) -> SupportedGeometry3 {
    let generators: Vec<_> = sites
        .iter()
        .enumerate()
        .map(|(i, p)| Generator3 {
            id: id(i),
            position: std::array::from_fn(|k| p[k] + t * velocity(i)[k]),
            winding: Image3::ZERO,
        })
        .collect();
    HalfSpaceOracle3::build_supported_periodic(
        Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        },
        &generators,
    )
    .unwrap()
}
fn velocities(n: usize) -> BTreeMap<CellId, Vec3> {
    (0..n).map(|i| (id(i), velocity(i))).collect()
}
fn shape_branch(s: &SupportedGeometry3) -> Vec<(FaceKey3, Vec<Vec<VertexPlane3>>)> {
    let g = s.geometry();
    g.faces()
        .iter()
        .enumerate()
        .map(|(i, f)| {
            let mut active = s.vertex_supports(g.face_ref(i).unwrap()).unwrap().to_vec();
            for v in &mut active {
                v.sort();
            }
            active.sort();
            (f.key, active)
        })
        .collect()
}
fn fit_branch(s: &SupportedGeometry3) -> Vec<(usize, Vec<SampleKey3>)> {
    let m = OperatorMesh3::from_validated(s.geometry()).unwrap();
    (0..m.cells().len())
        .map(|i| {
            let fit = m.fit(i, FitOrder3::Quadratic).unwrap();
            (
                usize::from(fit.rings),
                fit.fit.samples().iter().map(|s| s.key).collect(),
            )
        })
        .collect()
}
fn reference_face(g: &ValidatedGeometry3, j: usize) -> [Vec3; 5] {
    let f = &g.faces()[j];
    let p = g.cells()[f.left as usize].generator.position;
    [
        f.normal.map(|v| v * f.area),
        std::array::from_fn(|k| p[k] + f.centroid_offset[k]),
        f.covariance().unwrap()[0],
        f.covariance().unwrap()[1],
        f.covariance().unwrap()[2],
    ]
}
fn normalized_difference(h: f64, minus: &[Vec3], plus: &[Vec3], rate: &[Vec3]) -> (f64, f64) {
    let mut error = 0.0_f64;
    let mut peak = 1.0_f64;
    let mut ulp_floor = 0.0_f64;
    for ((m, p), r) in minus
        .iter()
        .flatten()
        .zip(plus.iter().flatten())
        .zip(rate.iter().flatten())
    {
        error = error.max(((p - m) / (2. * h) - r).abs());
        peak = peak.max(r.abs());
        let spacing = |x: f64| {
            let v = x.abs();
            f64::from_bits(v.to_bits() + 1) - v
        };
        ulp_floor = ulp_floor.max((spacing(*m) + spacing(*p)) / (2. * h));
    }
    (error / peak, ulp_floor / peak)
}
// A transported, smooth periodic point sample in the laboratory frame.
fn transported(g: &ValidatedGeometry3, rates: Option<&MotionRates3>) -> (Vec<Vec3>, Vec<Vec3>) {
    let tau = std::f64::consts::TAU;
    g.cells()
        .iter()
        .enumerate()
        .map(|(i, c)| {
            let x: Vec3 =
                std::array::from_fn(|k| tau * (c.generator.position[k] + c.centroid_offset[k]));
            let v = rates
                .map(|r| r.cell(g.cell_ref(i).unwrap()).unwrap().centroid_velocity)
                .unwrap_or([0.; 3]);
            let a = std::array::from_fn(|k| x[(k + 1) % 3].sin() * x[(k + 2) % 3].cos());
            let da = std::array::from_fn(|k| {
                let j = (k + 1) % 3;
                let l = (k + 2) % 3;
                tau * (x[j].cos() * x[l].cos() * v[j] - x[j].sin() * x[l].sin() * v[l])
            });
            (a, da)
        })
        .unzip()
}
fn observation(label: &str, h: f64, lo: &[Vec3], hi: &[Vec3], rate: &[Vec3]) -> (f64, f64) {
    for (i, ((m, p), r)) in lo.iter().zip(hi).zip(rate).enumerate() {
        for k in 0..3 {
            println!(
                "ENDPOINT {label} {i} {k} {:.17e} {:.17e} {:.17e}",
                m[k], p[k], r[k]
            );
        }
    }
    normalized_difference(h, lo, hi, rate)
}
fn central(power: i32) {
    let h = 2.0_f64.powi(-power);
    let sites = jitter();
    let s = geometry(&sites, 0.);
    let lo = geometry(&sites, -h);
    let hi = geometry(&sites, h);
    let base = shape_branch(&s);
    let fits = fit_branch(&s);
    let branches = [shape_branch(&lo), base, shape_branch(&hi)];
    let stencils = [fit_branch(&lo), fits, fit_branch(&hi)];
    for (side, (faces, cells)) in branches.iter().zip(&stencils).enumerate() {
        for (i, (key, vertices)) in faces.iter().enumerate() {
            println!("FACE {side} {i} {key:?} {vertices:?}");
        }
        for (i, (ring, ring_samples)) in cells.iter().enumerate() {
            println!("STENCIL {side} {i} {ring} {ring_samples:?}");
        }
    }
    if branches[1] != branches[0]
        || branches[1] != branches[2]
        || stencils[1] != stencils[0]
        || stencils[1] != stencils[2]
    {
        println!("BRANCH {power} switched");
        return;
    }
    println!("BRANCH {power} matched");
    let m = PrescribedPolygonRates3::build(&s, &velocities(sites.len())).unwrap();
    let native = MovingSharedFaceCurl3::assemble(&s, &m).unwrap();
    let a: Vec<_> = (0..sites.len()).map(sample).collect();
    let minus = SharedFaceCurl3::from_validated(lo.geometry()).unwrap();
    let plus = SharedFaceCurl3::from_validated(hi.geometry()).unwrap();
    let q = native.apply(&s, &m, &a).unwrap();
    let low = minus.apply(&a).unwrap();
    let high = plus.apply(&a).unwrap();
    let mut groups = vec![("field", observation("field", h, &low, &high, &q))];
    let (potential, dadt) = transported(s.geometry(), Some(m.cells_and_faces()));
    let fixed = native.apply(&s, &m, &potential).unwrap();
    let transported_part = native.field().apply(&dadt).unwrap();
    let total: Vec<Vec3> = fixed
        .iter()
        .zip(&transported_part)
        .map(|(x, y)| std::array::from_fn(|k| x[k] + y[k]))
        .collect();
    let moved_low = minus.apply(&transported(lo.geometry(), None).0).unwrap();
    let moved_high = plus.apply(&transported(hi.geometry(), None).0).unwrap();
    groups.push((
        "transported",
        observation("transported", h, &moved_low, &moved_high, &total),
    ));
    let sensitivity = transported_part
        .iter()
        .flatten()
        .copied()
        .map(f64::abs)
        .fold(0., f64::max);
    println!("TRANSPORT {sensitivity:.17e}");
    assert!(sensitivity > 1e-3);
    let mut endpoint_low = [const { Vec::new() }; 5];
    let mut endpoint_high = [const { Vec::new() }; 5];
    let mut prediction = [const { Vec::new() }; 5];
    let mut min_det = 1.0_f64;
    for j in 0..s.geometry().faces().len() {
        let handle = s.geometry().face_ref(j).unwrap();
        let d = m.face(handle).unwrap();
        min_det = min_det.min(d.minimum_normalized_vertex_determinant.unwrap());
        let l = reference_face(lo.geometry(), j);
        let r = reference_face(hi.geometry(), j);
        let rate = [
            d.area_vector_rate,
            d.centroid_velocity,
            d.covariance_rate[0],
            d.covariance_rate[1],
            d.covariance_rate[2],
        ];
        for k in 0..5 {
            endpoint_low[k].push(l[k]);
            endpoint_high[k].push(r[k]);
            prediction[k].push(rate[k]);
        }
    }
    for (k, label) in ["area", "center", "cov0", "cov1", "cov2"]
        .into_iter()
        .enumerate()
    {
        groups.push((
            label,
            observation(
                label,
                h,
                &endpoint_low[k],
                &endpoint_high[k],
                &prediction[k],
            ),
        ));
    }
    println!("QUALITY {min_det:.17e}");
    let largest = groups.iter().map(|s| s.1.0).fold(0., f64::max);
    for (label, (err, ulp)) in groups {
        println!("DIFF {power} {label} {err:.17e} {ulp:.17e}");
        assert!(err.is_finite() && ulp.is_finite());
    }
    if power == 13 {
        assert!(largest <= 1e-7, "finest scaled error {largest:.17e}");
    }
}
macro_rules! halves {($($name:ident:$p:literal),+) => {$(#[test] fn $name(){central($p);})+};}
halves!(h128:7,h256:8,h512:9,h1024:10,h2048:11,h4096:12,h8192:13);

#[test]
fn periodic_mean_adjoint_and_constants() {
    let sites = jitter();
    let n = sites.len();
    let s = geometry(&sites, 0.);
    let g = s.geometry();
    let m = PrescribedPolygonRates3::build(&s, &velocities(n)).unwrap();
    let tangent = MovingSharedFaceCurl3::assemble(&s, &m).unwrap();
    let a: Vec<_> = (0..n).map(sample).collect();
    let y: Vec<_> = (0..n).map(|i| sample((i + 3) % n)).collect();
    let b = tangent.field().apply(&a).unwrap();
    let bd = tangent.apply(&s, &m, &a).unwrap();
    let ct = tangent.transpose(&s, &m, &y).unwrap();
    let bilinear = |a: &[Vec3], b: &[Vec3]| {
        a.iter()
            .flatten()
            .zip(b.iter().flatten())
            .map(|(x, y)| x * y)
            .sum::<f64>()
    };
    let l = bilinear(&y, &bd);
    let r = bilinear(&ct, &a);
    let adj = (l - r).abs() / l.abs().max(r.abs()).max(1.);
    let zero = tangent
        .apply(&s, &m, &vec![[2., -3., 5.]; n])
        .unwrap()
        .iter()
        .flatten()
        .copied()
        .map(f64::abs)
        .fold(0., f64::max);
    let mut budget = [0.; 3];
    for (i, c) in g.cells().iter().enumerate() {
        let v = m
            .cells_and_faces()
            .cell(g.cell_ref(i).unwrap())
            .unwrap()
            .volume_rate;
        for (k, d) in budget.iter_mut().enumerate() {
            *d += v * b[i][k] + c.volume * bd[i][k];
        }
    }
    let flux = budget.into_iter().map(f64::abs).fold(0., f64::max);
    println!("IDENTITIES {adj:.17e} {zero:.17e} {flux:.17e}");
    assert!(adj <= 1e-12 && zero <= 1e-12 && flux <= 1e-12);
    let other = geometry(&sites, 0.);
    assert!(tangent.apply(&other, &m, &a).is_err());
}
#[test]
fn rigid_self_faces_and_degenerate_nonrigid_vertex() {
    let s = geometry(&[[0.5; 3]], 0.);
    let velocity = [0.25, -0.5, 1.];
    let w = [(id(0), velocity)].into_iter().collect();
    let m = PrescribedPolygonRates3::build(&s, &w).unwrap();
    for j in 0..s.geometry().faces().len() {
        let f = m.face(s.geometry().face_ref(j).unwrap()).unwrap();
        assert_eq!(f.centroid_velocity, velocity);
        assert_eq!(f.area_vector_rate, [0.; 3]);
        assert_eq!(f.covariance_rate, [[0.; 3]; 3]);
    }
    let native = MovingSharedFaceCurl3::assemble(&s, &m).unwrap();
    assert_eq!(native.apply(&s, &m, &[sample(0)]).unwrap(), [[0.; 3]]);
    let cube: Vec<_> = (0..8)
        .map(|i| std::array::from_fn(|k| if (i >> k) & 1 == 0 { 0.25 } else { 0.75 }))
        .collect();
    let cubic = geometry(&cube, 0.);
    assert!(matches!(
        PrescribedPolygonRates3::build(&cubic, &velocities(8)),
        Err(GeometryError3::InvalidTopology(
            "non-simple moving periodic vertex"
        ))
    ));
}

#[test]
fn metric_curl_from_imported_face_moments_matches_native_metric_geometry() {
    let source = geometry(&jitter(), 0.);
    let geometry = source.geometry();
    let mesh = OperatorMesh3::from_validated(geometry).unwrap();
    let covariance: Vec<_> = geometry
        .faces()
        .iter()
        .map(|f| f.covariance().unwrap())
        .collect();
    let imported =
        SharedFaceCurl3::from_metrics_with_metric_support(mesh.clone(), covariance.clone())
            .unwrap();
    let native = SharedFaceCurl3::from_validated_metric(geometry).unwrap();
    let rings = SharedFaceCurl3::from_metrics(mesh, covariance).unwrap();
    let values: Vec<_> = (0..geometry.cells().len()).map(sample).collect();
    let metric_field = imported.apply(&values).unwrap();
    assert_eq!(metric_field, native.apply(&values).unwrap());
    assert_ne!(metric_field, rings.apply(&values).unwrap());
    for direction in 0..3 {
        let volume_mean: f64 = geometry
            .cells()
            .iter()
            .zip(&metric_field)
            .map(|(cell, b)| cell.volume * b[direction])
            .sum();
        assert!(volume_mean.abs() < 1e-12);
    }
}

#[test]
fn compact_metric_shared_curl_preserves_the_periodic_mean_and_constant_potential() {
    let source = geometry(&jitter(), 0.);
    let geometry = source.geometry();
    let mesh = OperatorMesh3::from_validated(geometry).unwrap();
    let covariance = geometry
        .faces()
        .iter()
        .map(|f| f.covariance().unwrap())
        .collect();
    let compact = SharedFaceCurl3::from_metrics_with_metric_radius(
        mesh,
        covariance,
        MetricRadius3::TwoAndAHalfWidths,
    )
    .unwrap();
    let standard = SharedFaceCurl3::from_validated_metric(geometry).unwrap();
    let values: Vec<_> = (0..geometry.cells().len()).map(sample).collect();
    let field = compact.apply(&values).unwrap();
    assert_ne!(field, standard.apply(&values).unwrap());
    for direction in 0..3 {
        let mean: f64 = geometry
            .cells()
            .iter()
            .zip(&field)
            .map(|(cell, b)| cell.volume * b[direction])
            .sum();
        assert!(mean.abs() < 1e-12);
    }
    let constant = vec![[2., -0.5, 1.]; field.len()];
    let error = compact
        .apply(&constant)
        .unwrap()
        .into_iter()
        .flatten()
        .map(f64::abs)
        .fold(0., f64::max);
    assert!(error < 1e-12);
}

// Integrate independently in an anchored triangle chart and shift the
// explicit monomial integrals to the face centroid.
fn reference_third(face: &SharedFace3) -> [f64; 10] {
    let displacement = |a: Vec3, b: Vec3| -> Vec3 { std::array::from_fn(|k| a[k] - b[k]) };
    let p = face.polygon[0];
    let d = displacement(p, face.centroid_offset);
    let mut result = [0.; 10];
    for edge in face.polygon[1..].windows(2) {
        let u = displacement(edge[0], p);
        let v = displacement(edge[1], p);
        let cross = [
            u[1] * v[2] - u[2] * v[1],
            u[2] * v[0] - u[0] * v[2],
            u[0] * v[1] - u[1] * v[0],
        ];
        let area = 0.5
            * cross
                .into_iter()
                .zip(face.normal)
                .map(|(x, n)| x * n)
                .sum::<f64>();
        assert!(area > 0.);
        let z: Vec3 = std::array::from_fn(|k| u[k] + v[k]);
        let second = |i: usize, j: usize| (u[i] * u[j] + v[i] * v[j] + z[i] * z[j]) / 12.;
        for (sum, [i, j, k]) in result.iter_mut().zip(CUBIC_TERMS3) {
            let third =
                (2. * u[i] * u[j] * u[k] + 2. * v[i] * v[j] * v[k] + z[i] * z[j] * z[k]) / 30.;
            let mixed = d[i] * second(j, k) + d[j] * second(i, k) + d[k] * second(i, j);
            let linear = (d[i] * d[j] * z[k] + d[i] * d[k] * z[j] + d[j] * d[k] * z[i]) / 3.;
            *sum += (area / face.area) * (d[i] * d[j] * d[k] + linear + mixed + third);
        }
    }
    result
}

const CUBIC_HALVES: [f64; 5] = [1. / 512., 1. / 1024., 1. / 2048., 1. / 4096., 1. / 8192.];
const CUBIC_RADIUS: MetricRadius3 = MetricRadius3::TwoAndAHalfWidths;

#[test]
fn cubic_polygon_rate_matches_independent_third_moments() {
    let sites = jitter();
    let center = geometry(&sites, 0.);
    let base = center.geometry();
    let supports = shape_branch(&center);
    let motion = PrescribedCubicPolygonRates3::build(&center, &velocities(sites.len())).unwrap();
    let mut predicted = Vec::new();
    let mut nonzero: f64 = 0.;
    let mut static_error: f64 = 0.;
    for (i, face) in base.faces().iter().enumerate() {
        let rate = motion.face(base.face_ref(i).unwrap()).unwrap();
        let static_moments = CubicFaceMoments3::from_face(face).unwrap();
        assert_eq!(static_moments.third, rate.third);
        for (actual, expected) in rate.third.into_iter().zip(reference_third(face)) {
            static_error = static_error.max((actual - expected).abs());
        }
        nonzero = nonzero.max(rate.third_rate.into_iter().map(f64::abs).fold(0., f64::max));
        predicted.push(rate.third_rate);
    }
    println!("CUBIC_FACE_MOMENTS {:.17e} {:.17e}", static_error, nonzero);
    assert!(static_error <= 1e-12 && nonzero > 1e-6);
    let rebuild = |t| {
        let endpoint = geometry(&sites, t);
        assert_eq!(shape_branch(&endpoint), supports);
        endpoint
            .geometry()
            .faces()
            .iter()
            .map(reference_third)
            .collect::<Vec<_>>()
    };
    let errors = CUBIC_HALVES.map(|h| {
        let lo = rebuild(-h);
        let hi = rebuild(h);
        let error = lo
            .iter()
            .flatten()
            .zip(hi.iter().flatten())
            .zip(predicted.iter().flatten())
            .map(|((l, r), p)| ((r - l) / (2. * h) - p).abs())
            .fold(0., f64::max);
        println!("CUBIC_FACE_RATE {:.17e} {:.17e}", h, error);
        error
    });
    assert!(
        errors[4] <= 1e-7 && errors.windows(2).all(|p| p[0] > 3. * p[1]),
        "{errors:?}"
    );
}

fn independent_cubic_field(geometry: &ValidatedGeometry3, a: &[Vec3]) -> Vec<Vec3> {
    let mesh = OperatorMesh3::from_validated(geometry).unwrap();
    let moments = geometry
        .faces()
        .iter()
        .map(|f| CubicFaceMoments3 {
            covariance: f.covariance().unwrap(),
            third: reference_third(f),
        })
        .collect::<Vec<_>>();
    periodic_metric_cubic_curl(&mesh, &moments, a, CUBIC_RADIUS).unwrap()
}

#[test]
fn cubic_stokes_rate_matches_rebuilt_endpoints() {
    let sites = jitter();
    let center = geometry(&sites, 0.);
    let shape = shape_branch(&center);
    let g = center.geometry();
    let motion = PrescribedCubicPolygonRates3::build(&center, &velocities(sites.len())).unwrap();
    let operator = MovingCubicFaceCurl3::assemble(&center, &motion, CUBIC_RADIUS).unwrap();
    let fixed = (0..sites.len()).map(sample).collect::<Vec<_>>();
    let at_center = operator.apply(&center, &motion, &fixed).unwrap();
    let static_error = independent_cubic_field(g, &fixed)
        .iter()
        .flatten()
        .zip(at_center.field.iter().flatten())
        .map(|(a, b)| (a - b).abs())
        .fold(0., f64::max);
    println!("CUBIC_STOKES_FIELD {:.17e}", static_error);
    assert!(static_error <= 1e-12);
    let (a, adot) = transported(g, Some(motion.polygon().cells_and_faces()));
    let derivative = operator
        .apply(&center, &motion, &a)
        .unwrap()
        .fixed_sample_rate;
    let sampling = operator.apply(&center, &motion, &adot).unwrap().field;
    let transported_rate = derivative
        .iter()
        .zip(&sampling)
        .map(|(a, b)| std::array::from_fn(|k| a[k] + b[k]))
        .collect::<Vec<Vec3>>();
    let rebuild = |t| {
        let endpoint = geometry(&sites, t);
        assert_eq!(shape_branch(&endpoint), shape);
        let g = endpoint.geometry();
        let (a, _) = transported(g, None);
        (
            independent_cubic_field(g, &fixed),
            independent_cubic_field(g, &a),
        )
    };
    let differences = CUBIC_HALVES.map(|h| {
        let (fl, al) = rebuild(-h);
        let (fr, ar) = rebuild(h);
        let fixed = normalized_difference(h, &fl, &fr, &at_center.fixed_sample_rate);
        let moving = normalized_difference(h, &al, &ar, &transported_rate);
        println!(
            "CUBIC_STOKES_RATE {:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
            h, fixed.0, fixed.1, moving.0, moving.1
        );
        [fixed, moving]
    });
    for i in [0, 1] {
        assert!(differences[4][i].0 <= 1e-7, "{differences:?}");
        assert!(
            differences
                .windows(2)
                .all(|p| p[1][i].0 <= (p[0][i].0 / 3.).max(32. * p[1][i].1)),
            "{differences:?}"
        );
    }
}

#[test]
fn cubic_stokes_preserves_mean_adjoint_and_epoch() {
    let sites = jitter();
    let n = sites.len();
    let center = geometry(&sites, 0.);
    let g = center.geometry();
    let motion = PrescribedCubicPolygonRates3::build(&center, &velocities(n)).unwrap();
    let operator = MovingCubicFaceCurl3::assemble(&center, &motion, CUBIC_RADIUS).unwrap();
    let a: Vec<_> = (0..n).map(sample).collect();
    let y: Vec<_> = (0..n).map(|i| sample((i + 3) % n)).collect();
    let zeros = vec![[0.; 3]; n];
    let evaluation = operator.apply(&center, &motion, &a).unwrap();
    let constant = operator
        .apply(&center, &motion, &vec![[2., -3., 5.]; n])
        .unwrap();
    let constant_error = constant
        .field
        .iter()
        .chain(&constant.fixed_sample_rate)
        .flatten()
        .map(|x| x.abs())
        .fold(0., f64::max);
    let dot = |a: &[Vec3], b: &[Vec3]| -> f64 {
        a.iter()
            .flatten()
            .zip(b.iter().flatten())
            .map(|(x, y)| x * y)
            .sum()
    };
    let mut adjoints = [0.; 2];
    for (error, (value, by, dy)) in adjoints.iter_mut().zip([
        (&evaluation.field, &y, &zeros),
        (&evaluation.fixed_sample_rate, &zeros, &y),
    ]) {
        let t = operator.transpose(&center, &motion, by, dy).unwrap();
        assert_eq!(t.len(), n);
        let left = dot(value, &y);
        let right = dot(&a, &t);
        *error = (left - right).abs() / left.abs().max(right.abs()).max(1.);
    }
    let mut average = [0.; 3];
    let mut derivative = [0.; 3];
    for (i, cell) in g.cells().iter().enumerate() {
        let rate = motion
            .polygon()
            .cells_and_faces()
            .cell(g.cell_ref(i).unwrap())
            .unwrap();
        for k in 0..3 {
            average[k] += cell.volume * evaluation.field[i][k];
            derivative[k] += cell.volume * evaluation.fixed_sample_rate[i][k]
                + rate.volume_rate * evaluation.field[i][k];
        }
    }
    let conservation = average
        .into_iter()
        .chain(derivative)
        .map(f64::abs)
        .fold(0., f64::max);
    println!(
        "CUBIC_IDENTITIES {:.17e} {:.17e} {:.17e} {:.17e}",
        adjoints[0], adjoints[1], conservation, constant_error
    );
    assert!(
        adjoints
            .into_iter()
            .chain([conservation, constant_error])
            .all(|x| x <= 1e-12)
    );
    let parallel = moving_mesh::parallel::with_threads(2, || operator.apply(&center, &motion, &a))
        .unwrap()
        .unwrap();
    assert_eq!(parallel.field, evaluation.field);
    assert_eq!(parallel.fixed_sample_rate, evaluation.fixed_sample_rate);
    let other = geometry(&sites, 0.);
    assert!(matches!(
        operator.apply(&other, &motion, &a),
        Err(FitError3::MotionMismatch)
    ));
    let reversed = velocities(n)
        .into_iter()
        .map(|(id, v)| (id, v.map(|x| -x)))
        .collect();
    let reversed = PrescribedCubicPolygonRates3::build(&center, &reversed).unwrap();
    assert!(matches!(
        operator.transpose(&center, &reversed, &y, &zeros),
        Err(FitError3::MotionMismatch)
    ));
}

#[test]
fn cubic_stokes_rigid_self_images_cancel() {
    let geometry = geometry(&[[0.5; 3]], 0.);
    let velocities = [(id(0), [0.25, -0.5, 1.])].into_iter().collect();
    let motion = PrescribedCubicPolygonRates3::build(&geometry, &velocities).unwrap();
    for i in 0..geometry.geometry().faces().len() {
        let face = geometry.geometry().face_ref(i).unwrap();
        assert_eq!(motion.face(face).unwrap().third_rate, [0.; 10]);
    }
    let curl = MovingCubicFaceCurl3::assemble(&geometry, &motion, CUBIC_RADIUS).unwrap();
    let values = [sample(0)];
    let result = curl.apply(&geometry, &motion, &values).unwrap();
    assert_eq!(result.field, [[0.; 3]]);
    assert_eq!(result.fixed_sample_rate, [[0.; 3]]);
    assert_eq!(
        curl.transpose(&geometry, &motion, &values, &values)
            .unwrap(),
        [[0.; 3]]
    );
}

struct CartesianShear {
    sites: Vec<Generator3>,
    domain: Domain3,
    velocities: BTreeMap<CellId, Vec3>,
}

impl CartesianShear {
    fn new() -> Self {
        let sites: Vec<_> = (0..27)
            .map(|i| Generator3 {
                id: id(i),
                position: [i % 3, (i / 3) % 3, i / 9].map(|k| [0.125, 0.4375, 0.8125][k]),
                winding: Image3::ZERO,
            })
            .collect();
        let velocities = sites
            .iter()
            .map(|g| (g.id, [0.125 * g.position[1], 0., 0.]))
            .collect();
        Self {
            sites,
            domain: Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            velocities,
        }
    }

    fn initial(&self) -> SupportedGeometry3 {
        HalfSpaceOracle3::try_supported_product(self.domain, &self.sites)
            .unwrap()
            .unwrap()
    }

    fn rebuild(&self, t: f64) -> ValidatedGeometry3 {
        let moved: Vec<_> = self
            .sites
            .iter()
            .map(|g| Generator3 {
                position: std::array::from_fn(|k| g.position[k] + t * self.velocities[&g.id][k]),
                ..*g
            })
            .collect();
        HalfSpaceOracle3::build_motion_epoch(self.domain, &moved).unwrap()
    }
}

fn time_sign(side: DepartureSide3) -> f64 {
    match side {
        DepartureSide3::Future => 1.,
        DepartureSide3::Past => -1.,
    }
}

fn oriented_third(geometry: &ValidatedGeometry3) -> BTreeMap<FaceKey3, [Vec3; 10]> {
    geometry
        .faces()
        .iter()
        .map(|face| {
            let centered = face.central_third_moments().unwrap();
            let d = face.centroid_offset;
            let c = &face.covariance().unwrap();
            let moments = std::array::from_fn(|m| {
                let [i, j, k] = CUBIC_TERMS3[m];
                let average = d[i] * d[j] * d[k]
                    + d[i] * c[j][k]
                    + d[j] * c[i][k]
                    + d[k] * c[i][j]
                    + centered[m];
                face.normal.map(|n| n * face.area * average)
            });
            (face.key, moments)
        })
        .collect()
}

fn one_sided_difference(
    h: f64,
    base: &[Vec3],
    near: &[Vec3],
    far: &[Vec3],
    tangent: &[Vec3],
) -> (f64, f64) {
    let mut error: f64 = 0.;
    let mut peak: f64 = 1.;
    let mut roundoff: f64 = 0.;
    for (((x, y), z), q) in base
        .iter()
        .flatten()
        .zip(near.iter().flatten())
        .zip(far.iter().flatten())
        .zip(tangent.iter().flatten())
    {
        error = error.max(((4. * (y - x) - (z - x)) / (2. * h) - q).abs());
        peak = peak.max(q.abs());
        let ulp = |value: f64| {
            let word = value.abs();
            f64::from_bits(word.to_bits() + 1) - word
        };
        roundoff = roundoff.max((3. * ulp(*x) + 4. * ulp(*y) + ulp(*z)) / (2. * h.abs()));
    }
    (error / peak, roundoff / peak)
}

fn check_one_sided_ladder(differences: &[(f64, f64); 5]) {
    assert!(differences[4].0 <= 1e-7, "{differences:?}");
    assert!(
        differences
            .windows(2)
            .all(|p| p[1].0 <= (p[0].0 / 3.).max(32. * p[1].1)),
        "{differences:?}"
    );
}

fn check_cartesian_cubic_moments(side: DepartureSide3) {
    let shear = CartesianShear::new();
    let initial = shear.initial();
    let linear = CartesianDeparture3::build(&initial, &shear.velocities, side).unwrap();
    let cubic = CubicCartesianDeparture3::build_cubic(&initial, &shear.velocities, side).unwrap();
    let expected = cubic.faces();
    assert!(expected.keys().eq(linear.faces().keys()));
    let mut born = 0;
    for (key, row) in expected {
        let quadratic = &linear.faces()[key];
        assert_eq!(&row.rates[..10], quadratic.rates.as_slice());
        assert_eq!(row.positive_at_epoch, quadratic.positive_at_epoch);
        if !row.positive_at_epoch {
            born += 1;
        }
    }
    assert!(born > 0);
    println!("CUBIC_BORN_COUNT {side:?} {born} {}", expected.len() - born);
    let tangent = expected
        .values()
        .flat_map(|f| f.rates[10..].iter().copied())
        .collect::<Vec<_>>();
    assert!(tangent.iter().flatten().any(|v| v.abs() > 1e-6));
    let samples = |rows: &BTreeMap<FaceKey3, [Vec3; 10]>| {
        expected
            .keys()
            .flat_map(|key| rows.get(key).copied().unwrap_or([[0.; 3]; 10]))
            .collect::<Vec<_>>()
    };
    let base = samples(&oriented_third(initial.geometry()));
    let diffs = CUBIC_HALVES.map(|h| {
        let h = time_sign(side) * h;
        let near = oriented_third(&shear.rebuild(h));
        let far = oriented_third(&shear.rebuild(2. * h));
        assert!(near.keys().eq(expected.keys()) && far.keys().eq(expected.keys()));
        let result = one_sided_difference(h, &base, &samples(&near), &samples(&far), &tangent);
        println!(
            "CUBIC_DEPARTURE_MOMENTS {side:?} {:.17e} {:.17e} {:.17e}",
            h.abs(),
            result.0,
            result.1
        );
        result
    });
    check_one_sided_ladder(&diffs);
}

#[test]
fn cubic_cartesian_past_moments_match_rebuilt_faces() {
    check_cartesian_cubic_moments(DepartureSide3::Past);
}

#[test]
fn cubic_cartesian_future_moments_match_rebuilt_faces() {
    check_cartesian_cubic_moments(DepartureSide3::Future);
}

fn departure_field(g: &ValidatedGeometry3, a: &[Vec3]) -> Vec<Vec3> {
    let mesh = OperatorMesh3::from_validated(g).unwrap();
    let moments = g
        .faces()
        .iter()
        .map(CubicFaceMoments3::from_face)
        .collect::<Result<Vec<_>, _>>()
        .unwrap();
    periodic_metric_cubic_curl(&mesh, &moments, a, CUBIC_RADIUS).unwrap()
}

fn check_cartesian_cubic_stokes(side: DepartureSide3) {
    let shear = CartesianShear::new();
    let initial = shear.initial();
    let g = initial.geometry();
    let n = g.cells().len();
    let departure =
        CubicCartesianDeparture3::build_cubic(&initial, &shear.velocities, side).unwrap();
    let motion = PrescribedCubicPolygonRates3::from_cartesian_departure(
        &initial,
        &shear.velocities,
        &departure,
    )
    .unwrap();
    let map = MovingCubicFaceCurl3::assemble_cartesian_departure(
        &initial,
        &motion,
        &departure,
        CUBIC_RADIUS,
    )
    .unwrap();
    assert!(matches!(
        MovingCubicFaceCurl3::assemble(&initial, &motion, CUBIC_RADIUS),
        Err(FitError3::MotionMismatch)
    ));
    let fixed = (0..n).map(sample).collect::<Vec<_>>();
    let (a, adot) = transported(g, Some(motion.polygon().cells_and_faces()));
    let expected = map.apply(&initial, &motion, &fixed).unwrap();
    let moving = map.apply(&initial, &motion, &a).unwrap();
    let sampling = map.apply(&initial, &motion, &adot).unwrap().field;
    let derivative: Vec<Vec3> = moving
        .fixed_sample_rate
        .iter()
        .zip(sampling)
        .map(|(d, s)| std::array::from_fn(|k| d[k] + s[k]))
        .collect();
    let before = departure_field(g, &fixed);
    let before_moving = departure_field(g, &a);
    let mismatch = before
        .iter()
        .flatten()
        .zip(expected.field.iter().flatten())
        .map(|(x, y)| (x - y).abs())
        .fold(0., f64::max);
    assert!(
        mismatch <= 1e-12
            && expected
                .fixed_sample_rate
                .iter()
                .flatten()
                .any(|v| v.abs() > 1e-4)
    );
    let derive = |t| {
        let end = shear.rebuild(t);
        (
            departure_field(&end, &fixed),
            departure_field(&end, &transported(&end, None).0),
        )
    };
    let diffs = CUBIC_HALVES.map(|h| {
        let dt = time_sign(side) * h;
        let (f, a) = derive(dt);
        let (ff, aa) = derive(2. * dt);
        let fixed = one_sided_difference(dt, &before, &f, &ff, &expected.fixed_sample_rate);
        let moving = one_sided_difference(dt, &before_moving, &a, &aa, &derivative);
        println!(
            "CUBIC_DEPARTURE_CURL {side:?} {h:.17e} {:.17e} {:.17e} {:.17e} {:.17e}",
            fixed.0, fixed.1, moving.0, moving.1
        );
        (fixed, moving)
    });
    check_one_sided_ladder(&diffs.map(|r| r.0));
    check_one_sided_ladder(&diffs.map(|r| r.1));

    let zeros = vec![[0.; 3]; n];
    let dual: Vec<_> = (0..n).map(|i| sample((i + 3) % n)).collect();
    let adjoint = map.transpose(&initial, &motion, &zeros, &dual).unwrap();
    let dot = |p: &[Vec3], q: &[Vec3]| {
        p.iter()
            .flatten()
            .zip(q.iter().flatten())
            .map(|(x, y)| x * y)
            .sum::<f64>()
    };
    let lhs = dot(&dual, &expected.fixed_sample_rate);
    let rhs = dot(&adjoint, &fixed);
    let adjoint_error = (lhs - rhs).abs() / lhs.abs().max(rhs.abs()).max(1.);
    let constant = map
        .apply(&initial, &motion, &vec![[2., -3., 5.]; n])
        .unwrap();
    let constant_error = constant
        .fixed_sample_rate
        .iter()
        .flatten()
        .map(|x| x.abs())
        .fold(0., f64::max);
    let mean: Vec3 = std::array::from_fn(|k| {
        g.cells()
            .iter()
            .enumerate()
            .map(|(i, c)| {
                let vdot = motion
                    .polygon()
                    .cells_and_faces()
                    .cell(g.cell_ref(i).unwrap())
                    .unwrap()
                    .volume_rate;
                c.volume * expected.fixed_sample_rate[i][k] + vdot * expected.field[i][k]
            })
            .sum()
    });
    let conservation = mean.into_iter().map(f64::abs).fold(0., f64::max);
    println!(
        "CUBIC_DEPARTURE_IDENTITIES {side:?} {adjoint_error:.17e} {constant_error:.17e} {conservation:.17e}"
    );
    assert!(
        [adjoint_error, constant_error, conservation]
            .into_iter()
            .all(|err| err <= 1e-12)
    );
    let opposite = match side {
        DepartureSide3::Past => DepartureSide3::Future,
        DepartureSide3::Future => DepartureSide3::Past,
    };
    let wrong =
        CubicCartesianDeparture3::build_cubic(&initial, &shear.velocities, opposite).unwrap();
    assert!(matches!(
        MovingCubicFaceCurl3::assemble_cartesian_departure(&initial, &motion, &wrong, CUBIC_RADIUS),
        Err(FitError3::MotionMismatch)
    ));
}

#[test]
fn cubic_cartesian_past_stokes_matches_rebuilt_endpoints() {
    check_cartesian_cubic_stokes(DepartureSide3::Past);
}

#[test]
fn cubic_cartesian_future_stokes_matches_rebuilt_endpoints() {
    check_cartesian_cubic_stokes(DepartureSide3::Future);
}

#[test]
fn cubic_cartesian_gram_diagonal_matches_static_columns() {
    let shear = CartesianShear::new();
    let initial = shear.initial();
    let g = initial.geometry();
    let n = g.cells().len();
    let measured = [DepartureSide3::Past, DepartureSide3::Future].map(|side| {
        let departure =
            CubicCartesianDeparture3::build_cubic(&initial, &shear.velocities, side).unwrap();
        let motion = PrescribedCubicPolygonRates3::from_cartesian_departure(
            &initial,
            &shear.velocities,
            &departure,
        )
        .unwrap();
        let curl = MovingCubicFaceCurl3::assemble_cartesian_departure(
            &initial,
            &motion,
            &departure,
            CUBIC_RADIUS,
        )
        .unwrap();
        curl.gram_diagonal(&initial, &motion).unwrap()
    });
    assert_eq!(measured[0], measured[1]);
    let mesh = OperatorMesh3::from_validated(g).unwrap();
    let moments = g
        .faces()
        .iter()
        .map(CubicFaceMoments3::from_face)
        .collect::<Result<Vec<_>, _>>()
        .unwrap();
    let mut error: f64 = 0.;
    let mut ones = vec![[0.; 3]; n];
    for (owner, row) in measured[0].iter().enumerate() {
        for (k, &diagonal) in row.iter().enumerate() {
            ones[owner][k] = 1.;
            let column = periodic_metric_cubic_curl(&mesh, &moments, &ones, CUBIC_RADIUS).unwrap();
            ones[owner][k] = 0.;
            let expected: f64 = column
                .iter()
                .zip(g.cells())
                .map(|(field, c)| c.volume * field.iter().map(|v| v * v).sum::<f64>())
                .sum();
            assert!(diagonal > 0. && expected > 0.);
            error = error.max((diagonal - expected).abs() / expected);
        }
    }
    println!("CUBIC_GRAM_COLUMNS {} {error:.17e}", 3 * n);
    assert!(error <= 1e-12);
}
