//! Frozen C2 strip. Change only the scale multiplying the assembled
//! normal diagonal, leaving the geometry, curl and induction target fixed.
use super::*;
use mhd_core::Primitive;
use moving_mesh::parallel::partition::EntityId;
use std::f64::consts::{PI, TAU};

fn measure(n: usize, side: usize) -> Result<()> {
    let count = n * side * side;
    let h = 1. / n as f64;
    let width = h * side as f64;
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1., width, width],
        boundary: Boundary3::Periodic,
    };
    let sites: Vec<_> = (0..count)
        .map(|i| Generator3 {
            id: CellId::new(EntityId::new(1, i as u64)),
            position: [i % n, i / n % side, i / n / side].map(|j| h * (j as f64 + 0.5)),
            winding: Image3::ZERO,
        })
        .collect();
    let eos = IdealGas::new(5. / 3.)?;
    let sinc = (PI * h).sin() / (PI * h);
    let amplitude = 0.125 * TAU * 1e-5 * sinc;
    let gas = PeriodicMhd3::from_material_integrals_with_methods(
        domain,
        &sites,
        (sites.iter().map(|g| (g.id, [0.; 3])).collect(), None),
        Model3 {
            eos,
            mean_field: [0.125, 0., 0.],
            reference_velocity: [0.; 3],
            field_scale: 0.25,
        },
        CoupledMethods3 {
            face: FaceReconstruction3::CartesianDriftHlld,
            correction: InductionCorrection3::MeshScaledResidual,
            ..CoupledMethods3::default()
        },
        |geometry, owner| {
            let x = geometry.cell(owner)?.generator.position[0];
            let q = Primitive {
                density: 1.,
                velocity: [0., 1e-5 * sinc * (TAU * x).sin(), 0.],
                pressure: 0.005,
                magnetic: [0.; 3],
            };
            Ok(CellMaterial3 {
                gas_conserved: eos.conservative(q)?.map(|v| h.powi(3) * v),
                potential: [0.; 3],
                phi: 0.,
            })
        },
    )?;
    let screen = &gas.epoch.screen;
    screen.complete()?;
    let mut psi = Vec::new();
    let mut exact = Vec::new();
    for (site, cell) in sites.iter().zip(gas.geometry().cells()) {
        assert_eq!(site.id, cell.generator.id);
        let (s, c) = (TAU * site.position[0]).sin_cos();
        psi.push([0., 0., -s]);
        exact.push([0., amplitude * c, 0.]);
    }

    // Form the unscreened normal action on the actual matrix. None of
    // these measurements uses an observed defect ratio to infer its inputs.
    let action = screen.dual(&screen.curl(&psi));
    let lambda = inner(&psi, &action) / inner(&psi, &psi);
    let residual: Vec<_> = action
        .iter()
        .zip(&psi)
        .map(|(&a, &x)| axpy(a, -lambda, x))
        .collect();
    let eigen_residual = (inner(&residual, &residual) / inner(&action, &action)).sqrt();
    let diag = screen.diagonal.iter().map(|d| d[2]).sum::<f64>() / count as f64;
    let diag_spread = screen
        .diagonal
        .iter()
        .map(|d| (d[2] / diag - 1.).abs())
        .fold(0., f64::max);
    let rates = gas.induction_rate_diagnostics()?;
    let bias = |field: &[Vec3]| {
        let errors: Vec<_> = field.iter().zip(&exact).map(|(&v, &r)| sub(v, r)).collect();
        inner(&errors, &exact) / inner(&exact, &exact)
    };
    let raw = bias(&rates.raw);
    let target = bias(&rates.target);
    println!(
        "STRIP {n} {side} {lambda:.17e} {diag:.17e} {eigen_residual:.17e} {diag_spread:.17e} {raw:.17e} {target:.17e}"
    );
    assert!(lambda > 0. && diag > 0. && eigen_residual <= 1e-9 && diag_spread <= 1e-9);
    assert!((raw - target).abs() > 1e-6);
    assert!(rates.geometry.iter().flatten().all(|v| v.abs() < 1e-14));
    let variants: &[usize] = match (n, side) {
        (16, 4) => &[4],
        (32, 4) => &[4, 8],
        (32, 8) => &[8, 4],
        _ => return Err("unregistered strip".into()),
    };
    for &source in variants {
        let scale = (1. / (n * source * source) as f64).cbrt().powi(2);
        // Keep the native solve intact. A copied, rescaled system needs a
        // fresh solve without the Fourier plan for the original diagonal.
        let (field, solve) = if source == side {
            assert!(
                screen
                    .screen_scales
                    .as_ref()
                    .unwrap()
                    .iter()
                    .all(|s| (s / scale - 1.).abs() < 1e-12)
            );
            (rates.correction.clone(), rates.solve)
        } else {
            let mut probe = ScreenedCurl::with_screen(
                screen.volumes.clone(),
                screen.rows.to_vec(),
                screen.transpose.to_vec(),
                screen.diagonal.clone(),
                screen.method,
            )?;
            probe.screen_scales.as_mut().unwrap().fill(scale);
            assert!(probe.periodic.is_none());
            let (increment, report) = probe.correction(&gas.staged.defect, 1.)?;
            (
                gas.epoch.magnetic.field(&gas.epoch.support, &increment)?,
                report,
            )
        };
        let corrected: Vec<_> = rates
            .raw
            .iter()
            .zip(field)
            .map(|(&r, c)| add(r, c))
            .collect();
        let actual = bias(&corrected);
        let observed = (actual - target) / (raw - target);
        let predicted = (scale * diag / (lambda + scale * diag)).powi(2);
        let residual = solve.true_residual;
        println!(
            "SCREEN {n} {side} {source} {scale:.17e} {predicted:.17e} {observed:.17e} {actual:.17e} {residual:.17e}"
        );
        assert!(residual <= 1e-9 && (predicted - observed).abs() <= 1e-9);
    }
    assert_eq!(gas.time(), 0.);
    Ok(())
}

#[test]
fn strip_16() -> Result<()> {
    measure(16, 4)
}

#[test]
fn strip_32() -> Result<()> {
    measure(32, 4)
}

#[test]
fn strip_32_wide() -> Result<()> {
    measure(32, 8)
}
