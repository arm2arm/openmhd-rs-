//! An instantaneous comoving source between synchronized ALE intervals.
//! The scale factor and the phase of the split remain driver metadata.

use mhd_core::{IdealGas, Primitive};
use mhd_vector_pot::{
    dual_energy::DualEnergy,
    moving3::{
        CellMaterial3, CoupledMethods3, InductionCorrection3, MagneticReconstruction3, MeshMotion3,
        Model3, PeriodicMhd3, Result,
    },
    operators3::SharedFaceCurl3,
};
use moving_mesh::{
    parallel::partition::EntityId,
    three_d::{Boundary3, Domain3, Generator3, Image3, LloydConfig3, operator_mesh::CellId},
};
use std::f64::consts::TAU;

const A: f64 = 0.25;
const B: f64 = 9. / 16.;
const GUIDE: f64 = 0.5; // comoving Bc along x
const GAMMA: f64 = 5. / 3.;
const DT: f64 = 1. / 4096.;
const PLANES: MeshMotion3 = MeshMotion3::Planes(LloydConfig3 {
    iterations: 0,
    sound_speed_fraction: None,
});

fn cube(magnetic: bool, gamma: f64, reference: f64, split: bool) -> Result<PeriodicMhd3> {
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
    let amplitude = if magnetic { 1. } else { 0. };
    let model = Model3 {
        eos: IdealGas::new(gamma)?,
        mean_field: [amplitude * A.sqrt() * GUIDE, 0., 0.],
        reference_velocity: [0., reference, 0.],
        field_scale: GUIDE,
    };
    let methods = if split {
        CoupledMethods3 {
            magnetic: MagneticReconstruction3::PeriodicMetric,
            ..CoupledMethods3::default()
        }
    } else {
        CoupledMethods3 {
            correction: InductionCorrection3::LongestSideResidual,
            ..CoupledMethods3::default()
        }
    };
    let velocity = sites.iter().map(|g| (g.id, [0.; 3])).collect();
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
                density: 1. + 0.05 * c,
                velocity: [(0.5 + s) / 32., 0., 0.],
                pressure: 0.125,
                magnetic: [0.; 3],
            };
            Ok(CellMaterial3 {
                gas_conserved: model.eos.conservative(gas)?.map(|v| v * cell.volume),
                potential: [0., 0., amplitude * 0.01 * s],
                phi: amplitude * 0.002 * c,
            })
        },
    )
}

fn deformed(magnetic: bool) -> Result<PeriodicMhd3> {
    let mut gas = cube(magnetic, GAMMA, 0., false)?;
    gas.step_with_motion(PLANES, DT, 100_000)?;
    let speeds = gas.generator_velocities();
    assert!(speeds.values().any(|w| w[0] > 0.));
    assert!(speeds.values().any(|w| w[0] < 0.));
    assert!(
        gas.geometry()
            .cells()
            .iter()
            .any(|c| (c.volume - 1. / 64.).abs() > 1e-8)
    );
    Ok(gas)
}

fn geometry(gas: &PeriodicMhd3) -> Vec<(Generator3, f64)> {
    gas.geometry()
        .cells()
        .iter()
        .map(|c| (c.generator, c.volume))
        .collect()
}

fn agree(actual: f64, expected: f64) {
    assert!(
        (actual - expected).abs() < 1e-12,
        "{actual:e} != {expected:e}"
    );
}

// Assemble a fresh spatial curl from the accepted tessellation and periodic
// Ac, adding the known harmonic Bc explicitly. No cached magnetic values or
// solver energy totals enter this reference.
fn comoving_field(gas: &PeriodicMhd3, a: f64) -> Result<Vec<[f64; 3]>> {
    let ac: Vec<_> = gas
        .cells()
        .iter()
        .map(|row| row.potential.map(|x| x / a.sqrt()))
        .collect();
    let mut field = SharedFaceCurl3::from_validated(gas.geometry())?.apply(&ac)?;
    for v in &mut field {
        v[0] += GUIDE;
    }
    Ok(field)
}

