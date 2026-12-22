use super::{domain, flow, init, model, sites};
use mhd_vector_pot::moving3::{CellState3, PeriodicMhd3};
use moving_mesh::three_d::{CellGeometry3, GeometryError3};
use std::f64::consts::TAU;

fn nonuniform(c: &CellGeometry3) -> mhd_vector_pot::moving3::Result<CellState3> {
    let mut s = init(c)?;
    let phase = TAU * (c.generator.position[0] + 2. * c.generator.position[2]);
    s.potential = [
        0.001 * phase.sin(),
        -0.002 * phase.cos(),
        0.0015 * phase.sin(),
    ];
    s.phi = 0.001 * phase.cos();
    Ok(s)
}

fn simulation() -> PeriodicMhd3 {
    let sites = sites();
    PeriodicMhd3::new(domain(), &sites, flow(&sites), model(), nonuniform).unwrap()
}

#[test]
fn exact_restart_rebuilds_new_epoch_and_matches_every_subsequent_checkpoint() {
    let mut a = simulation();
    for dt in [1. / 512., 1. / 1024., 1. / 512.] {
        a.step(dt).unwrap();
    }
    let bytes = a.checkpoint_bytes(b"schedule\0v1").unwrap();
    let stale = a.geometry().face_ref(0).unwrap();
    let (mut b, meta) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
    assert_eq!(meta, b"schedule\0v1");
    assert_eq!(b.time(), a.time());
    assert_eq!(b.origin().position, a.origin().position);
    assert_eq!(b.origin().winding, a.origin().winding);
    assert_ne!(a.origin().winding.0, [0; 3]);
    assert_ne!(a.gauge_offset(), [0.; 3]);
    assert!(matches!(
        b.geometry().face(stale),
        Err(GeometryError3::EpochMismatch)
    ));
    assert_eq!(bytes, b.checkpoint_bytes(&meta).unwrap());
    for dt in [1. / 1024., 1. / 2048., 1. / 512.] {
        let p = a.step(dt).unwrap();
        let q = b.step(dt).unwrap();
        assert_eq!(p.predictor.exchanges, q.predictor.exchanges);
        assert_eq!(p.corrector.target_field, q.corrector.target_field);
        assert_eq!(
            p.corrector.magnetic_transfers,
            q.corrector.magnetic_transfers
        );
        assert_eq!(
            a.checkpoint_bytes(&meta).unwrap(),
            b.checkpoint_bytes(&meta).unwrap()
        );
    }
}

#[test]
fn rejected_trial_keeps_persisted_origin_gauge_and_accepted_budget() {
    let mut sim = simulation();
    sim.step(1. / 512.).unwrap();
    let snap = sim.checkpoint_bytes(b"after-accepted-step").unwrap();
    let (mut restored, _) = PeriodicMhd3::from_checkpoint(&snap).unwrap();
    let epoch = restored.geometry().epoch();
    let limit = restored.timestep_limit();
    assert!(restored.step(2. * limit).is_err());
    assert_eq!(epoch, restored.geometry().epoch());
    assert_eq!(
        snap,
        restored.checkpoint_bytes(b"after-accepted-step").unwrap()
    );
}

#[test]
fn corrupt_truncated_and_foreign_format_checkpoints_are_rejected() {
    let bytes = simulation().checkpoint_bytes(b"native-3d").unwrap();
    let mut corrupt = bytes.clone();
    let middle = corrupt.len() / 2;
    corrupt[middle] ^= 1;
    for invalid in [
        &corrupt[..],
        &bytes[..bytes.len() - 1],
        &mhd_io::seal(2, b"other-format")[..],
    ] {
        assert!(PeriodicMhd3::from_checkpoint(invalid).is_err());
    }
}

#[test]
fn valid_outer_checksum_cannot_hide_an_inconsistent_rebuild_witness() {
    let bytes = simulation().checkpoint_bytes(b"case").unwrap();
    let version = u64::from_le_bytes(bytes[16..24].try_into().unwrap());
    let mut payload = mhd_io::unseal(&bytes, version).unwrap().to_vec();
    // The format ends with the digest of numerically rebuilt stage data.
    *payload.last_mut().unwrap() ^= 1;
    let input = mhd_io::seal(version, &payload);
    let error = PeriodicMhd3::from_checkpoint(&input).err().unwrap();
    assert!(
        error.to_string().contains("derived-state mismatch"),
        "{error}"
    );
}

