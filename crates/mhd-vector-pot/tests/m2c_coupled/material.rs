use super::*;
#[path = "../../examples/support/event_material.rs"]
mod event_material;
use event_material::InitialFields;
use mhd_vector_pot::benchmarks::harmonic::tetra_harmonic;
use std::f64::consts::TAU;

fn profile() -> InitialFields {
    InitialFields {
        gamma: 5. / 3.,
        pressure: 1.,
        density: 1.,
        density_amplitudes: [0.1, 0.07, 0.03],
        potential_amplitude: 1e-3,
        velocity: [0.2, -0.1, 0.05],
        mean_field: [0.2, 0.1, -0.3],
    }
}

#[test]
fn tetrahedron_mode_matches_analytic_simplex_and_periodic_translation() {
    // On the unit simplex x has density 3(1-x)^2.
    let [s, c] = tetra_harmonic(0., [0., 1., 0., 0.]).unwrap();
    assert!((s - 3. / TAU).abs() < 2e-14 && (c - 6. / TAU.powi(2)).abs() < 2e-14);
    let rotated = tetra_harmonic(3.25, [0., 0., 1., 0.]).unwrap();
    assert!((rotated[0] - c).abs() < 2e-14 && (rotated[1] + s).abs() < 2e-14);
    let constant = tetra_harmonic(-0.125, [0.375; 4]).unwrap();
    assert!((constant[0] - 1.).abs() < 1e-15 && constant[1].abs() < 1e-15);
}

#[test]
fn material_rejects_unbounded_quadrature_and_invalid_physical_scales() {
    assert!(tetra_harmonic(0., [0., 1., 0., f64::NAN]).is_err());
    assert!(tetra_harmonic(0., [0., 64., 0., 0.]).is_err());
    let bad = InitialFields {
        density: 0.19,
        ..profile()
    };
    assert!(bad.model().is_err());
    let no_field = InitialFields {
        potential_amplitude: 0.,
        mean_field: [0.; 3],
        ..profile()
    };
    assert!(no_field.model().is_err());
}

fn box_harmonic(x: f64) -> [f64; 2] {
    let grid = [0.125, 0.4375, 0.8125];
    let i = grid.iter().position(|&q| q == x).unwrap();
    let lo = 0.5 * (x + grid[(i + 2) % 3] - if i == 0 { 1. } else { 0. });
    let hi = 0.5 * (x + grid[(i + 1) % 3] + if i == 2 { 1. } else { 0. });
    let width = TAU * (hi - lo);
    [
        ((TAU * lo).cos() - (TAU * hi).cos()) / width,
        ((TAU * hi).sin() - (TAU * lo).sin()) / width,
    ]
}

#[test]
fn cell_integrals_match_separable_box_density_and_stored_curl_pressure() {
    let f = profile();
    let s = sites();
    let sim = PeriodicMhd3::from_material_integrals(
        domain(),
        &s,
        flow(&s),
        f.model().unwrap(),
        |g, owner| f.cell(g, owner),
    )
    .unwrap();
    let mut total = [0.; 5];
    let mut amplitude = 0_f64;
    let mut mean = [0.; 3];
    for (i, cell) in sim.geometry().cells().iter().enumerate() {
        let modes = cell.generator.position.map(box_harmonic);
        let rho = f.density
            + mhd_core::dot(
                f.density_amplitudes,
                [modes[0][0], modes[1][1], modes[2][0]],
            );
        let q = sim.cells()[i].conserved;
        let b = sim.field()[i];
        let gas = sim.primitives()[i];
        let e = f.pressure / (f.gamma - 1.)
            + 0.5 * rho * mhd_core::dot(f.velocity, f.velocity)
            + 0.5 * mhd_core::dot(b, b);
        assert!((q[0] / cell.volume - rho).abs() < 2e-13);
        assert!((q[4] / cell.volume - e).abs() < 2e-13);
        assert!((gas.pressure - f.pressure).abs() < 2e-13);
        for (k, &bk) in b.iter().enumerate() {
            assert!((q[1 + k] / cell.volume - rho * f.velocity[k]).abs() < 2e-13);
            mean[k] += cell.volume * bk;
            amplitude = amplitude.max((bk - f.mean_field[k]).abs());
        }
        for (t, v) in total.iter_mut().zip(q) {
            *t += v;
        }
    }
    assert!(amplitude > 1e-5);
    assert!(
        mean.into_iter()
            .zip(f.mean_field)
            .all(|(b, h)| (b - h).abs() < 2e-13)
    );
    assert!((total[0] - 1_f64).abs() < 2e-13);
    let scales = sim.conservation_scales();
    assert_eq!(
        scales,
        [
            total[0],
            (2. * total[4] / total[0]).sqrt() * total[0],
            scales[1],
            scales[1],
            total[4]
        ]
    );
}

