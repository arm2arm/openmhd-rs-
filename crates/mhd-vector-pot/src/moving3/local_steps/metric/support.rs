//! Fixed-incidence windows certify the same lifted vertex sets at every
//! accepted drift. Compare with the immediately preceding mesh by transitivity.
//! Only a change of subscribers between two drifts can leave a rank without
//! its previous proof. Carry exactly those faces across the cut once.
use super::*;
use mhd_io::{Decoder, Encoder, digest, seal, unseal};
use parallel::layout::Layout;
use stage::routing::Incident;

const VERSION: u64 = 0x4d33_5653_0000_0001;

// Preserve vertex boundaries, multiplicity, permanent IDs and signed images.
// The message seal is for integrity. Acceptance compares the entire sequence.
fn encode(support: &SupportedGeometry3, j: usize) -> Result<Vec<u8>> {
    let vertices = support.periodic_vertex_supports(support.geometry().face_ref(j)?)?;
    let mut w = Encoder::new();
    w.usize(vertices.len());
    for vertex in vertices {
        w.usize(vertex.len());
        for (id, image) in vertex {
            w.u64(id.entity().namespace());
            w.u64(id.entity().counter());
            for n in image.0 {
                w.u64(n as u64);
            }
        }
    }
    Ok(w.finish())
}

fn resident(support: &SupportedGeometry3, j: usize) -> bool {
    support
        .support_ordinals()
        .is_none_or(|set| set.binary_search(&j).is_ok())
}

impl MovingMetric {
    pub(super) fn check_supports(
        &self,
        end: &SupportedGeometry3,
        incident: Option<&Incident>,
    ) -> Result<()> {
        if let Some(selected) = end.support_ordinals() {
            if selected
                != incident
                    .ok_or("no incident support route")?
                    .ordinals
                    .as_slice()
            {
                return Err("support and flux routes disagree".into());
            }
        }
        if !self.indexed {
            return Ok(());
        }
        let start = &self.epoch.support;
        let equal = if start.support_ordinals().is_none() {
            match end.support_ordinals() {
                Some(indices) => start.same_incident_vertex_supports(end, indices)?,
                None => start.same_periodic_vertex_supports(end)?,
            }
        } else {
            // Even when the next mesh is dense, every face is covered by
            // both current incident owners (one for self images). The caller
            // agrees the prepare result before entering the sweep.
            let faces = &incident.ok_or("missing previous support route")?.ordinals;
            self.matches_incident(start, end, faces)?
        };
        if !equal {
            return Err("rounded endpoint changed the certified vertex supports".into());
        }
        Ok(())
    }

    fn matches_incident(
        &self,
        start: &SupportedGeometry3,
        end: &SupportedGeometry3,
        faces: &[usize],
    ) -> Result<bool> {
        let mut used = 0;
        for &j in faces {
            if let Some(bytes) = self.incoming.get(&j) {
                if resident(start, j) || *bytes != encode(end, j)? {
                    return Ok(false);
                }
                used += 1;
            } else if start.periodic_vertex_supports(start.geometry().face_ref(j)?)?
                != end.periodic_vertex_supports(end.geometry().face_ref(j)?)?
            {
                return Ok(false);
            }
        }
        Ok(used == self.incoming.len())
    }

    fn previous(&self, j: usize) -> Result<Vec<u8>> {
        match self.incoming.get(&j) {
            Some(data) => Ok(data.clone()),
            None => encode(&self.epoch.support, j),
        }
    }

