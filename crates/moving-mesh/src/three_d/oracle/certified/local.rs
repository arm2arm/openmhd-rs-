//! Assemble incident faces in canonical order on each participating rank.
//! The temporary Lloyd path keeps only moments. The supported path
//! retains the local cells and incident faces for downstream operators.
use super::*;
use std::collections::BTreeSet;
use std::sync::OnceLock;

mod review;
use review::Proof;

#[derive(Clone, Copy, PartialEq, Eq)]
pub(super) enum Schedule {
    All(LloydSchedule3),
    Review,
}
const MOMENT: u64 = 0x564f_524f_434c_0003;

#[derive(Default, Debug, Clone, Copy)]
pub struct LloydCensus3 {
    pub global_cells: usize,
    pub global_faces: usize,
    /// Sealed global moment bodies, counting each body once.
    pub moment_bytes: usize,
    pub local_cells: usize,
    pub incident_faces: usize,
    pub imported: usize,
    /// Incoming certificates, including ordinal, length and size exchange.
    pub received: usize,
}

struct Clip {
    kept: usize,
    packet: Vec<u8>,
    piece: OwnerAssembly,
}

impl Clip {
    /// The global temporary-mesh limits apply in the original stable cell
    /// order. A first polygon contributes pending vertices, its opposite
    /// removes exactly that count. Both sides of a periodic self-pair are
    /// in the same piece, with the negative side sorted first.
    fn summary(&self, epoch: &[u8; 32], owner: usize) -> Vec<u8> {
        let mut e = Encoder::new();
        e.bytes(epoch);
        e.usize(owner);
        e.bytes(&digest(&[&self.packet]));
        let cell = &self.piece.cells[0];
        e.float(cell.volume);
        e.floats(&cell.centroid_offset);
        e.usize(self.piece.budget.predicates);
        e.usize(self.piece.retained_vertices);
        let (mut positive, mut delta, mut peak) = (0, 0, 0);
        for sides in self.piece.raw.values() {
            for (i, side) in sides.iter().enumerate() {
                let n = side.points.len() as i32;
                let first = if side.plane.neighbour == Some(side.owner) {
                    i == 0
                } else {
                    side.plane.sign == 1
                };
                if first {
                    positive += 1;
                    delta += n
                } else {
                    delta -= n
                }
                peak = peak.max(delta);
            }
        }
        e.usize(positive);
        e.i32(delta);
        e.i32(peak);
        seal(MOMENT, &e.finish())
    }

    fn destinations(&self, owners: &[usize], rank: usize) -> BTreeSet<usize> {
        self.piece
            .raw
            .values()
            .flatten()
            .filter_map(|s| s.plane.neighbour)
            .map(|j| owners[j])
            .filter(|&r| r != rank)
            .collect()
    }
}

#[derive(Default)]
pub(super) struct Ledger {
    pub(super) review: Option<[usize; 6]>,
    pub(super) charges: Vec<publish::Charge>,
    volume: Sum,
    vertices: usize,
    pending: i64,
    rows: Vec<(Generator3, Vec3)>,
    cost: LloydCensus3,
}