#[test]
fn material_initialization_preserves_uniform_state_and_rejects_negative_thermal_energy() {
    let s = sites();
    let m = model();
    let material = |c: &CellGeometry3| CellMaterial3 {
        gas_conserved: m
            .eos
            .conservative(Primitive {
                density: 1.,
                pressure: 1.,
                velocity: m.reference_velocity,
                magnetic: [0.; 3],
            })
            .unwrap()
            .map(|x| x * c.volume),
        potential: [0.; 3],
        phi: 0.,
    };
    let old = PeriodicMhd3::new(domain(), &s, flow(&s), m, init).unwrap();
    let mut new = PeriodicMhd3::from_material_integrals(domain(), &s, flow(&s), m, |g, r| {
        Ok(material(g.cell(r)?))
    })
    .unwrap();
    assert_eq!(old.field(), new.field());
    for (a, b) in old.cells().iter().zip(new.cells()) {
        assert!(
            a.conserved
                .into_iter()
                .zip(b.conserved)
                .all(|(x, y)| (x - y).abs() < 2e-15)
        );
    }
    let scales = new.conservation_scales();
    new.step(1. / 512.).unwrap();
    assert_eq!(new.conservation_scales(), scales);
    let rejection = PeriodicMhd3::from_material_integrals(domain(), &s, flow(&s), m, |g, r| {
        let mut cell = material(g.cell(r)?);
        cell.gas_conserved[4] = -1.;
        Ok(cell)
    });
    assert!(matches!(rejection,Err(e) if e.to_string().contains("pressure")));
}

#[test]
fn material_default_matches_explicit_methods_and_metric_restart() {
    let f = profile();
    let s = sites();
    let base = PeriodicMhd3::from_material_integrals(
        domain(),
        &s,
        flow(&s),
        f.model().unwrap(),
        |g, i| f.cell(g, i),
    )
    .unwrap();
    let build = |methods, translation| {
        PeriodicMhd3::from_material_integrals_with_methods(
            domain(),
            &s,
            (flow(&s), translation),
            f.model().unwrap(),
            methods,
            |g, i| f.cell(g, i),
        )
    };
    let original = build(CoupledMethods3::default(), None).unwrap();
    let tag = b"test material";
    assert_eq!(
        base.checkpoint_bytes(tag).unwrap(),
        original.checkpoint_bytes(tag).unwrap()
    );
    let methods = CoupledMethods3 {
        magnetic: MagneticReconstruction3::PeriodicMetric,
        face: FaceReconstruction3::LimitedLinearResolvedLimiters,
        ..CoupledMethods3::default()
    };
    assert!(
        matches!(build(methods, None), Err(e) if e.to_string().contains("requires split translation"))
    );
    let metric = build(methods, Some([0.; 3])).unwrap();
    assert_ne!(metric.field(), base.field());
    let mut mean = [0.; 3];
    for (i, c) in metric.geometry().cells().iter().enumerate() {
        let q = metric.primitives()[i];
        assert!((q.pressure - f.pressure).abs() < 2e-13);
        assert!(q.density > 0.);
        for (sum, b) in mean.iter_mut().zip(metric.field()[i]) {
            *sum += c.volume * b;
        }
    }
    assert!(
        mean.iter()
            .zip(f.mean_field)
            .all(|(m, b)| (m - b).abs() < 1e-12)
    );
    let bytes = metric.checkpoint_bytes(tag).unwrap();
    let (resumed, metadata) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
    assert_eq!(metadata, tag);
    assert_eq!(resumed.prescribed_translation(), Some([0.; 3]));
    assert_eq!(resumed.magnetic_reconstruction(), methods.magnetic);
    assert_eq!(resumed.face_reconstruction(), methods.face);
    assert_eq!(resumed.checkpoint_bytes(tag).unwrap(), bytes);
}