    /// The left owner supplies a missing lifted set. A continuing right
    /// subscriber already holds it. Another migration before the next tick
    /// forwards the retained evidence without depending on the first sender.
    pub(in super::super) fn migrate_supports<L: Layout>(
        &mut self,
        layout: &L,
        h: &Hierarchy,
        old: &[usize],
        next: &[usize],
    ) -> Result<()> {
        let support = &self.epoch.support;
        if !self.indexed || support.support_ordinals().is_none() || old == next {
            return Ok(());
        }
        let rank = layout.rank();
        let routes = Routes::new(rank, layout.ranks().get(), &h.schedule.faces, old, next);
        let tag = generation(&self.epoch, h.tick, old, next);
        let out = routes.send(rank, &tag, |j| self.previous(j));
        layout.agree(&[u8::from(out.is_ok())])?;
        let rows = layout.peer_messages(&out?)?;
        let checked = (|| -> Result<_> {
            let mut arrived = routes.receive(rank, &tag, &rows)?;
            // A second migration can return a face to the original rank.
            // Compare any local copy before discarding the duplicate.
            for (&j, bytes) in &arrived {
                if resident(support, j) && encode(support, j)? != *bytes {
                    return Err("returned vertex proof changed".into());
                }
            }
            arrived.retain(|&j, _| !resident(support, j));
            for (&j, bytes) in &self.incoming {
                let [l, r] = h.schedule.faces[j];
                if (next[l] == rank || next[r] == rank)
                    && arrived.insert(j, bytes.clone()).is_some()
                {
                    return Err("duplicate vertex proof".into());
                }
            }
            Ok(arrived)
        })();
        layout.agree(&[u8::from(checked.is_ok())])?;
        self.incoming = checked?;
        Ok(())
    }
}

// Geometry epoch counters are process-local. Bind the exchange to the actual
// drift, ordered generators, both partitions and the current fine clock.
fn generation(epoch: &Epoch, tick: u32, old: &[usize], next: &[usize]) -> [u8; 32] {
    let g = epoch.support.geometry();
    let mut w = Encoder::new();
    w.u64(u64::from(tick));
    w.floats(&g.domain().anchor);
    w.floats(&g.domain().width);
    w.bytes(&epoch.magnetic.rates.cells_and_faces().trajectory_digest());
    let mut tag = digest(&[&w.finish()]);
    for (block, cells) in g.cells().chunks(512).enumerate() {
        let mut chunk = Encoder::new();
        for (k, cell) in cells.iter().enumerate() {
            let i = 512 * block + k;
            let site = cell.generator;
            chunk.usize(old[i]);
            chunk.usize(next[i]);
            chunk.u64(site.id.entity().namespace());
            chunk.u64(site.id.entity().counter());
            chunk.floats(&site.position);
            for n in site.winding.0 {
                chunk.u64(n as u64);
            }
        }
        tag = digest(&[&tag, &chunk.finish()]);
    }
    tag
}

struct Routes {
    give: Vec<Vec<usize>>,
    need: Vec<Vec<usize>>,
}

impl Routes {
    fn new(rank: usize, ranks: usize, faces: &[[usize; 2]], old: &[usize], next: &[usize]) -> Self {
        let mut give = vec![vec![]; ranks];
        let mut need = vec![vec![]; ranks];
        for (j, &[l, r]) in faces.iter().enumerate() {
            let source = old[l];
            for recipient in [Some(next[l]), (next[r] != next[l]).then_some(next[r])]
                .into_iter()
                .flatten()
            {
                if recipient == source || recipient == old[r] {
                    continue;
                }
                if rank == source {
                    give[recipient].push(j);
                }
                if rank == recipient {
                    need[source].push(j);
                }
            }
        }
        Self { give, need }
    }

    fn send(
        &self,
        rank: usize,
        tag: &[u8; 32],
        get: impl Fn(usize) -> Result<Vec<u8>>,
    ) -> Result<Vec<Vec<u8>>> {
        let mut out = vec![vec![]; self.give.len()];
        for (peer, faces) in self.give.iter().enumerate() {
            if faces.is_empty() {
                continue;
            }
            let mut w = Encoder::new();
            w.bytes(tag);
            w.usize(rank);
            w.usize(peer);
            for &j in faces {
                w.usize(j);
                w.bytes(&get(j)?);
            }
            out[peer] = seal(VERSION, &w.finish());
        }
        Ok(out)
    }

    fn receive(
        &self,
        rank: usize,
        tag: &[u8; 32],
        rows: &[Vec<u8>],
    ) -> Result<BTreeMap<usize, Vec<u8>>> {
        if rows.len() != self.need.len() {
            return Err("incomplete vertex proof exchange".into());
        }
        let mut received = BTreeMap::new();
        for (peer, (faces, bytes)) in self.need.iter().zip(rows).enumerate() {
            if faces.is_empty() && bytes.is_empty() {
                continue;
            }
            let mut reader = Decoder::new(unseal(bytes, VERSION)?);
            if faces.is_empty()
                || reader.bytes()? != tag
                || reader.usize()? != peer
                || reader.usize()? != rank
            {
                return Err("wrong vertex proof route or generation".into());
            }
            for &j in faces {
                if reader.usize()? != j {
                    return Err("wrong vertex proof order".into());
                }
                let row = reader.bytes()?;
                if row.is_empty() || received.insert(j, row.to_vec()).is_some() {
                    return Err("missing or duplicate vertex proof".into());
                }
            }
            reader.finish()?;
        }
        Ok(received)
    }
}