#[test]
fn deformed_source_round_trip() -> Result<()> {
    let mut gas = deformed(true)?;
    let sites = geometry(&gas);
    let speeds = gas.generator_velocities().clone();
    let epoch = gas.geometry().epoch();
    let origin = gas.origin();
    let gauge = gas.gauge_offset();
    let state = gas.cells().to_vec();
    let primitive = gas.primitives().to_vec();
    let budget = gas.conservation_scales()[4];
    let bc = comoving_field(&gas, A)?;
    assert!(bc.iter().any(|v| v[1] > 1e-3) && bc.iter().any(|v| v[1] < -1e-3));
    assert!(state.iter().any(|row| row.phi.abs() > 1e-4));
    let work = gas.expand_synchronized_mhd(A, B)?;
    let mut expected = 0.;
    let mut energy = 0.;
    let after = comoving_field(&gas, B)?;
    for (i, old) in state.iter().enumerate() {
        let row = gas.cells()[i];
        let q = gas.primitives()[i];
        let delta = 0.5 * (B - A) * sites[i].1 * bc[i].iter().map(|v| v * v).sum::<f64>();
        expected += delta;
        energy += row.conserved[4] - old.conserved[4];
        assert_eq!(row.conserved[..4], old.conserved[..4]);
        agree(row.conserved[4] - old.conserved[4], delta);
        agree(row.phi, 3.375 * old.phi);
        agree(q.pressure, primitive[i].pressure);
        for (k, component) in bc[i].into_iter().enumerate() {
            agree(after[i][k], component);
            agree(primitive[i].magnetic[k], A.sqrt() * component);
            agree(q.magnetic[k], B.sqrt() * component);
            agree(row.potential[k], 1.5 * old.potential[k]);
        }
    }
    agree(energy, expected);
    agree(work, expected);
    agree(gas.conservation_scales()[4], budget + expected);
    assert_eq!(gas.time(), DT);
    assert_eq!(gas.geometry().epoch(), epoch);
    assert_eq!(geometry(&gas), sites);
    assert_eq!(gas.generator_velocities(), &speeds);
    assert_eq!(gas.origin().position, origin.position);
    assert_eq!(gas.origin().winding, origin.winding);
    assert_eq!(gas.gauge_offset(), gauge);
    let inverse = gas.expand_synchronized_mhd(B, A)?;
    agree(inverse, -expected);
    agree(gas.conservation_scales()[4], budget);
    assert_eq!(geometry(&gas), sites);
    assert_eq!(gas.generator_velocities(), &speeds);
    for (old, row) in state.iter().zip(gas.cells()) {
        agree(row.phi, old.phi);
        for (x, y) in row
            .conserved
            .into_iter()
            .chain(row.potential)
            .zip(old.conserved.into_iter().chain(old.potential))
        {
            agree(x, y);
        }
    }
    println!("SOURCE {work:.17e} {expected:.17e} {inverse:.17e} {energy:.17e}");
    Ok(())
}

#[test]
fn restart_preserves_next_deformation() -> Result<()> {
    let mut gas = deformed(true)?;
    let sites = geometry(&gas);
    let speeds = gas.generator_velocities().clone();
    let work = gas.expand_synchronized_mhd(A, B)?;
    let image = gas.checkpoint_bytes(&B.to_le_bytes())?;
    let (mut resumed, phase) = PeriodicMhd3::from_checkpoint(&image)?;
    assert_eq!(phase, B.to_le_bytes());
    assert_eq!(resumed.checkpoint_bytes(&phase)?, image);
    assert_eq!(resumed.generator_velocities(), &speeds);
    for sim in [&mut gas, &mut resumed] {
        sim.step_with_motion(MeshMotion3::Prescribed, DT, 100_000)?;
        assert_eq!(sim.time(), 2. * DT);
        for ((before, _), cell) in sites.iter().zip(sim.geometry().cells()) {
            let after = cell.generator;
            assert_eq!(after.id, before.id);
            assert_eq!(after.winding, before.winding);
            for (k, w) in speeds[&before.id].into_iter().enumerate() {
                agree(after.position[k], before.position[k] + DT * w);
            }
        }
        let bc = comoving_field(sim, B)?;
        let magnetic: f64 = bc
            .iter()
            .zip(sim.geometry().cells())
            .map(|(v, c)| 0.5 * c.volume * v.iter().map(|b| b * b).sum::<f64>())
            .sum();
        agree(sim.expand_synchronized_mhd(B, 1.)?, (1. - B) * magnetic);
    }
    let final_phase = 1_f64.to_le_bytes();
    assert_eq!(
        gas.checkpoint_bytes(&final_phase)?,
        resumed.checkpoint_bytes(&final_phase)?
    );
    println!("RESTART {:.17e} {work:.17e}", gas.time());
    Ok(())
}

