//! Evaluate the synchronized physical curl on the closing cut. Only
//! the restart writer assembles the dense witness. A common-clock
//! fallback or an explicit diagnostic can collect the accepted field.
use super::*;
use mhd_io::digest;
use parallel::halo::HaloRows;

pub(super) struct Proof {
    pub send: Vec<Encoder>,
    pub recv: Vec<Encoder>,
}

impl Proof {
    pub fn new(size: usize) -> Self {
        let messages = || (0..size).map(|_| Encoder::new()).collect();
        Self {
            send: messages(),
            recv: messages(),
        }
    }
}

pub(super) struct Values {
    pub saved: Vec<Vec3>,
    pub delivered: Option<HaloRows<3>>,
    pub producer_key: Option<[u8; 32]>,
}

impl Values {
    pub fn get(&self, i: usize) -> Result<Vec3> {
        match &self.delivered {
            None => self.saved.get(i),
            Some(rows) => rows.get(&i),
        }
        .copied()
        .ok_or_else(|| "missing synchronized field row".into())
    }
}

fn agree<T>(layout: &(impl Exchange + ?Sized), value: Result<T>) -> Result<T> {
    layout.agree_bytes(&[u8::from(value.is_ok())])?;
    value
}

fn block(rank: usize, values: &[Vec3]) -> Vec<u8> {
    let mut w = Encoder::new();
    w.usize(rank);
    w.usize(values.len());
    for v in values {
        w.floats(v);
    }
    w.finish()
}

fn restore(owners: &[usize], key: &[u8; 32], packets: &[Vec<u8>]) -> Result<Vec<Vec3>> {
    let hashes: Vec<_> = packets.iter().map(|b| digest(&[b])).collect();
    if digest(&[hashes.as_flattened()]) != *key {
        return Err("changed closed magnetic field packet".into());
    }
    let mut readers = Vec::with_capacity(packets.len());
    for (rank, packet) in packets.iter().enumerate() {
        let mut r = Decoder::new(packet);
        if r.usize()? != rank {
            return Err("wrong closed field rank".into());
        }
        let n = r.count(24)?;
        readers.push((r, n));
    }
    let mut out = Vec::with_capacity(owners.len());
    for &rank in owners {
        let (r, count) = readers.get_mut(rank).ok_or("invalid closed field owner")?;
        *count = count.checked_sub(1).ok_or("missing closed field row")?;
        let b: Vec3 = r.floats()?;
        if !b.iter().all(|v| v.is_finite()) {
            return Err("nonfinite closed field row".into());
        }
        out.push(b);
    }
    for (r, n) in readers {
        if n != 0 {
            return Err("extra closed field row".into());
        }
        r.finish()?;
    }
    Ok(out)
}

pub(super) fn gather(
    layout: &dyn Exchange,
    owners: &[usize],
    local: &[Vec3],
    key: &[u8; 32],
) -> Result<Vec<Vec3>> {
    let ranks: Vec<_> = (0..layout.rank_count().get()).collect();
    let packets = layout.exchange(&ranks, &|rank| Ok(block(rank, local)))?;
    agree(layout, restore(owners, key, &packets))
}

fn subscriptions(plan: &HaloPlan) -> Result<HaloPlan> {
    let needs = (0..plan.owners().len()).flat_map(|i| {
        plan.receivers(i)
            .iter()
            .copied()
            .chain([close::WRITER])
            .map(move |r| (i, r))
    });
    Ok(HaloPlan::new(plan.owners().to_vec(), needs)?)
}

fn deliver(
    map: &CellMap,
    layout: &dyn Transport,
    plan: &HaloPlan,
    field: &[Vec3],
) -> Result<HaloRows<3>> {
    let rank = layout.local_rank();
    let rows = layout.closed_vector("moving-closed-field", plan, &|i| {
        let k = map.slot[i].ok_or("field requested from non-owner")?;
        field
            .get(k)
            .copied()
            .ok_or_else(|| "missing field producer".into())
    })?;
    agree(
        layout,
        if rows
            .keys()
            .copied()
            .eq((0..map.owner.len()).filter(|&i| plan.wanted(i, rank)))
            && rows.values().flatten().all(|v| v.is_finite())
        {
            Ok(rows)
        } else {
            Err("invalid synchronized field coverage".into())
        },
    )
}

