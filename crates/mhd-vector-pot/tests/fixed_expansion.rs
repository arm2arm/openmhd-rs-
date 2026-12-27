//! Fixed-mesh source controls. The scale factor is external to the MHD clock.

use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::{
    dual_energy::DualEnergy,
    moving3::{
        CellMaterial3, CoupledMethods3, FaceReconstruction3, InductionCorrection3,
        MagneticReconstruction3, Model3, PeriodicMhd3, Result,
    },
};
use moving_mesh::{
    parallel::partition::EntityId,
    three_d::{Boundary3, Domain3, Generator3, Image3, operator_mesh::CellId},
};
use std::f64::consts::TAU;

const A: f64 = 0.25;
const B: f64 = 9. / 16.;
const DT: f64 = 1. / 1024.;
const GAMMA: f64 = 5. / 3.;

fn cube(
    gamma: f64,
    reference: f64,
    speed: f64,
    split: bool,
    correction: InductionCorrection3,
) -> Result<PeriodicMhd3> {
    let sites: Vec<_> = (0..64)
        .map(|i| Generator3 {
            id: CellId::new(EntityId::new(1, i as u64)),
            position: [i % 4, i / 4 % 4, i / 16].map(|j| (j as f64 + 0.5) / 4.),
            winding: Image3::ZERO,
        })
        .collect();
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let model = Model3 {
        eos: IdealGas::new(gamma)?,
        mean_field: [0.25, 0., 0.],
        reference_velocity: [0., reference, 0.],
        field_scale: 0.5,
    };
    let velocity = sites.iter().map(|g| (g.id, [speed, 0., 0.])).collect();
    let methods = if split {
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        }
    } else {
        CoupledMethods3 {
            face: FaceReconstruction3::CartesianDriftHlld,
            correction,
            ..CoupledMethods3::default()
        }
    };
    PeriodicMhd3::from_material_integrals_with_methods(
        domain,
        &sites,
        (velocity, split.then_some([0.; 3])),
        model,
        methods,
        |geometry, owner| {
            let cell = geometry.cell(owner)?;
            let (s, c) = (TAU * cell.generator.position[0]).sin_cos();
            let gas = Primitive {
                density: 1.,
                velocity: [0., 0.03125 + 0.015625 * s, 0.],
                pressure: 0.125,
                magnetic: [0.; 3],
            };
            Ok(CellMaterial3 {
                gas_conserved: model.eos.conservative(gas)?.map(|v| v * cell.volume),
                potential: [0., 0., 0.01 * s],
                phi: 0.002 * c,
            })
        },
    )
}

fn energy(sim: &PeriodicMhd3) -> f64 {
    sim.cells().iter().map(|row| row.conserved[4]).sum()
}

fn agree(actual: f64, expected: f64) {
    assert!(
        (actual - expected).abs() < 1e-12,
        "{actual:e} != {expected:e}"
    );
}

#[test]
fn rejects_incompatible_sources_atomically() -> Result<()> {
    check_rejects_incompatible_sources_atomically(InductionCorrection3::MeshScaledResidual)
}

#[test]
fn extent_rejects_incompatible_sources_atomically() -> Result<()> {
    check_rejects_incompatible_sources_atomically(InductionCorrection3::LongestSideResidual)
}

fn check_rejects_incompatible_sources_atomically(method: InductionCorrection3) -> Result<()> {
    let mut gas = cube(GAMMA, 0., 0., false, method)?;
    assert_eq!(gas.induction_correction(), method);
    let bytes = gas.checkpoint_bytes(b"original")?;
    assert_eq!(gas.expand_fixed_mhd(A, A)?, 0.);
    assert_eq!(bytes, gas.checkpoint_bytes(b"original")?);
    for (a, b) in [
        (0., B),
        (A, -B),
        (f64::NAN, B),
        (A, f64::INFINITY),
        (f64::MIN_POSITIVE, f64::MAX),
        (f64::MAX, f64::MIN_POSITIVE),
        // Finite fields but even the whole thermal energy is below an ulp
        // of the new magnetic energy. Trial pressure closure must reject.
        (A, 1e40),
    ] {
        assert!(gas.expand_fixed_mhd(a, b).is_err());
        assert_eq!(bytes, gas.checkpoint_bytes(b"original")?);
    }
    for (gamma, reference, speed, split) in [
        (1.4, 0., 0., false),
        (GAMMA, 0.125, 0., false),
        (GAMMA, 0., 0.125, false),
        (GAMMA, 0., 0., true),
    ] {
        let mut other = cube(gamma, reference, speed, split, method)?;
        let before = other.checkpoint_bytes(b"other")?;
        assert!(other.expand_fixed_mhd(A, B).is_err());
        assert_eq!(before, other.checkpoint_bytes(b"other")?);
    }
    // Dual energy has no native checkpoint. Compare its live data instead.
    let mut dual = gas.with_dual_energy(DualEnergy::V1)?;
    let entropy = dual.entropy().unwrap().to_vec();
    let before = dual.cells().to_vec();
    let field = dual.field().to_vec();
    let limit = dual.timestep_limit();
    assert!(dual.expand_fixed_mhd(A, B).is_err());
    assert_eq!(dual.entropy().unwrap(), entropy);
    assert_eq!(dual.field(), field);
    assert_eq!(dual.timestep_limit(), limit);
    for (old, new) in before.iter().zip(dual.cells()) {
        assert_eq!(old.conserved, new.conserved);
        assert_eq!(old.potential, new.potential);
        assert_eq!(old.phi, new.phi);
    }
    Ok(())
}