impl Ledger {
    fn tile(
        &mut self,
        work: &OwnerClipping<'_>,
        epoch: &[u8; 32],
        packets: &[Vec<u8>],
    ) -> Wire<()> {
        let mut tile = Budget::default();
        for bytes in packets {
            let owner = self.cost.global_cells;
            let mut d = Decoder::new(unseal(bytes, MOMENT)?);
            if d.bytes()? != epoch || d.usize()? != owner || d.bytes()?.len() != 32 {
                return Err("wrong Lloyd moment identity".into());
            }
            let volume = d.float()?;
            let centroid: Vec3 = d.floats()?;
            let predicates = d.usize()?;
            let vertices = d.usize()?;
            let first = d.usize()?;
            let delta = i64::from(d.i32()?);
            let peak = i64::from(d.i32()?);
            d.finish()?;
            if !volume.is_finite() || volume <= 0. || !centroid.iter().all(|v| v.is_finite()) {
                return Err("invalid Lloyd moment".into());
            }
            let part = Budget {
                predicates,
                ..Default::default()
            };
            if !tile.can_append(&part) {
                return Err("indexed tile predicate operations".into());
            }
            tile.append(part);
            if vertices > MAX_RAW_VERTICES
                || first > clip::MAX_FACES
                || self.cost.global_faces + first > 4_194_304
                || (work.bins.is_none() && self.vertices + vertices > MAX_RAW_VERTICES)
                || peak < delta.max(0)
                || self.pending + peak > 16 * MAX_RAW_VERTICES as i64
                || self.pending + delta < 0
            {
                return Err("invalid Lloyd vertex or face budget".into());
            }
            self.pending += delta;
            self.vertices += vertices;
            self.cost.global_faces += first;
            self.cost.moment_bytes += bytes.len();
            self.cost.global_cells += 1;
            self.volume.add(volume);
            // The complete-coordinate predictor returns all rows. A
            // distributed trial instead gets its own checked centroids
            // from finish_local. Global ordinals are not local slots.
            if !work.supported && work.order().is_none() {
                self.rows.push((work.generators[owner], centroid));
            }
        }
        Ok(())
    }

    pub(super) fn finish(self, domain: Domain3) -> Wire<(LloydCentroids3, LloydCensus3)> {
        let expected = domain.width[0] * domain.width[1] * domain.width[2];
        let residual = (self.volume.get() / expected - 1.).abs();
        if self.pending != 0
            || expected <= 0.
            || !expected.is_finite()
            || !residual.is_finite()
            || residual > 1e-10
        {
            return Err("local Lloyd domain closure".into());
        }
        Ok((LloydCentroids3 { rows: self.rows }, self.cost))
    }
}

type LocalPieces = (Ledger, Vec<usize>, assembly::PeriodicAssembly);

/// Only a missing in-range support in a digest-checked producer packet
/// can trigger a broader search. A damaged envelope is a hard failure.
fn needs_sites(
    format: u64,
    order: &indexed::SiteOrder,
    epoch: &[u8; 32],
    owner: usize,
    packet: &[u8],
    proof: Proof<'_>,
) -> Wire<bool> {
    proof.check_packet(epoch, owner, packet)?;
    let mut d = Decoder::new(unseal(packet, format)?);
    if d.bytes()? != epoch || d.usize()? != owner || order.global.binary_search(&owner).is_err() {
        return Err("invalid narrow clip or producer".into());
    }
    let _predicates = d.usize()?;
    let planes = d.usize()?;
    let contacts = d.usize()?;
    let n = d.count(8)?;
    if planes > order.total * 27 - 7 || contacts > planes || n > planes {
        return Err("invalid narrow clip counts".into());
    }
    let mut missing = false;
    let mut previous = None;
    for _ in 0..n {
        let code = d.usize()?;
        if code / 27 >= order.total || previous.is_some_and(|p| p >= code) {
            return Err("invalid narrow support ordinal".into());
        }
        missing |= order.global.binary_search(&(code / 27)).is_err();
        previous = Some(code);
    }
    Ok(missing)
}

/// No geometric state has been published when a tile requests a retry.
/// All ranks must make the same decision before they enter the next tile.
fn retry_tile(layout: &dyn Exchange, rank: usize, missing: bool) -> Wire<bool> {
    let producers: Vec<_> = (0..layout.rank_count().get()).collect();
    let votes = agree(
        layout,
        layout.exchange(&producers, &|i| {
            if i != rank {
                return Err("foreign halo decision".into());
            }
            Ok(vec![u8::from(missing)])
        }),
    )?;
    let valid = votes.len() == producers.len()
        && votes.iter().all(|v| matches!(v.as_slice(), [0] | [1]))
        && votes[rank] == [u8::from(missing)];
    let retry = votes.iter().any(|v| v == &[1]);
    layout.agree_bytes(&[u8::from(valid), u8::from(retry)])?;
    if !valid {
        return Err("invalid halo decision".into());
    }
    Ok(retry)
}

