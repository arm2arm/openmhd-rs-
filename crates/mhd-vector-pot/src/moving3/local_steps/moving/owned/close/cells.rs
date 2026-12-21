//! Append synchronized B, raw vector rates, cleaning rates and defects in
//! canonical order. The writer owns only its cut and the current packets.
use super::*;

const CELLS: u64 = 0x4d33_4c43_0000_0003;
pub(super) const WIDTH: usize = 32;

pub(super) struct Route<'a> {
    pub layout: &'a dyn Exchange,
    pub sweeps: &'a dyn metric::SweepTransport,
    pub rank: usize,
    pub tick: u32,
    pub generation: &'a [u8; 32],
}

fn key(generation: &[u8; 32], range: &Range<usize>) -> [u8; 32] {
    digest(&[
        b"lloyd-cell-interval-v1",
        generation,
        &(range.start as u64).to_le_bytes(),
        &(range.end as u64).to_le_bytes(),
    ])
}

fn block(
    rank: usize,
    tick: u32,
    key: &[u8; 32],
    sim: &PeriodicMhd3,
    indices: impl Iterator<Item = (usize, usize)> + Clone,
) -> Vec<u8> {
    let mut w = Encoder::new();
    w.usize(rank);
    w.u64(u64::from(tick));
    w.bytes(key);
    w.usize(indices.clone().count());
    for (i, k) in indices {
        w.usize(i);
        w.floats(&sim.closure.b[k]);
        w.floats(&sim.staged.raw[k]);
        w.float(sim.staged.chi[k]);
        w.floats(&sim.staged.defect[k]);
    }
    seal(CELLS, &w.finish())
}

fn append(
    owners: &[usize],
    range: Range<usize>,
    tick: u32,
    key: &[u8; 32],
    packets: &[Vec<u8>],
    witness: &mut RowDigest,
) -> Result<()> {
    let mut streams = Vec::with_capacity(packets.len());
    for (rank, packet) in packets.iter().enumerate() {
        let mut r = Decoder::new(unseal(packet, CELLS)?);
        if r.usize()? != rank || r.u64()? != u64::from(tick) || r.bytes()? != key {
            return Err("wrong synchronized cell producer, clock or interval".into());
        }
        let count = r.count(88)?;
        streams.push(Decoder::new(r.take(88 * count)?));
        r.finish()?;
    }
    for i in range {
        let rank = *owners.get(i).ok_or("missing synchronized cell")?;
        let r = streams
            .get_mut(rank)
            .ok_or("invalid synchronized cell owner")?;
        if r.usize()? != i {
            return Err("missing or misordered synchronized cell".into());
        }
        let row: [f64; 10] = r.floats()?;
        if !row.into_iter().all(f64::is_finite) {
            return Err("nonfinite synchronized field or rate".into());
        }
        witness.append(|w| w.floats(&row));
    }
    for r in streams {
        r.finish()?;
    }
    Ok(())
}

impl Route<'_> {
    pub(super) fn stream(
        &self,
        sim: &PeriodicMhd3,
        map: &CellMap,
        witness: &mut Option<RowDigest>,
    ) -> Result<[usize; 4]> {
        let n = map.owner.len();
        let mut offset = 0;
        let mut peak_rows = 0;
        let mut peak_bytes = 0;
        let mut received = 0;
        for start in (0..n).step_by(WIDTH) {
            let range = start..n.min(start + WIDTH);
            let end = offset + map.global[offset..].partition_point(|&i| i < range.end);
            let indices = map.global[offset..end].iter().copied().zip(offset..end);
            let key = key(self.generation, &range);
            let packet = block(self.rank, self.tick, &key, sim, indices);
            let count = if self.rank == WRITER {
                range.len()
            } else {
                end - offset
            };
            let (remote, bytes) =
                deliver_interval(self.layout, self.sweeps, self.rank, packet, |packets| {
                    let writer = witness.as_mut().ok_or("missing synchronized cell writer")?;
                    append(&map.owner, range, self.tick, &key, packets, writer)
                })?;
            peak_rows = peak_rows.max(count);
            peak_bytes = peak_bytes.max(bytes);
            received += remote;
            offset = end;
        }
        Ok([n.div_ceil(WIDTH), peak_rows, peak_bytes, received])
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moving3::local_steps::moving_tests::cloud;

    #[test]
    fn owner_cell_intervals_preserve_native_witness_and_reject_bad_cuts() -> Result<()> {
        let mut sim = cloud(true, true)?;
        sim.staged.chi[1] = -0.;
        let n = sim.closure.b.len();
        assert!(n > WIDTH);
        let owners: Vec<_> = (0..n).map(|i| (i % 2) * 2).collect();
        let mut witness = sim.start_cell_witness();
        let mut idle = None;
        for start in (0..n).step_by(WIDTH) {
            let range = start..n.min(start + WIDTH);
            let generation = key(&[93; 32], &range);
            let packets: Vec<_> = (0..3)
                .map(|rank| {
                    let indices = range.clone().filter(|&i| owners[i] == rank).map(|i| (i, i));
                    block(rank, 4, &generation, &sim, indices)
                })
                .collect();
            assert_eq!(packets[1].len(), 128);
            append(
                &owners,
                range.clone(),
                4,
                &generation,
                &packets,
                &mut witness,
            )?;
            let try_append = |tick, input: &[Vec<u8>]| {
                append(
                    &owners,
                    range.clone(),
                    tick,
                    &generation,
                    input,
                    &mut sim.start_cell_witness(),
                )
            };
            assert!(try_append(3, &packets).is_err());
            assert!(try_append(4, &packets[..2]).is_err());
            if let Some(old) = idle.replace(packets[1].clone()) {
                let mut stale = packets.clone();
                stale[1] = old;
                assert!(try_append(4, &stale).is_err());
            }
            for fault in 0..4 {
                let mut changed = packets.clone();
                let mut body = unseal(&changed[0], CELLS)?.to_vec();
                match fault {
                    0 => body[64] ^= 1,
                    1 => {
                        body.drain(64..152);
                    }
                    2 => body[72..80].copy_from_slice(&f64::NAN.to_le_bytes()),
                    _ => body[96] ^= 1,
                }
                changed[0] = seal(CELLS, &body);
                if fault < 3 {
                    assert!(try_append(4, &changed).is_err());
                } else {
                    // A finite change can be resealed. The separate producer
                    // comparison must still reject it before publication.
                    try_append(4, &changed)?;
                    assert_ne!(flux_words(&packets[0]), flux_words(&changed[0]));
                }
            }
        }
        for (&key, flux) in &sim.staged.face_flux {
            witness.append(|w| PeriodicMhd3::write_witness_flux(w, key, flux));
        }
        assert_eq!(witness.finish(), sim.derived_witness());
        Ok(())
    }
}