#[cfg(test)]
mod tests {
    use super::super::super::moving_tests::cloud;
    use super::*;
    use std::result::Result as StdResult;

    struct Replay(usize);
    impl Layout for Replay {
        fn rank(&self) -> usize {
            self.0
        }
        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::new(3).unwrap()
        }
        fn packets<F>(&self, owners: &[usize], compute: F) -> StdResult<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> StdResult<Vec<u8>, String> + Send + Sync,
        {
            (0..owners.len()).map(compute).collect()
        }
    }

    #[test]
    fn new_subscribers_check_exact_lifted_vertices_and_reject_bad_routes() -> Result<()> {
        let sim = cloud(false, false)?;
        let g = sim.geometry();
        let sites: Vec<_> = g.cells().iter().map(|c| c.generator).collect();
        let old: Vec<_> = sites
            .iter()
            .map(|s| usize::from(s.position[0] >= 0.5))
            .collect();
        let next: Vec<_> = sites
            .iter()
            .map(|s| if s.position[1] >= 0.5 { 2 } else { 1 })
            .collect();
        let faces: Vec<_> = g
            .faces()
            .iter()
            .map(|f| [f.left as usize, f.right.unwrap() as usize])
            .collect();
        let build = |owners: &[usize], rank| {
            HalfSpaceOracle3::build_incident_supported_periodic(
                g.domain(),
                &sites,
                owners,
                &Replay(rank),
                None,
            )
            .map(|pair| pair.0)
        };
        let tag = generation(&sim.epoch, 2, &old, &next);
        let late = generation(&sim.epoch, 3, &old, &next);
        let mut packets = vec![];
        for rank in 0..3 {
            let from = build(&old, rank)?;
            let plan = Routes::new(rank, 3, &faces, &old, &next);
            packets.push(plan.send(rank, &tag, |j| encode(&from, j))?);
        }
        let mut metric = MovingMetric::new(&sim, true, false)?;
        for rank in 0..3 {
            let before = build(&old, rank)?;
            let after = build(&next, rank)?;
            let rows = packets.iter().map(|p| p[rank].clone()).collect::<Vec<_>>();
            let route = Routes::new(rank, 3, &faces, &old, &next);
            metric.incoming = route.receive(rank, &tag, &rows)?;
            let selected = after.support_ordinals().unwrap();
            assert!(metric.matches_incident(&before, &after, selected)?);
            assert!(metric.matches_incident(&before, &sim.epoch.support, selected)?);
            assert_eq!(selected.is_empty(), rank == 0);
            if rank != 2 {
                continue;
            }
            assert!(before.support_ordinals().unwrap().is_empty());
            assert_eq!(metric.incoming.len(), selected.len());
            assert!(!rows[0].is_empty() && !rows[1].is_empty());
            assert!(route.receive(rank, &late, &rows).is_err());
            assert!(route.receive(1, &tag, &rows).is_err());
            let mut bad = rows.clone();
            bad.swap(0, 1);
            assert!(route.receive(rank, &tag, &bad).is_err());
            bad = rows;
            bad[0][70] ^= 1;
            assert!(route.receive(rank, &tag, &bad).is_err());
            bad[0].clear();
            assert!(route.receive(rank, &tag, &bad).is_err());
            // Alter just one image word with all real cell IDs unchanged.
            *metric
                .incoming
                .get_mut(&selected[0])
                .unwrap()
                .last_mut()
                .unwrap() ^= 1;
            assert!(!metric.matches_incident(&before, &after, selected)?);
            metric.incoming.remove(&selected[0]);
            assert!(metric.matches_incident(&before, &after, selected).is_err());
            assert!(before.periodic_vertex_supports(g.face_ref(0)?).is_err());
        }
        Ok(())
    }
}