struct Tile<'a> {
    epoch: &'a [u8; 32],
    owners: &'a [usize],
    start: usize,
    rank: usize,
    placement: &'a [usize],
}
impl Tile<'_> {
    fn send(&self, ranks: usize, clips: &[OnceLock<Clip>], rows: &[Vec<u8>]) -> Wire<Vec<Vec<u8>>> {
        if rows.len() != self.placement.len() {
            return Err("incomplete Lloyd moment tile".into());
        }
        let mut to: Vec<Vec<_>> = vec![Vec::new(); ranks];
        for (i, slot) in clips.iter().enumerate() {
            if (self.placement[i] == self.rank) != slot.get().is_some() {
                return Err("misplaced local Lloyd clip".into());
            }
            if let Some(c) = slot.get() {
                let owner = self.start + i;
                if c.summary(self.epoch, owner) != rows[i] {
                    return Err("modified owner moment".into());
                }
                for r in c.destinations(self.owners, self.rank) {
                    to[r].push((owner, &c.packet))
                }
            }
        }
        Ok(to
            .into_iter()
            .map(|list| {
                let mut e = Encoder::new();
                if !list.is_empty() {
                    e.usize(list.len());
                    for (owner, bytes) in list {
                        e.usize(owner);
                        e.bytes(bytes)
                    }
                }
                e.finish()
            })
            .collect())
    }

    fn receive<'a>(&self, from: &'a [Vec<u8>]) -> Wire<Vec<Option<&'a [u8]>>> {
        let mut packets = vec![None; self.placement.len()];
        for (source, body) in from.iter().enumerate() {
            if body.is_empty() {
                continue;
            }
            let mut d = Decoder::new(body);
            let n = d.count(16)?;
            if source == self.rank || n == 0 || n > self.placement.len() {
                return Err("invalid Lloyd peer list".into());
            }
            for _ in 0..n {
                let i = d
                    .usize()?
                    .checked_sub(self.start)
                    .ok_or("obsolete Lloyd peer tile")?;
                if self.placement.get(i) != Some(&source)
                    || packets[i].replace(d.bytes()?).is_some()
                {
                    return Err("duplicate or misrouted Lloyd peer".into());
                }
            }
            d.finish()?;
        }
        Ok(packets)
    }

    fn decode(
        &self,
        work: &OwnerClipping<'_>,
        owner: usize,
        body: &[u8],
        proof: Proof<'_>,
    ) -> Wire<OwnerAssembly> {
        let (piece, kept) = work.decode_certificate(owner, self.epoch, body)?;
        let mut c = Clip {
            kept,
            piece,
            packet: body.to_vec(),
        };
        if !proof.matches(&c.packet, &c.summary(self.epoch, owner)) {
            return Err("Lloyd peer differs from its producer".into());
        }
        c.piece.cells.clear();
        c.piece.raw.retain(|_, sides| {
            sides[0]
                .plane
                .neighbour
                .is_some_and(|j| self.owners[j] == self.rank)
        });
        if c.piece.raw.is_empty() {
            return Err("unrelated Lloyd peer".into());
        }
        Ok(c.piece)
    }
}

/// Prepare only compact certificates, never complete decoded cells.
/// The caller consumes both successes and errors at the original ordinal.
/// Ranks with a skewed cut compute overflow rows on demand.
#[derive(Default)]
struct PreparedClips(BTreeMap<usize, Wire<Vec<u8>>>);

impl PreparedClips {
    fn fill(
        owners: &[usize],
        rank: usize,
        first: usize,
        team: Option<&RankTeam>,
        clip: impl Fn(usize) -> Wire<Vec<u8>> + Sync + Send,
    ) -> Self {
        let indices: Vec<_> = owners
            .iter()
            .enumerate()
            .filter_map(|(i, &r)| (r == rank).then_some(first + i))
            .take(TILE)
            .collect();
        let packets = on_team(team, || {
            crate::parallel::map_indexed(indices.len(), NonZeroUsize::MIN, |i| clip(indices[i]))
        });
        Self(indices.into_iter().zip(packets).collect())
    }

    fn packet(&self, owner: usize, clip: impl FnOnce(usize) -> Wire<Vec<u8>>) -> Wire<Vec<u8>> {
        match self.0.get(&owner) {
            Some(result) => result.clone(),
            None => clip(owner),
        }
    }
}