#[test]
fn material_retains_positive_tetrahedra_on_the_two_contact_mesh() {
    let c = motion_io::parse_catalog(include_str!("two-contact-sites.txt")).unwrap();
    let support = HalfSpaceOracle3::build_supported_periodic(c.domain, &c.generators).unwrap();
    let g = support.geometry();
    assert_eq!(g.cells().len(), 128);
    let mut negative = 0;
    let mut mass = 0.;
    let f = profile();
    for i in 0..g.cells().len() {
        let r = g.cell_ref(i).unwrap();
        for face in g.oriented_faces(r).unwrap() {
            let mut vertices = face.vertices();
            let a = vertices.next().unwrap();
            let mut b = vertices.next().unwrap();
            for (k, c) in vertices.enumerate() {
                if mhd_core::dot(a, mhd_core::cross(b, c)) < 0. {
                    assert!(face.retained_tetrahedron_volume(k).unwrap() > 0.);
                    negative += 1;
                }
                b = c;
            }
        }
        let material = f.cell_with_local_fan(g, r).unwrap();
        assert!(material.gas_conserved[0] > 0.);
        mass += material.gas_conserved[0];
    }
    assert!(negative > 0, "exercise the rounded fan orientation failure");
    assert!((mass - f.density).abs() <= 2e-12);
}

#[test]
fn split_projection_reduces_magnetic_error_and_preserves_gas_and_restart() {
    let points = sites();
    let m = model();
    let boost = [2., -1., 0.5];
    let face = FaceReconstruction3::LimitedLinearResolvedLimiters;
    let original = PeriodicMhd3::from_conserved_integrals_with_split_translation_and_faces(
        domain(),
        &points,
        flow(&points),
        boost,
        m,
        face,
        |g, r| init(g.cell(r)?),
    )
    .unwrap();
    // A transverse periodic mode. The harmonic part stays fixed.
    let target = |c: &CellGeometry3| {
        let mut b = m.mean_field;
        b[1] += 0.01 * (TAU * c.generator.position[0]).sin();
        b
    };
    let projected = PeriodicMhd3::from_projected_integrals_with_split_translation(
        domain(),
        &points,
        flow(&points),
        boost,
        m,
        face,
        |g, r| {
            let c = g.cell(r)?;
            Ok((init(c)?, target(c)))
        },
    )
    .unwrap();
    assert_eq!(projected.prescribed_translation(), Some(boost));
    assert_eq!(projected.face_reconstruction(), face);
    assert_eq!(
        projected.magnetic_reconstruction(),
        MagneticReconstruction3::PeriodicMetric
    );
    let mut before = 0.;
    let mut after = 0.;
    let mut mean = [0.; 3];
    for (i, c) in original.geometry().cells().iter().enumerate() {
        let a = &original.cells()[i];
        let b = &projected.cells()[i];
        assert_eq!(a.conserved, b.conserved);
        assert_eq!(a.phi, b.phi);
        assert!(projected.primitives()[i].pressure > 0.);
        for (k, want) in target(c).into_iter().enumerate() {
            before += c.volume * (original.field()[i][k] - want).powi(2);
            after += c.volume * (projected.field()[i][k] - want).powi(2);
            mean[k] += c.volume * projected.field()[i][k];
        }
    }
    assert!(after < before);
    assert!(
        mean.into_iter()
            .zip(m.mean_field)
            .all(|(a, b)| (a - b).abs() < 1e-12)
    );
    let bytes = projected.checkpoint_bytes(b"split projected test").unwrap();
    let (resumed, tag) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
    assert_eq!(resumed.checkpoint_bytes(&tag).unwrap(), bytes);
    assert_eq!(resumed.field(), projected.field());
    assert_eq!(resumed.prescribed_translation(), Some(boost));
}

#[test]
fn split_projection_rejects_bad_target_and_nonpositive_gas() {
    let points = sites();
    let m = model();
    for invalid_target in [true, false] {
        let result = PeriodicMhd3::from_projected_integrals_with_split_translation(
            domain(),
            &points,
            flow(&points),
            [0.; 3],
            m,
            FaceReconstruction3::LimitedLinearResolvedLimiters,
            |g, r| {
                let mut cell = init(g.cell(r)?)?;
                let mut field = m.mean_field;
                if invalid_target {
                    field[2] = f64::NAN;
                } else {
                    cell.conserved[4] = -1.;
                }
                Ok((cell, field))
            },
        );
        let needle = if invalid_target {
            "nonfinite initial"
        } else {
            "pressure"
        };
        assert!(matches!(result, Err(e) if e.to_string().contains(needle)));
    }
}
