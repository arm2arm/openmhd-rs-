//! Wrap the joint checkpoint only for the transported assignment. The
//! stationary and retained-site controls keep their original byte format.
use super::{NODE_LIMIT, Result};
use cosmology::{CicAnchor, CicOrigin, EntityId};
use galaxy_types::CellId;
use mhd_io::{Decoder, Encoder, seal, unseal};
use moving_mesh::three_d::Image3;

const LAW: &[u8] = b"centroid-transport-v1";

pub(super) fn encode(origin: Option<&CicOrigin>, state: Vec<u8>) -> Vec<u8> {
    let Some(o) = origin else { return state };
    let mut w = Encoder::new();
    w.bytes(LAW);
    w.usize(o.anchors().len());
    for a in o.anchors() {
        w.u64(a.id.entity().namespace());
        w.u64(a.id.entity().counter());
        w.floats(&a.centroid);
        for n in a.winding.0 {
            w.u64(n as u64);
        }
    }
    w.bytes(&state);
    seal(1, &w.finish())
}

pub(super) fn decode(moving: bool, saved: &[u8]) -> Result<(Option<Vec<CicAnchor>>, &[u8])> {
    if !moving {
        return Ok((None, saved));
    }
    let mut r = Decoder::new(unseal(saved, 1)?);
    if r.bytes()? != LAW {
        return Err("wrong gravity transport law".into());
    }
    let n = r.count(64)?;
    if n == 0 || n > NODE_LIMIT {
        return Err("bad gravity origin count".into());
    }
    let mut anchors = Vec::with_capacity(n);
    for _ in 0..n {
        anchors.push(CicAnchor {
            id: CellId::new(EntityId::new(r.u64()?, r.u64()?)),
            centroid: r.floats()?,
            winding: Image3([r.u64()? as i64, r.u64()? as i64, r.u64()? as i64]),
        });
    }
    let payload = r.bytes()?;
    r.finish()?;
    Ok((Some(anchors), payload))
}

#[test]
fn transport_checkpoint_binds_the_reference_and_rejects_stationary_data() -> Result<()> {
    use super::{CicBalance, ParticleMesh, fixture, pack, unpack};
    let mesh = ParticleMesh::new(4, 1.)?;
    let b = CicBalance::new(&mesh, 64)?;
    let frozen = pack(&mesh, "mixed", Some(&b), b"joint");
    let gas = fixture::setup(4, "mixed", [0.; 3])?;
    let g = gas.synchronized().geometry();
    let mut record = CicOrigin::new(g)?.anchors().to_vec();
    record[0].winding = Image3([-12, 0, 9]);
    let origin = CicOrigin::restore(g, record)?;
    let mut saved = encode(Some(&origin), frozen.clone());
    let (a, bytes) = decode(true, &saved)?;
    assert_eq!(a.unwrap(), origin.anchors());
    assert_eq!(bytes, frozen);
    assert!(unpack(&mesh, true, &saved).is_err());
    assert!(decode(true, &frozen).is_err());
    saved[42] ^= 1;
    assert!(decode(true, &saved).is_err());
    Ok(())
}