impl OwnerClipping<'_> {
    fn local_prediction(
        &self,
        epoch: &[u8; 32],
        owners: &[usize],
        rank: usize,
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        schedule: LloydSchedule3,
    ) -> Wire<(LloydCentroids3, LloydCensus3)> {
        let (mut ledger, indices, state) = self
            .local_exchange(epoch, owners, rank, layout, team, Schedule::All(schedule))?
            .ok_or("unexpected Lloyd halo retry")?;
        ledger.cost.local_cells = indices.len();
        ledger.cost.incident_faces = agree(
            layout,
            on_team(team, || {
                mesh(state.finish_local(&indices, self.length, None)).map(|(_, faces)| faces.len())
            }),
        )?;
        agree(layout, ledger.finish(self.domain))
    }

    pub(super) fn local_exchange(
        &self,
        epoch: &[u8; 32],
        owners: &[usize],
        rank: usize,
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        schedule: Schedule,
    ) -> Wire<Option<LocalPieces>> {
        let ranks = layout.rank_count().get();
        let mut ledger = Ledger::default();
        let mut state = assembly::PeriodicAssembly::default();
        let mut indices = Vec::new();
        let group = ranks.min(16);
        // Certificates, exchange tiles and summaries are globally
        // numbered. Each decoded face refers to a local generator slot.
        let local_owners = self
            .order()
            .map(|order| order.global.iter().map(|&i| owners[i]).collect::<Vec<_>>());
        let mut prepared = PreparedClips::default();
        for (k, placement) in owners.chunks(TILE).enumerate() {
            let start = k * TILE;
            if schedule == Schedule::All(LloydSchedule3::Prefetch) && group > 1 && k % group == 0 {
                let end = (start + group * TILE).min(owners.len());
                prepared = PreparedClips::default();
                if end - start > TILE {
                    prepared = PreparedClips::fill(&owners[start..end], rank, start, team, |i| {
                        self.certificate(i, epoch)
                    });
                }
            }
            let tile = Tile {
                epoch,
                owners: local_owners.as_deref().unwrap_or(owners),
                start,
                rank,
                placement,
            };
            let slots: Vec<_> = (0..placement.len()).map(|_| OnceLock::new()).collect();
            let prepare = |i: usize| -> Wire<()> {
                let owner = start + i;
                let packet = prepared.packet(owner, |i| self.certificate(i, epoch))?;
                let (piece, kept) = self.decode_certificate(owner, epoch, &packet)?;
                slots[i]
                    .set(Clip {
                        piece,
                        packet,
                        kept,
                    })
                    .map_err(|_| "duplicate Lloyd work".into())
            };
            let (rows, full) = if schedule == Schedule::Review {
                let local: Vec<_> = placement
                    .iter()
                    .enumerate()
                    .filter_map(|(i, &r)| (r == rank).then_some(i))
                    .collect();
                let ready = on_team(team, || {
                    crate::parallel::map_indexed(local.len(), NonZeroUsize::MIN, |i| {
                        prepare(local[i])
                    })
                });
                agree(layout, ready.into_iter().collect::<Wire<()>>())?;
                tile.review(self, &slots, layout, team, &mut ledger)?
            } else {
                let rows = agree(
                    layout,
                    layout.exchange(placement, &|i| {
                        prepare(i)?;
                        Ok(slots[i].get().unwrap().summary(epoch, start + i))
                    }),
                )?;
                (rows, true)
            };
            let proof = |i: usize| {
                if full {
                    Proof::Full(&rows[i])
                } else {
                    Proof::Hashes(&rows[i])
                }
            };
            let out = agree(layout, tile.send(ranks, &slots, &rows))?;
            if schedule != Schedule::Review {
                agree(layout, ledger.tile(self, epoch, &rows))?;
                layout.agree_bytes(&digest(&rows.iter().map(Vec::as_slice).collect::<Vec<_>>()))?;
            }
            let incoming = agree(layout, layout.direct_messages(&out))?;
            drop(out);
            if let Some(order) = self.order().filter(|o| o.probe && ranks > 1) {
                let inspect = || -> Wire<bool> {
                    if incoming.len() != ranks {
                        return Err("missing narrow clip producer".into());
                    }
                    let mut missing = false;
                    for (i, body) in tile.receive(&incoming)?.into_iter().enumerate() {
                        if let Some(packet) = body {
                            missing |= needs_sites(
                                self.format(),
                                order,
                                epoch,
                                start + i,
                                packet,
                                proof(i),
                            )?;
                        }
                    }
                    Ok(missing)
                };
                if retry_tile(layout, rank, agree(layout, inspect())?)? {
                    return Ok(None);
                }
            }
            let result = on_team(team, || -> Wire<()> {
                if incoming.len() != ranks {
                    return Err("missing Lloyd source rank".into());
                }
                ledger.cost.received +=
                    incoming.iter().map(Vec::len).sum::<usize>() + 8 * (ranks - 1);
                let packets = tile.receive(&incoming)?;
                if !full
                    && packets
                        .iter()
                        .enumerate()
                        .any(|(i, b)| placement[i] != rank && b.is_some() == rows[i].is_empty())
                {
                    return Err("unmatched clip proof and payload".into());
                }
                let mut local = slots.into_iter();
                crate::parallel::visit_ordered(
                    placement.len(),
                    NonZeroUsize::new(crate::parallel::team_size().saturating_mul(4)).unwrap(),
                    NonZeroUsize::MIN,
                    |i| {
                        packets[i]
                            .map(|b| tile.decode(self, start + i, b, proof(i)))
                            .transpose()
                    },
                    |i, part| -> Wire<()> {
                        let piece = if let Some(c) = local.next().unwrap().into_inner() {
                            indices.push(self.slot(start + i)?);
                            if self.supported {
                                ledger.charges.push(publish::Charge::new(
                                    &c.piece,
                                    c.kept,
                                    c.packet.len(),
                                ));
                            }
                            c.piece
                        } else if let Some(ghost) = part? {
                            ledger.cost.imported += 1;
                            ghost
                        } else if i == 0 {
                            // Reset the per-tile predicate counter even if the first
                            // cell has no incidence on this rank.
                            OwnerAssembly::default()
                        } else {
                            return Ok(());
                        };
                        mesh(state.append(
                            start + i,
                            piece,
                            self.generators,
                            self.width,
                            self.length,
                        ))
                    },
                )
            });
            agree(layout, result)?;
        }
        Ok(Some((ledger, indices, state)))
    }
}