#[test]
fn zero_field_preserves_material_energy() -> Result<()> {
    let mut gas = deformed(false)?;
    let initial = gas.checkpoint_bytes(b"gas")?;
    assert_eq!(gas.expand_synchronized_mhd(A, B)?, 0.);
    assert!(gas.field().iter().all(|v| *v == [0.; 3]));
    assert_eq!(initial, gas.checkpoint_bytes(b"gas")?);
    Ok(())
}

#[test]
fn fixed_bridge_is_identical() -> Result<()> {
    let mut fixed = cube(true, GAMMA, 0., false)?;
    let (mut synchronized, _) = PeriodicMhd3::from_checkpoint(&fixed.checkpoint_bytes(b"")?)?;
    assert_eq!(
        fixed.expand_fixed_mhd(A, B)?,
        synchronized.expand_synchronized_mhd(A, B)?
    );
    assert_eq!(
        fixed.checkpoint_bytes(b"fixed")?,
        synchronized.checkpoint_bytes(b"fixed")?
    );
    Ok(())
}

#[test]
fn synchronized_rejects_incompatible_sources_atomically() -> Result<()> {
    let mut gas = deformed(true)?;
    let original = gas.checkpoint_bytes(b"moving")?;
    assert!(gas.expand_fixed_mhd(A, B).is_err());
    assert_eq!(gas.checkpoint_bytes(b"moving")?, original);
    assert_eq!(gas.expand_synchronized_mhd(A, A)?, 0.);
    assert_eq!(gas.checkpoint_bytes(b"moving")?, original);
    for (a, b) in [
        (0., B),
        (A, -B),
        (f64::NAN, B),
        (A, f64::INFINITY),
        (f64::MIN_POSITIVE, f64::MAX),
        (f64::MAX, f64::MIN_POSITIVE),
        (A, 1e40), // the magnetic energy would erase material pressure
    ] {
        assert!(gas.expand_synchronized_mhd(a, b).is_err());
        assert_eq!(gas.checkpoint_bytes(b"moving")?, original);
    }
    for (gamma, reference, split) in [(1.4, 0., false), (GAMMA, 0.125, false), (GAMMA, 0., true)] {
        let mut other = cube(true, gamma, reference, split)?;
        let before = other.checkpoint_bytes(b"other")?;
        assert!(other.expand_synchronized_mhd(A, B).is_err());
        assert_eq!(before, other.checkpoint_bytes(b"other")?);
    }
    let mut dual = cube(true, GAMMA, 0., false)?.with_dual_energy(DualEnergy::V1)?;
    let entropy = dual.entropy().unwrap().to_vec();
    let before = dual.cells().to_vec();
    assert!(dual.expand_synchronized_mhd(A, B).is_err());
    assert_eq!(dual.entropy().unwrap(), entropy);
    for (old, new) in before.iter().zip(dual.cells()) {
        assert_eq!(old.conserved, new.conserved);
        assert_eq!(old.potential, new.potential);
        assert_eq!(old.phi, new.phi);
    }
    Ok(())
}
