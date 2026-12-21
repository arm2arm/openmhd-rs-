//! Carry a synchronized Lloyd parent on its closing cut. Keep the native
//! rollback block as the sole copy of the owner's fluid integrals. Only the
//! last nine words per row are needed to select the next path and rates.
use super::*;

const WORDS: usize = 9 * 8;

pub(super) struct Accepted {
    seed: opening::Seed,
    field: Vec<Vec3>,
    field_key: Option<[u8; 32]>,
    distribute_faces: bool,
    cfl: f64,
    pub(super) owners: Box<[usize]>,
    expected: Vec<[u8; 32]>,
    reuse: Option<opening::Reuse>,
}

fn prefix(rank: usize, generation: &[u8; 32]) -> Encoder {
    let mut w = Encoder::new();
    w.usize(rank);
    w.bytes(generation);
    w
}

// Derive the witness independently from accepted state, before dropping
// the dense arrays. Empty producers are bound to their rank too.
fn expected(
    size: usize,
    generation: &[u8; 32],
    owners: &[usize],
    state: &[CellState3],
) -> Vec<[u8; 32]> {
    let mut messages: Vec<_> = (0..size).map(|r| prefix(r, generation)).collect();
    for (&rank, s) in owners.iter().zip(state) {
        let w = &mut messages[rank];
        w.floats(&s.conserved);
        w.floats(&s.potential);
        w.float(s.phi);
    }
    messages
        .into_iter()
        .map(|w| digest(&[&w.finish()]))
        .collect()
}

fn payload(rank: usize, generation: &[u8; 32], owners: &[usize], block: &[u8]) -> Result<Vec<u8>> {
    let mut r = Decoder::new(unseal(block, BLOCK)?);
    let ordinals = owners
        .iter()
        .enumerate()
        .filter_map(|(i, &source)| (source == rank).then_some(i));
    if r.usize()? != rank
        || r.bytes()? != generation
        || r.count(16 + RECORD_BYTES)? != ordinals.clone().count()
    {
        return Err("wrong accepted rank, generation or row count".into());
    }
    let mut packet = prefix(rank, generation).finish();
    for i in ordinals {
        if i != r.usize()? {
            return Err("misplaced accepted row".into());
        }
        let record = r.bytes()?;
        if record.len() != RECORD_BYTES {
            return Err("wrong accepted row size".into());
        }
        packet.extend_from_slice(&record[RECORD_BYTES - WORDS..]);
    }
    r.finish()?;
    Ok(packet)
}

fn restore(
    generation: &[u8; 32],
    owners: &[usize],
    expected: &[[u8; 32]],
    packets: &[Vec<u8>],
) -> Result<Vec<CellState3>> {
    if packets.len() != expected.len() {
        return Err("missing accepted producer".into());
    }
    let mut readers = Vec::with_capacity(packets.len());
    for (rank, (packet, hash)) in packets.iter().zip(expected).enumerate() {
        let mut r = Decoder::new(packet);
        if r.usize()? != rank || r.bytes()? != generation || digest(&[packet]) != *hash {
            return Err("wrong accepted state or producer".into());
        }
        readers.push(r);
    }
    let mut state = Vec::with_capacity(owners.len());
    for &rank in owners {
        let r = readers.get_mut(rank).ok_or("invalid accepted cut")?;
        state.push(CellState3 {
            conserved: r.floats()?,
            potential: r.floats()?,
            phi: r.float()?,
        });
    }
    for r in readers {
        r.finish()?;
    }
    Ok(state)
}