/// When a rank prepares its assigned clips. Both paths always
/// consume them in the same 512-cell global tiles.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum LloydSchedule3 {
    InOrder,
    Prefetch,
}

impl HalfSpaceOracle3 {
    /// Only the checked cells enter a Lloyd correction. Use the same
    /// compact defining triples as the complete-coordinate predictor.
    /// No derivative or vertex support catalogue survives this trial.
    pub(in crate::three_d) fn predict_narrow_periodic(
        domain: Domain3,
        epoch: [u8; 32],
        directory: &[(CellId, usize)],
        sites: &[Generator3],
        layout: &impl mhd_parallel::layout::Layout,
        team: Option<&RankTeam>,
    ) -> Wire<(LloydCentroids3, LloydCensus3, usize, bool)> {
        let owners: Vec<_> = directory.iter().map(|&(_, r)| r).collect();
        let key = digest(&[b"compact-lloyd-trial-v1", &epoch]);
        for retry in [false, true] {
            let (cloud, generation) = if retry {
                let key = digest(&[b"wide-lloyd-retry-v1", &key]);
                Self::distributed_index(domain, key, directory, sites, layout)?
            } else {
                Self::narrow_index(domain, key, directory, sites, layout)?
            };
            let work = cloud.clipping(false);
            let Some((ledger, indices, state)) = work.local_exchange(
                &generation,
                &owners,
                layout.rank(),
                layout,
                team,
                Schedule::All(LloydSchedule3::InOrder),
            )?
            else {
                continue;
            };
            let (cells, faces) = agree(
                layout,
                on_team(team, || {
                    mesh(state.finish_local(&indices, work.length, None))
                }),
            )?;
            let (_, mut cost) = agree(layout, ledger.finish(domain))?;
            cost.local_cells = cells.len();
            cost.incident_faces = faces.len();
            let rows = cells
                .into_iter()
                .map(|c| (c.generator, c.centroid_offset))
                .collect();
            return Ok((LloydCentroids3 { rows }, cost, work.generators.len(), retry));
        }
        Err("unexpected wide Lloyd retry".into())
    }

