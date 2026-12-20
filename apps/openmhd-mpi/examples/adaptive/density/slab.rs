//! Assemble one weighted kick for the common KDK inputs. Every masked
//! solve and all the stored slow forces stay on their slab owners.
use super::{Decoder, Encoder, Layout, MpiLayout, Result, seal, unseal};
use cosmology::{VolumeForces, VolumeKick, slab_range};

pub(super) fn assemble(
    l: &MpiLayout<'_>,
    block: usize,
    tick: u32,
    gas: usize,
    dark: usize,
    kick: VolumeKick,
) -> Result<VolumeForces> {
    let own_gas = slab_range(gas, l);
    let own_dm = slab_range(dark, l);
    let producers: Vec<_> = (0..l.ranks().get()).collect();
    let packets = l.packets(&producers, |r| {
        let local = &kick.weighted;
        if local.gas.len() != own_gas.len() || local.particles.len() != own_dm.len() {
            return Err("wrong local kick length".into());
        }
        let mut w = Encoder::new();
        w.bytes(b"slab-kdk-v1");
        for j in [
            block,
            tick as usize,
            kick.solves,
            r,
            own_gas.start,
            own_dm.start,
        ] {
            w.usize(j);
        }
        for rows in [&local.gas, &local.particles] {
            w.usize(rows.len());
            for row in rows {
                w.floats(row);
            }
        }
        Ok(seal(1, &w.finish()))
    })?;
    let mut field = VolumeForces {
        gas: Vec::with_capacity(gas),
        particles: Vec::with_capacity(dark),
    };
    for (r, p) in packets.iter().enumerate() {
        let mut d = Decoder::new(unseal(p, 1)?);
        if d.bytes()? != b"slab-kdk-v1" {
            return Err("wrong slab kick header".into());
        }
        for j in [
            block,
            tick as usize,
            kick.solves,
            r,
            field.gas.len(),
            field.particles.len(),
        ] {
            if d.usize()? != j {
                return Err("misplaced slab kick".into());
            }
        }
        for (total, rows) in [(gas, &mut field.gas), (dark, &mut field.particles)] {
            let count = d.count(24)?;
            let ranks = l.ranks().get();
            if count != total / ranks + usize::from(r < total % ranks) {
                return Err("missing slab targets".into());
            }
            for _ in 0..count {
                let row = d.floats::<3>()?;
                if !row.iter().all(|v| v.is_finite()) {
                    return Err("invalid slab kick".into());
                }
                rows.push(row);
            }
        }
        d.finish()?;
    }
    if packets.len() != producers.len() || field.gas.len() != gas || field.particles.len() != dark {
        return Err("incomplete slab field".into());
    }
    Ok(field)
}