#[test]
fn nonuniform_field_scalar_and_work() -> Result<()> {
    check_nonuniform_field_scalar_and_work(InductionCorrection3::MeshScaledResidual)
}

#[test]
fn extent_nonuniform_field_scalar_and_work() -> Result<()> {
    check_nonuniform_field_scalar_and_work(InductionCorrection3::LongestSideResidual)
}

fn check_nonuniform_field_scalar_and_work(method: InductionCorrection3) -> Result<()> {
    let mut gas = cube(GAMMA, 0., 0., false, method)?;
    assert_eq!(gas.induction_correction(), method);
    let rows = gas.cells().to_vec();
    let fields = gas.field().to_vec();
    let epoch = gas.geometry().epoch();
    let budget = gas.conservation_scales();
    let initial = energy(&gas);
    assert!(fields.iter().any(|b| b[1] > 0.));
    assert!(fields.iter().any(|b| b[1] < 0.));
    assert!(rows.iter().any(|r| r.phi != 0.));

    let work = gas.expand_fixed_mhd(A, B)?;
    assert_eq!(gas.geometry().epoch(), epoch);
    assert_eq!(gas.time(), 0.);
    let mut expected = 0.;
    let mut max_pressure = 0.0_f64;
    let mut max_field = 0.0_f64;
    for (i, old) in rows.iter().enumerate() {
        let new = gas.cells()[i];
        let q = gas.primitives()[i];
        let bc = fields[i].map(|v| v / A.sqrt());
        let delta = 0.5
            * (B - A)
            * gas.geometry().cells()[i].volume
            * bc.iter().map(|v| v * v).sum::<f64>();
        expected += delta;
        assert_eq!(old.conserved[..4], new.conserved[..4]);
        agree(new.conserved[4] - old.conserved[4], delta);
        agree(new.phi, old.phi * 3.375);
        max_pressure = max_pressure.max((q.pressure / 0.125 - 1.).abs());
        for (k, component) in bc.into_iter().enumerate() {
            agree(new.potential[k], 1.5 * old.potential[k]);
            assert_eq!(q.magnetic[k], gas.field()[i][k]);
            max_field = max_field.max((q.magnetic[k] / B.sqrt() - component).abs());
        }
    }
    assert!(max_pressure < 1e-10 && max_field < 1e-12);
    agree(work, expected);
    agree(energy(&gas) - initial, expected);
    agree(gas.conservation_scales()[4], budget[4] + expected);
    let inverse = gas.expand_fixed_mhd(B, A)?;
    agree(inverse, -expected);
    agree(energy(&gas), initial);
    for (old, new) in rows.iter().zip(gas.cells()) {
        agree(new.phi, old.phi);
        for (a, b) in old.potential.into_iter().zip(new.potential) {
            agree(a, b);
        }
        agree(new.conserved[4], old.conserved[4]);
    }
    println!(
        "SOURCE {work:.17e} {expected:.17e} {inverse:.17e} {max_pressure:.17e} {max_field:.17e}"
    );
    Ok(())
}

#[test]
fn native_restart_preserves_expansion() -> Result<()> {
    check_native_restart_preserves_expansion(InductionCorrection3::MeshScaledResidual)
}

#[test]
fn extent_native_restart_preserves_expansion() -> Result<()> {
    check_native_restart_preserves_expansion(InductionCorrection3::LongestSideResidual)
}

fn check_native_restart_preserves_expansion(method: InductionCorrection3) -> Result<()> {
    let mut gas = cube(GAMMA, 0., 0., false, method)?;
    assert_eq!(gas.induction_correction(), method);
    let initial = energy(&gas);
    gas.step(DT)?;
    let origin = gas.origin();
    let epoch = gas.geometry().epoch();
    let offset = gas.gauge_offset();
    assert_ne!(origin.position, [0.; 3]);
    let work = gas.expand_fixed_mhd(A, B)?;
    assert_eq!(gas.time(), DT);
    assert_eq!(gas.geometry().epoch(), epoch);
    assert_eq!(gas.origin().position, origin.position);
    assert_eq!(gas.origin().winding, origin.winding);
    assert_eq!(gas.gauge_offset(), offset);
    agree(gas.conservation_scales()[4], initial + work);

    // Rebuilding from the native image also checks every cached opening
    // potential rate, cleaning rate, defect, face flux and timestep limit.
    let bytes = gas.checkpoint_bytes(&B.to_le_bytes())?;
    let (mut resumed, phase) = PeriodicMhd3::from_checkpoint(&bytes)?;
    assert_eq!(phase, B.to_le_bytes());
    assert_eq!(resumed.induction_correction(), method);
    assert_eq!(
        resumed.induction_screen_scales(),
        gas.induction_screen_scales()
    );
    assert_eq!(bytes, resumed.checkpoint_bytes(&phase)?);
    gas.step(DT)?;
    resumed.step(DT)?;
    assert_eq!(gas.time(), 2. * DT);
    assert_eq!(
        gas.checkpoint_bytes(&phase)?,
        resumed.checkpoint_bytes(&phase)?
    );
    let residual = energy(&gas) - initial - work;
    agree(residual, 0.);
    println!("RESTART {:.17e} {work:.17e} {residual:.17e}", gas.time());
    Ok(())
}