impl Parent {
    pub(in super::super) fn retain_rows(
        self,
        layout: &dyn Exchange,
        rank: usize,
        map: &CellMap,
        work: &mut Work<'_>,
    ) -> Result<Self> {
        let mut snapshot = if work.gas_halo.is_some() {
            let Self::Restage(sim, witness, Some(_)) = &self else {
                return Err("missing owner-gas witness".into());
            };
            Snapshot::capture_cut(layout, rank, sim, *witness, map)?
        } else {
            Snapshot::capture(layout, rank, &self, map)?
        };
        let Self::Restage(sim, _, Some(owners)) = self else {
            return Err("accepted rows require an incident Lloyd parent".into());
        };
        let hashes = if snapshot.fragmented {
            if let Some(inventory) = work.profile.as_mut().and_then(|p| p.close_gas.as_mut()) {
                inventory[5] = snapshot.local;
            }
            let mut w = prefix(rank, &snapshot.parent);
            for s in &sim.state {
                w.floats(&s.conserved);
                w.floats(&s.potential);
                w.float(s.phi);
            }
            owner_digests(layout, rank, digest(&[&w.finish()]))?
        } else {
            expected(
                layout.rank_count().get(),
                &snapshot.parent,
                &owners,
                &sim.state,
            )
        };
        let reuse = if work.stencil_open {
            let reuse = agree(layout, opening::Reuse::new(&sim, map, layout, rank, work))?;
            layout.agree_bytes(&[
                u8::from(reuse.is_some()),
                u8::from(reuse.as_ref().is_some_and(|r| r.routes.is_some())),
            ])?;
            reuse
        } else {
            None
        };
        if snapshot.fragmented {
            if let Some(profile) = &mut work.profile {
                profile.close_matrix_key = reuse.as_ref().and_then(|r| r.matrix_key());
            }
        }
        // Only the writer held a dense transient for the witness. Select
        // its true rows in ordinal order and drop the dense allocation.
        let subset = if work.field_key.is_some()
            && rank == close::WRITER
            && !sim.staged.closing.as_ref().is_some_and(|c| c.owner_witness)
        {
            Some(
                map.global
                    .iter()
                    .map(|&i| sim.closure.b[i])
                    .collect::<Vec<_>>(),
            )
        } else {
            None
        };
        if let Some(census) = work.profile.as_mut().and_then(|p| p.close_field.as_mut()) {
            census[4] = subset.as_ref().unwrap_or(&sim.closure.b).len();
        }
        if let Some(profile) = &mut work.profile {
            profile.accepted_surfaces = Some(sim.geometry().surface_storage());
            profile.accepted_routing = Some(sim.geometry().surface_routing());
        }
        snapshot.accepted = Some(Box::new(Accepted {
            reuse,
            seed: opening::Seed::from(&*sim),
            cfl: sim.staged.closing.as_ref().map_or_else(
                || macro_cfl_limit(sim.staged.cell_timestep_limits.iter().copied()),
                |rates| macro_cfl_limit(rates.bounds.into_iter()),
            ),
            field: subset.unwrap_or(sim.closure.b),
            field_key: work.field_key,
            distribute_faces: work.closing_samples == ClosingSamples::OwnerSlopes,
            owners,
            expected: hashes,
        }));
        Ok(Self::Local(Box::new(snapshot)))
    }

    fn accepted(&self) -> Option<&Accepted> {
        if let Self::Local(p) = self {
            p.accepted.as_deref()
        } else {
            None
        }
    }

    pub(in super::super) fn has_accepted_rows(&self) -> bool {
        self.accepted().is_some()
    }

    pub(in super::super::super) fn time(&self) -> Option<f64> {
        self.current()
            .map(|s| s.time)
            .or_else(|| self.accepted().map(|a| a.seed.time))
    }

    pub(in super::super) fn accepted_field(&self) -> Option<(f64, &ValidatedGeometry3, &[Vec3])> {
        let a = self.accepted()?;
        if a.field_key.is_some() {
            return None;
        }
        Some((a.seed.time, a.seed.support.geometry(), &a.field))
    }

    pub(in super::super) fn distributed_field_storage(&self) -> Option<[usize; 2]> {
        let a = self.accepted()?;
        a.field_key.map(|_| [a.owners.len(), a.field.len()])
    }

    #[allow(clippy::type_complexity)]
    pub(in super::super) fn collect_field(
        &self,
        layout: &dyn Exchange,
        rank: usize,
    ) -> Result<Option<(f64, &ValidatedGeometry3, Vec<Vec3>)>> {
        let Self::Local(snapshot) = self else {
            return Ok(None);
        };
        let Some(a) = snapshot.accepted.as_deref() else {
            return Ok(None);
        };
        let key = a.field_key.ok_or("no distributed closing field")?;
        let values = field::gather(layout, &a.owners, &a.field, &key)?;
        let geometry = a.seed.support.geometry();
        if a.distribute_faces {
            geometry.collect_owner_faces(layout, rank, &a.owners, &snapshot.parent)?;
        }
        Ok(Some((a.seed.time, geometry, values)))
    }