pub(super) fn reopen(
    map: &CellMap,
    layout: &dyn Transport,
    plan: &HaloPlan,
    field: &[Vec3],
) -> Result<Vec<Vec3>> {
    Ok(deliver(map, layout, plan, field)?.into_values().collect())
}

pub(super) fn prepare(
    map: &CellMap,
    layout: &dyn Transport,
    epoch: &Epoch,
    model: &Model3,
    stencil: &stage::stencil::Stencil,
    plan: &HaloPlan,
    work: &mut Work<'_>,
) -> Result<(Values, Proof)> {
    let rank = layout.local_rank();
    let a = &stencil.a;
    let n = map.owner.len();
    let size = layout.rank_count().get();
    let mut proof = Proof::new(size);
    if !work.owner_close_field {
        let saved = agree(
            layout,
            work.compute(|| {
                let field = epoch.magnetic_field(model.mean_field, a.iter().copied())?;
                epoch.check_mean(model, &field)?;
                Ok(field)
            }),
        )?;
        return Ok((
            Values {
                saved,
                delivered: None,
                producer_key: None,
            },
            proof,
        ));
    }
    let local = agree(
        layout,
        work.compute(|| -> Result<Vec<Vec3>> {
            if stencil.potential_slots.as_ref().map_or(a.len(), Vec::len) != n
                || !map
                    .global
                    .iter()
                    .copied()
                    .eq((0..n).filter(|&i| map.owner[i] == rank))
            {
                return Err("unmatched physical curl cut".into());
            }
            let dense;
            let slots = match &stencil.potential_slots {
                Some(s) => s.as_slice(),
                None => {
                    dense = (0..n).collect::<Vec<_>>();
                    &dense
                }
            };
            let curl = epoch
                .magnetic
                .partial_field(&epoch.support, &map.global, slots, a)?;
            Ok(curl.into_iter().map(|b| add(b, model.mean_field)).collect())
        }),
    )?;
    let wanted = agree(layout, subscriptions(plan))?;
    let rows = deliver(map, layout, &wanted, &local)?;
    // Bind the field to the existing, clocked return receipt for gas.
    // A writer may receive B without needing the gas at that index.
    let append = |w: &mut Encoder, i: usize, b: &Vec3| {
        w.usize(i);
        w.floats(b);
    };
    for (&i, b) in map.global.iter().zip(&local) {
        for &peer in wanted.receivers(i) {
            append(&mut proof.send[peer], i, b);
        }
    }
    for (&i, b) in &rows {
        append(&mut proof.recv[map.owner[i]], i, b);
    }
    let producer_key = Some(digest(&[&block(rank, &local)]));
    let saved = if rank == close::WRITER {
        rows.values().copied().collect()
    } else {
        local
    };
    agree(
        layout,
        if rank == close::WRITER {
            if saved.len() != n {
                Err("incomplete magnetic witness".into())
            } else {
                epoch.check_mean(model, &saved)
            }
        } else {
            Ok(())
        },
    )?;
    if let Some(p) = &mut work.profile {
        p.close_field = Some([n, map.global.len(), rows.len(), saved.len(), 0]);
    }
    Ok((
        Values {
            saved,
            delivered: Some(rows),
            producer_key,
        },
        proof,
    ))
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn interleaved_field_gather_preserves_empty_peers_and_exact_bits() -> Result<()> {
        let a = [1., -0., 0.125];
        let b = [-2., 1., 0.];
        let mut packets = vec![block(0, &[a, b]), block(1, &[]), block(2, &[b])];
        let hashes: Vec<_> = packets.iter().map(|p| digest(&[p])).collect();
        let key = digest(&[hashes.as_flattened()]);
        let owners = [0, 2, 0];
        let out = restore(&owners, &key, &packets)?;
        assert_eq!(out, [a, b, b]);
        assert_eq!(out[0][1].to_bits(), (-0_f64).to_bits());
        assert!(restore(&[0, 2, 2], &key, &packets).is_err());
        assert!(restore(&[0, 2], &key, &packets).is_err());
        packets[0][16] ^= 1;
        assert!(restore(&owners, &key, &packets).is_err());
        packets[0][16] ^= 1;
        packets.swap(0, 2);
        assert!(restore(&owners, &key, &packets).is_err());
        Ok(())
    }
}