#[test]
fn another_build_can_be_measured_but_not_continued() {
    let mut sim = simulation();
    sim.step(1. / 512.).unwrap();
    let bytes = sim.checkpoint_bytes(b"case").unwrap();
    let version = u64::from_le_bytes(bytes[16..24].try_into().unwrap());
    let own = PeriodicMhd3::inspect_checkpoint(&bytes).unwrap();
    let mut payload = mhd_io::unseal(&bytes, version).unwrap().to_vec();
    let executable = own.writer[1];
    let at = payload
        .windows(32)
        .position(|word| word == executable)
        .unwrap();
    payload[at] ^= 1;
    let foreign = mhd_io::seal(version, &payload);
    let error = PeriodicMhd3::from_checkpoint(&foreign).err().unwrap();
    assert!(
        error.to_string().contains("fingerprint mismatch"),
        "{error}"
    );
    let view = PeriodicMhd3::inspect_checkpoint(&foreign).unwrap();
    assert_ne!(view.writer, own.writer);
    assert_eq!(view.metadata, b"case");
    assert_eq!(view.time().to_bits(), sim.time().to_bits());
    let words = |b: &[[f64; 3]]| -> Vec<_> { b.iter().flatten().map(|x| x.to_bits()).collect() };
    assert_eq!(words(view.field()), words(sim.field()));
    // A changed state no longer reproduces the stored derived digest.
    *payload.last_mut().unwrap() ^= 1;
    let changed = mhd_io::seal(version, &payload);
    let error = PeriodicMhd3::inspect_checkpoint(&changed).err().unwrap();
    assert!(
        error.to_string().contains("derived-state mismatch"),
        "{error}"
    );
}

#[test]
fn compact_metric_restart_continues_nonuniform_moving_step() {
    use mhd_vector_pot::moving3::{CoupledMethods3, MagneticReconstruction3};
    let points = sites();
    let methods = CoupledMethods3 {
        magnetic: MagneticReconstruction3::PeriodicMetricCompact,
        ..CoupledMethods3::default()
    };
    let mut a = PeriodicMhd3::from_conserved_integrals_with_methods(
        domain(),
        &points,
        flow(&points),
        model(),
        methods,
        |geometry, owner| nonuniform(geometry.cell(owner)?),
    )
    .unwrap();
    a.step(1. / 1024.).unwrap();
    let bytes = a.checkpoint_bytes(b"compact moving curl").unwrap();
    mhd_io::unseal(&bytes, 0x4d32_4333_0000_0018).unwrap();
    let (mut b, meta) = PeriodicMhd3::from_checkpoint(&bytes).unwrap();
    assert_eq!(meta, b"compact moving curl");
    assert_eq!(b.magnetic_reconstruction(), methods.magnetic);
    assert_eq!(bytes, b.checkpoint_bytes(&meta).unwrap());
    for dt in [1. / 1024., 1. / 2048.] {
        let p = a.step(dt).unwrap();
        let q = b.step(dt).unwrap();
        assert_eq!(p.predictor.exchanges, q.predictor.exchanges);
        assert_eq!(p.corrector.target_field, q.corrector.target_field);
        assert_eq!(
            p.corrector.magnetic_transfers,
            q.corrector.magnetic_transfers
        );
        assert_eq!(
            a.checkpoint_bytes(&meta).unwrap(),
            b.checkpoint_bytes(&meta).unwrap()
        );
    }
}

#[test]
fn compact_metric_rejects_unregistered_split_faces() {
    use mhd_vector_pot::moving3::{CoupledMethods3, MagneticReconstruction3};
    let points = sites();
    let methods = CoupledMethods3 {
        magnetic: MagneticReconstruction3::PeriodicMetricCompact,
        ..CoupledMethods3::default()
    };
    let result = PeriodicMhd3::from_projected_integrals_with_split_methods(
        domain(),
        &points,
        flow(&points),
        model().reference_velocity,
        model(),
        methods,
        |_, _| unreachable!("reject incompatible methods before projecting"),
    );
    let error = result.err().unwrap();
    assert!(
        error.to_string().contains("split translation requires"),
        "{error}"
    );
}