    /// Collective irregular Lloyd rebuild. Only summaries are global.
    /// An exact certificate is sent once per remote incident rank.
    pub fn predict_local_periodic(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        rank: usize,
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
    ) -> Wire<(LloydCentroids3, LloydCensus3)> {
        Self::predict_local_scheduled(
            domain,
            sites,
            owners,
            rank,
            layout,
            team,
            LloydSchedule3::InOrder,
        )
    }

    /// The prefetch schedule uses up to one tile of compact packets
    /// per rank, spanning at most 16 global tiles. No changes to the cut.
    pub fn predict_local_scheduled(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        rank: usize,
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        schedule: LloydSchedule3,
    ) -> Wire<(LloydCentroids3, LloydCensus3)> {
        agree(
            layout,
            if rank < layout.rank_count().get() {
                Ok(())
            } else {
                Err("invalid Lloyd rank".into())
            },
        )?;
        let tag = match schedule {
            LloydSchedule3::InOrder => MOMENT,
            LloydSchedule3::Prefetch => 0x564f_524f_434c_0004,
        };
        match Self::with_clipping(domain, sites, owners, layout, tag, |work, epoch| {
            work.local_prediction(epoch, owners, rank, layout, team, schedule)
        })? {
            Prepared::Irregular(prediction) => Ok(prediction),
            Prepared::Product(regular) => Ok((regular.geometry().into(), LloydCensus3::default())),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::super::tests::fixture;
    use super::*;
    use mhd_parallel::layout::LocalLayout;

    fn compare(full: &ValidatedGeometry3, local: &LloydCentroids3, cost: LloydCensus3) {
        assert_eq!(local.rows.len(), full.cells().len());
        for (a, (g, c)) in full.cells().iter().zip(&local.rows) {
            assert_eq!(&a.generator, g);
            assert_eq!(a.centroid_offset.map(f64::to_bits), c.map(f64::to_bits));
        }
        assert_eq!(cost.local_cells, full.cells().len());
        assert_eq!(cost.global_cells, cost.local_cells);
        assert_eq!(cost.incident_faces, full.faces().len());
        assert_eq!(cost.global_faces, cost.incident_faces);
        assert_eq!((cost.received, cost.imported), (0, 0));
    }
    #[test]
    fn prefetch_bounds_work_and_defers_errors_to_their_rows() -> Wire<()> {
        use std::sync::atomic::{AtomicUsize, Ordering};
        let owners = vec![2; TILE * 2 + 1];
        let count = AtomicUsize::new(0);
        let prepare = |i: usize| {
            count.fetch_add(1, Ordering::Relaxed);
            if i == 2 * TILE + 1 {
                Err("second".into())
            } else if i == 2 * TILE + 12 {
                Err("later".into())
            } else {
                Ok(i.to_le_bytes().to_vec())
            }
        };
        let team = RankTeam::new(NonZeroUsize::new(2).unwrap())?;
        let cache = PreparedClips::fill(&owners, 2, 2 * TILE, Some(&team), prepare);
        assert_eq!(cache.0.len(), TILE);
        assert_eq!(count.load(Ordering::Relaxed), TILE);
        assert!(
            PreparedClips::fill(&owners, 1, 2 * TILE, None, prepare)
                .0
                .is_empty()
        );
        for i in 2 * TILE..2 * TILE + owners.len() {
            let result = cache.packet(i, prepare);
            if i == 2 * TILE + 1 {
                assert_eq!(result.unwrap_err(), "second")
            } else if i == 2 * TILE + 12 {
                assert_eq!(result.unwrap_err(), "later")
            } else {
                assert_eq!(result?, i.to_le_bytes())
            }
        }
        assert_eq!(count.load(Ordering::Relaxed), owners.len());
        let alternating: Vec<_> = (0..TILE * 2).map(|i| i % 2).collect();
        let cache = PreparedClips::fill(&alternating, 1, TILE, None, prepare);
        assert!(cache.0.keys().copied().eq((TILE + 1..3 * TILE).step_by(2)));
        Ok(())
    }

    #[test]
    fn local_moments_match_both_clippers_and_keep_products() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        let team = RankTeam::new(layout.0)?;
        let owners = [0; 8];
        let (full, _) = HalfSpaceOracle3::predict_owned_periodic(
            domain,
            &sites,
            &owners,
            &layout,
            Some(&team),
        )?;
        let (local, cost) = HalfSpaceOracle3::predict_local_periodic(
            domain,
            &sites,
            &owners,
            0,
            &layout,
            Some(&team),
        )?;
        compare(&full, &local, cost);
        let epoch = generation(domain, &sites, &owners);
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let light = cloud.clipping(false);
        let (indexed, cost) =
            light.local_prediction(&epoch, &owners, 0, &layout, None, LloydSchedule3::InOrder)?;
        compare(&full, &indexed, cost);
        let (regular, cost) =
            HalfSpaceOracle3::predict_local_periodic(domain, &sites[..1], &[0], 0, &layout, None)?;
        assert_eq!(regular.rows.len(), 1);
        assert_eq!(cost.global_cells, 0);
        assert!(
            HalfSpaceOracle3::predict_local_periodic(domain, &sites, &owners, 1, &layout, None)
                .is_err()
        );
        Ok(())
    }

    #[test]
    fn narrow_retry_requires_a_valid_producer_and_a_missing_active_site() -> Wire<()> {
        let (domain, sites) = fixture();
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let work = cloud.clipping(true);
        let epoch = [47; 32];
        let packet = work.certificate(0, &epoch)?;
        let (piece, kept) = work.decode_certificate(0, &epoch, &packet)?;
        let peer = piece
            .raw
            .values()
            .flatten()
            .filter_map(|s| s.plane.neighbour)
            .find(|&j| j != 0)
            .unwrap();
        let clip = Clip {
            packet,
            piece,
            kept,
        };
        let row = clip.summary(&epoch, 0);
        let mut order = indexed::SiteOrder {
            global: (0..sites.len()).collect(),
            total: sites.len(),
            probe: true,
        };
        assert!(!needs_sites(
            FORMAT,
            &order,
            &epoch,
            0,
            &clip.packet,
            Proof::Full(&row)
        )?);
        let compact = cloud.clipping(false);
        let packed = compact.certificate(0, &epoch)?;
        let (piece, kept) = compact.decode_certificate(0, &epoch, &packed)?;
        let packed = Clip {
            kept,
            packet: packed,
            piece,
        };
        let stamp = packed.summary(&epoch, 0);
        assert!(packed.packet.len() < clip.packet.len());
        assert!(!needs_sites(
            PREDICTION,
            &order,
            &epoch,
            0,
            &packed.packet,
            Proof::Full(&stamp)
        )?);
        assert!(
            needs_sites(
                FORMAT,
                &order,
                &epoch,
                0,
                &packed.packet,
                Proof::Full(&stamp)
            )
            .is_err()
        );
        order.global.remove(peer);
        assert!(needs_sites(
            PREDICTION,
            &order,
            &epoch,
            0,
            &packed.packet,
            Proof::Full(&stamp)
        )?);
        assert!(needs_sites(
            FORMAT,
            &order,
            &epoch,
            0,
            &clip.packet,
            Proof::Full(&row)
        )?);
        assert!(
            needs_sites(
                FORMAT,
                &order,
                &[46; 32],
                0,
                &clip.packet,
                Proof::Full(&row)
            )
            .is_err()
        );
        assert!(needs_sites(FORMAT, &order, &epoch, 1, &clip.packet, Proof::Full(&row)).is_err());
        let mut damaged = clip.packet.clone();
        damaged[55] ^= 1;
        assert!(needs_sites(FORMAT, &order, &epoch, 0, &damaged, Proof::Full(&row)).is_err());
        let other = work.certificate(1, &epoch)?;
        assert!(needs_sites(FORMAT, &order, &epoch, 0, &other, Proof::Full(&row)).is_err());
        order.global.remove(0);
        assert!(needs_sites(FORMAT, &order, &epoch, 0, &clip.packet, Proof::Full(&row)).is_err());
        let layout = LocalLayout(NonZeroUsize::MIN);
        assert!(retry_tile(&layout, 0, true)?);
        assert!(!retry_tile(&layout, 0, false)?);
        Ok(())
    }

    #[test]
    fn incident_certificates_match_owners_and_exclude_idle_rank() -> Wire<()> {
        let (domain, sites) = fixture();
        let owners = [0, 1, 1, 0, 1, 0, 0, 1];
        let epoch = generation(domain, &sites, &owners);
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let work = cloud.clipping(false);
        let mut slots: Vec<_> = (0..3)
            .map(|_| (0..8).map(|_| OnceLock::new()).collect::<Vec<_>>())
            .collect();
        let mut rows = Vec::new();
        for (i, &r) in owners.iter().enumerate() {
            let packet = work.certificate(i, &epoch)?;
            let (piece, kept) = work.decode_certificate(i, &epoch, &packet)?;
            let c = Clip {
                packet,
                piece,
                kept,
            };
            rows.push(c.summary(&epoch, i));
            assert!(slots[r][i].set(c).is_ok());
        }
        let tile = |rank| Tile {
            start: 0,
            owners: &owners,
            placement: &owners,
            epoch: &epoch,
            rank,
        };
        let sent = (0..3)
            .map(|r| tile(r).send(3, &slots[r], &rows))
            .collect::<Wire<Vec<_>>>()?;
        let (full, _) = work.assemble_certificates(
            &epoch,
            &[0; 8],
            &LocalLayout(NonZeroUsize::MIN),
            None,
            None,
        )?;
        for (r, own) in slots.iter_mut().enumerate() {
            let t = tile(r);
            let incoming: Vec<_> = sent.iter().map(|p| p[r].clone()).collect();
            let received = t.receive(&incoming)?;
            if r == 2 {
                assert!(incoming.iter().all(Vec::is_empty))
            }
            let mut state = assembly::PeriodicAssembly::default();
            let mut indices = Vec::new();
            for (i, slot) in own.iter_mut().enumerate() {
                let piece = if let Some(c) = slot.take() {
                    indices.push(i);
                    assert_eq!(
                        c.piece.cells[0].volume.to_bits(),
                        full.cells()[i].volume.to_bits()
                    );
                    c.piece
                } else if let Some(record) = received[i] {
                    assert!(
                        t.decode(&work, i, record, Proof::Full(&rows[(i + 1) % 8]))
                            .is_err()
                    );
                    t.decode(&work, i, record, Proof::Full(&rows[i]))?
                } else {
                    continue;
                };
                mesh(state.append(i, piece, &sites, work.width, work.length))?;
            }
            let (_, faces) = mesh(state.finish_local(&indices, work.length, None))?;
            let count = faces.len();
            let expected = full
                .faces()
                .iter()
                .filter(|f| owners[f.left as usize] == r || owners[f.right.unwrap() as usize] == r)
                .count();
            assert_eq!(count, expected);
        }
        let t = tile(0);
        let mut broken = vec![vec![], sent[1][0].clone(), vec![]];
        broken.swap(1, 2);
        assert!(t.receive(&broken).is_err());
        broken.swap(1, 2);
        broken[1].pop();
        assert!(t.receive(&broken).is_err());
        let mut bad = Encoder::new();
        bad.usize(2);
        for _ in 0..2 {
            bad.usize(1);
            bad.bytes(b"x")
        }
        assert!(t.receive(&[vec![], bad.finish(), vec![]]).is_err());
        let mut ledger = Ledger::default();
        let mut stale = rows.clone();
        stale.swap(0, 1);
        assert!(ledger.tile(&work, &epoch, &stale).is_err());
        assert!(Ledger::default().tile(&work, &[1; 32], &rows).is_err());
        Ok(())
    }
}