    pub(in super::super::super) fn open(
        &self,
        layout: Option<&dyn Exchange>,
        work: &mut Work<'_>,
        rank: Option<usize>,
    ) -> Result<opening::Source<'_>> {
        if let Some(sim) = self.current() {
            return Ok(opening::Source::Dense(sim));
        }
        let Self::Local(p) = self else {
            return Err("missing accepted state".into());
        };
        let a = p
            .accepted
            .as_ref()
            .ok_or("retry rollback before opening a window")?;
        let layout = layout.ok_or("owner parent needs a layout")?;
        if let (Some(reuse), Some(rank)) = (&a.reuse, rank) {
            let cells = (|| -> Result<Vec<CellState3>> {
                let wire = payload(rank, &p.parent, &a.owners, &p.block)?;
                if a.expected.get(rank) != Some(&digest(&[&wire])) {
                    return Err("unmatched opening rows".into());
                }
                let mut r = Decoder::new(&wire[48..]);
                let cells = (0..p.local)
                    .map(|_| -> Result<_> {
                        Ok(CellState3 {
                            conserved: r.floats()?,
                            potential: r.floats()?,
                            phi: r.float()?,
                        })
                    })
                    .collect::<Result<_>>()?;
                r.finish()?;
                Ok(cells)
            })();
            return Ok(opening::Source::Local(opening::Local {
                seed: &a.seed,
                field: &a.field,
                limit: a.cfl,
                reuse,
                parent: &p.parent,
                cells: agree(layout, cells)?,
            }));
        }
        let ranks: Vec<_> = (0..layout.rank_count().get()).collect();
        let packets = layout.exchange(&ranks, &|rank| {
            payload(rank, &p.parent, &a.owners, &p.block).map_err(|e| e.to_string())
        })?;
        let state = agree(layout, restore(&p.parent, &a.owners, &a.expected, &packets))?;
        if let Some(profile) = &mut work.profile {
            profile.parent_exchange = Some([
                p.count,
                p.local,
                (p.count - p.local) * WORDS + (ranks.len() - 1) * 48,
            ]);
        }
        let field = match &a.field_key {
            Some(key) => std::borrow::Cow::Owned(field::gather(layout, &a.owners, &a.field, key)?),
            None => std::borrow::Cow::Borrowed(a.field.as_slice()),
        };
        Ok(opening::Source::Rows(&a.seed, field, a.cfl, state))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moving3::local_steps::moving_tests::cloud;

    #[test]
    fn accepted_packets_check_rows_rank_generation_and_idle_producers() -> Result<()> {
        let s = cloud(true, true)?;
        let (_, mut rows) = s.parent_sections()?;
        let generation = digest(&[&s.checkpoint_bytes(&[])?]);
        let owners: Vec<_> = (0..64).map(|i| (i % 2) * 2).collect();
        let hashes = expected(3, &generation, &owners, &s.state);
        let mut packets = vec![];
        for rank in 0..3 {
            let ids: Vec<_> = (0..64).filter(|&i| owners[i] == rank).collect();
            let block = pack(rank, &generation, &rows, &ids)?;
            let packet = payload(rank, &generation, &owners, &block)?;
            assert_eq!(packet.len(), 48 + ids.len() * 72);
            packets.push(packet);
            assert!(payload(rank, &[0; 32], &owners, &block).is_err());
        }
        let restored = restore(&generation, &owners, &hashes, &packets)?;
        assert_eq!(restored.len(), s.state.len());
        for (got, want) in restored.iter().zip(&s.state) {
            assert_eq!(
                got.conserved.map(f64::to_bits),
                want.conserved.map(f64::to_bits)
            );
            assert_eq!(
                got.potential.map(f64::to_bits),
                want.potential.map(f64::to_bits)
            );
            assert_eq!(got.phi.to_bits(), want.phi.to_bits());
        }
        assert!(restore(&generation, &owners, &hashes, &packets[..2]).is_err());
        assert!(restore(&[0; 32], &owners, &hashes, &packets).is_err());
        packets.swap(0, 2);
        assert!(restore(&generation, &owners, &hashes, &packets).is_err());
        packets.swap(0, 2);
        let even = (0..64).step_by(2).collect::<Vec<_>>();
        let odd = (1..64).step_by(2).collect::<Vec<_>>();
        assert!(payload(0, &generation, &owners, &pack(0, &generation, &rows, &odd)?).is_err());
        rows[RECORD_BYTES - 1] ^= 1;
        packets[0] = payload(
            0,
            &generation,
            &owners,
            &pack(0, &generation, &rows, &even)?,
        )?;
        assert!(restore(&generation, &owners, &hashes, &packets).is_err());
        Ok(())
    }
}
