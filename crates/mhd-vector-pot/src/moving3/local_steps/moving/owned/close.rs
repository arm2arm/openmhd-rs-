//! Lloyd velocities change at the next window, so the accepted fluxes are
//! needed only for the native restart witness. Keep their existing ordering
//! on one rank. Each canonical left owner contributes exactly once.
use super::*;
use mhd_io::{RowDigest, digest};
use std::ops::Range;
mod cells;

const BLOCK: u64 = 0x4d33_4c43_0000_0001;
const RECEIPT: u64 = 0x4d33_4c43_0000_0002;
pub(super) const WRITER: usize = 0;
const FACES_PER_BLOCK: usize = 512;

impl<L: Layout, const LOCAL: bool> DistributedMovingSteps3<'_, L, LOCAL> {
    /// Use the exact swept radius during distributed fixed-support proofs.
    /// The bin cover and the planar contact and collision tests are unchanged.
    pub fn enable_tight_path(&mut self) -> Result<()> {
        self.layout.agree(b"lloyd-tight-path-v1")?;
        self.tight_path = true;
        Ok(())
    }

    /// Build the exact swept search from local trajectories and their
    /// periodic halo. Requires distributed owner proofs and direct messages.
    pub fn enable_path_halo(&mut self) -> Result<()> {
        self.layout.agree(b"lloyd-path-halo-v1")?;
        self.tight_path = true;
        self.path_halo = true;
        Ok(())
    }

    /// Collectively opt into single-writer flux verification for topological
    /// moving Lloyd windows with owner rollback and partitioned gas.
    /// Prescribed motion reuses its fluxes and returns false. After a compact
    /// close use closed_field or a checkpoint instead of resident_parent.
    pub fn enable_lloyd_close(&mut self) -> Result<bool> {
        let ready = LOCAL
            && self
                .sweep_transport
                .is_some_and(|(_, mode)| mode == Sweeps::PartitionedGas);
        let enabled = ready
            && self.run.motion != MeshMotion3::Prescribed
            && self.run.active.as_ref().map_or_else(
                || {
                    self.run.parent.has_accepted_rows()
                        || self.run.parent.current().is_some_and(|s| {
                            s.methods.magnetic == MagneticReconstruction3::Topological
                        })
                },
                |t| t.start.input().params.methods.magnetic == MagneticReconstruction3::Topological,
            );
        self.layout.agree(&[u8::from(ready), u8::from(enabled)])?;
        if !ready {
            return Err("Lloyd close requires partitioned gas and local rollback".into());
        }
        self.lloyd_close = enabled;
        Ok(enabled)
    }

    /// Enable single-writer close and keep incident vertices across irregular
    /// fluid windows. Full metrics remain available for the synchronized field.
    /// Prescribed motion keeps its previous path, as in enable_lloyd_close.
    pub fn enable_incident_close(&mut self) -> Result<bool> {
        self.layout.agree(b"incident-lloyd-close-v1")?;
        self.incident_close = self.enable_lloyd_close()?;
        Ok(self.incident_close)
    }

    /// Reconstruct periodic face planes at their consumers, with the same
    /// ownership rules as enable_incident_close. Agree before changing the
    /// wire format, including on ranks with no cells.
    pub fn enable_plane_replay(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-plane-replay-v1")?;
        self.replay_planes = self.enable_incident_close()?;
        Ok(self.replay_planes)
    }

    /// Keep native rows on their closing owners across synchronized
    /// irregular fluid windows. Reopening exchanges the nine gas and
    /// induction words once. Geometry and the diagnostic field remain common.
    pub fn enable_owner_parent(&mut self) -> Result<bool> {
        self.layout.agree(b"owner-lloyd-parent-v1")?;
        let enabled =
            self.enable_plane_replay()? && matches!(self.run.motion, MeshMotion3::Fluid(_));
        self.layout.agree(&[u8::from(enabled)])?;
        self.owner_parent = enabled;
        Ok(enabled)
    }

    /// On eligible irregular Lloyd windows exchange only the opening
    /// stencils. The global Heun transition still assembles the full state.
    pub fn enable_stencil_open(&mut self) -> Result<bool> {
        self.layout.agree(b"stencil-open-v1")?;
        self.stencil_open = self.enable_owner_parent()?;
        Ok(self.stencil_open)
    }

    /// Reuse local static projection rows at an eligible Lloyd reopening
    /// and send keyed column digests in place of per-entry indices on drift.
    /// This option includes the stencil opening and uses its dense fallback.
    pub fn enable_compact_columns(&mut self) -> Result<bool> {
        self.layout.agree(b"compact-lloyd-columns-v1")?;
        self.compact_columns = self.enable_stencil_open()?;
        Ok(self.compact_columns)
    }

    /// Send synchronized magnetic rates only to the restart writer on
    /// irregular mixed Lloyd closes. Keep CFL tests on the cell owners.
    /// This includes compact columns and preserves their fallback paths.
    pub fn enable_writer_rates(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-writer-rates-v1")?;
        self.writer_rates = self.enable_compact_columns()?;
        Ok(self.writer_rates)
    }

    /// Keep gas on the closing owners and their stencils at irregular
    /// mixed Lloyd synchronization. Common Heun transitions and explicit
    /// output still reconstruct the native state. Includes writer rates.
    pub fn enable_owner_gas_close(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-gas-close-v1")?;
        self.owner_gas_close = self.enable_writer_rates()?;
        Ok(self.owner_gas_close)
    }

    /// Build the synchronized projection on its row and column owners.
    /// The next velocity refresh reuses those coefficients on the same cut.
    /// Only mixed irregular Lloyd endpoints with a local gas close qualify.
    pub fn enable_owner_close_matrix(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-close-matrix-v1")?;
        self.owner_close_matrix = self.enable_owner_gas_close()?;
        Ok(self.owner_close_matrix)
    }

    /// Evaluate synchronized physical curl rows on their closing owners.
    /// The writer assembles the field for the native witness and immediately
    /// releases the extra rows. Requires the owner projection and gas routes.
    pub fn enable_owner_close_field(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-close-field-v1")?;
        self.owner_close_field = self.enable_owner_close_matrix()?;
        Ok(self.owner_close_field)
    }

    /// Route A and phi to their own stencils at a mixed close and
    /// reopening. Requires the owner-held field and restricted projection.
    pub fn enable_owner_close_inputs(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-close-inputs-v1")?;
        let enabled = self.enable_owner_close_field()?;
        if enabled {
            self.closing_samples = ClosingSamples::Split;
        }
        Ok(enabled)
    }

    /// Build the physical curl and its geometric derivative on the closing
    /// cut. Transfer the off-rank transpose entries before saving the matrix.
    /// The common-clock and Fourier fallbacks retain their full operators.
    pub fn enable_owner_close_curl(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-close-curl-v1")?;
        let enabled = self.enable_owner_close_inputs()?;
        if enabled {
            self.closing_samples = ClosingSamples::LocalCurl;
        }
        Ok(enabled)
    }

    /// Keep a face covariance only on its incident ranks and the rank
    /// computing its flux. Reuse this cut for the next velocity refresh.
    /// The common Heun fallback reconstructs a complete geometry instead.
    pub fn enable_owner_close_tensors(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-close-tensors-v1")?;
        let enabled = self.enable_owner_close_curl()?;
        if enabled {
            self.closing_samples = ClosingSamples::LocalTensors;
        }
        Ok(enabled)
    }

    /// Group drift metrics by producing rank during distributed mixed
    /// steps, including the synchronized close. The full common-clock
    /// fallback and the reference cellwise publication remain available.
    pub fn enable_rank_drift_metrics(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-rank-drift-metrics-v1")?;
        let enabled = self.enable_owner_close_tensors()?;
        if enabled {
            self.closing_samples = ClosingSamples::RankMetrics;
        }
        Ok(enabled)
    }

    /// Retain the checked cell incidence lists on their owners, including
    /// through a mixed-window close and the following sparse refresh.
    /// Full steps rebuild the geometry with all incidences.
    pub fn enable_owner_incidences(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-incidences-v1")?;
        let enabled = self.enable_rank_drift_metrics()?;
        if enabled {
            self.closing_samples = ClosingSamples::OwnerIncidences;
        }
        Ok(enabled)
    }

    /// After assembling a restricted curl and exchanging its transpose,
    /// retain operator adjacency only for donors and gas trace endpoints.
    /// Full steps retain the original dense operator.
    pub fn enable_transport_adjacency(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-transport-adjacency-v1")?;
        let enabled = self.enable_owner_incidences()?;
        if enabled {
            self.closing_samples = ClosingSamples::TransportAdjacency;
        }
        Ok(enabled)
    }

    /// For mixed Lloyd windows build only transport rows and resolve
    /// wider quadratic rings from the accepted periodic sample identities.
    pub fn enable_sparse_setup(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-sparse-setup-v1")?;
        let enabled = self.enable_transport_adjacency()?;
        if enabled {
            self.closing_samples = ClosingSamples::SparseSetup;
        }
        Ok(enabled)
    }

    /// Keep only first-ring trajectory identities for the topological
    /// fits. The full periodic key sequence is checked at each rebuild.
    pub fn enable_first_ring_keys(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-first-ring-keys-v1")?;
        let enabled = self.enable_sparse_setup()?;
        if enabled {
            // The serial reader verifies pending ticks before the new
            // MPI layout is known. Convert that opening as a collective.
            let restored = self
                .run
                .active
                .as_ref()
                .map(|t| -> Result<_> {
                    let keys = t.start.origin.keys.first_ring()?;
                    let schedule = &t.h.schedule;
                    let faces = schedule.faces.share(&keys, schedule.bins.len())?;
                    Ok((keys, faces))
                })
                .transpose();
            self.layout.agree(&[
                u8::from(self.run.active.is_some()),
                u8::from(restored.is_ok()),
            ])?;
            if let (Some(t), Some((keys, faces))) = (&mut self.run.active, restored?) {
                t.start.origin.keys = keys;
                t.h.schedule.faces = faces;
            }
            self.closing_samples = ClosingSamples::FirstRingKeys;
        }
        Ok(enabled)
    }

    /// Read operator face metrics from the moving geometry in sparse Lloyd
    /// stages. Audit mode counts distinct metric reads after validation.
    pub fn enable_shared_operator_faces(&mut self, audit: bool) -> Result<bool> {
        self.layout.agree(b"lloyd-shared-operator-faces-v1")?;
        self.layout.agree(&[u8::from(audit)])?;
        let enabled = self.enable_first_ring_keys()?;
        if enabled {
            self.closing_samples = if audit {
                ClosingSamples::AuditFaces
            } else {
                ClosingSamples::SharedFaces
            };
        }
        Ok(enabled)
    }

    /// Limit each magnetic donor on its own rank. Only direct neighbours
    /// consume the resulting slopes, including after a mixed-clock restart.
    pub fn enable_owner_slopes(&mut self) -> Result<bool> {
        self.layout.agree(b"lloyd-owner-limited-slopes-v1")?;
        let enabled = self.enable_shared_operator_faces(false)?;
        if enabled {
            self.closing_samples = ClosingSamples::OwnerSlopes;
        }
        Ok(enabled)
    }

    /// After enabling stencil opening, certify the common ceilings against
    /// owner-local CFL limits before exchanging any per-cell limits. A tighter
    /// limit on even one rank selects the original exchange on every rank.
    pub fn enable_cap_clock(&mut self) -> Result<()> {
        self.layout.agree(b"lloyd-cap-clock-v1")?;
        let ready = self.stencil_open && self.sweep_transport.is_some();
        self.layout.agree(&[u8::from(ready)])?;
        if !ready {
            return Err("clock voting requires distributed Lloyd stencil opening".into());
        }
        self.cap_clock = true;
        Ok(())
    }

    /// Number of global and resident magnetic rows for the distributed close.
    pub fn closed_field_storage(&self) -> Option<[usize; 2]> {
        if self.run.active.is_some() {
            return None;
        }
        self.run.parent.distributed_field_storage()
    }

    /// Collective. Return the complete field at a common clock after
    /// verifying each rank's contribution. The field stays distributed.
    /// On owner slopes the explicit request also collects and caches the
    /// ordered face slice on each routed rank after unanimous verification.
    /// With owner close tensors, geometry has all surfaces for divergence,
    /// but covariance() is available only on incident ranks and flux producers.
    #[allow(clippy::type_complexity)]
    pub fn collect_closed_field(&self) -> Result<Option<(f64, &ValidatedGeometry3, Vec<Vec3>)>> {
        if let Some((time, g, b)) = self.closed_field() {
            return Ok(Some((time, g, b.to_vec())));
        }
        if self.run.active.is_some() {
            return Ok(None);
        }
        self.run
            .parent
            .collect_field(self.layout, self.layout.rank())
    }

    /// Borrow the dense view only when it is already resident. With
    /// owner-only field storage use `collect_closed_field` collectively.
    /// The common clock, geometry and field for independent divergence
    /// diagnostics. No reusable velocity-dependent fluxes leave this view.
    pub fn closed_field(&self) -> Option<(f64, &ValidatedGeometry3, &[Vec3])> {
        if self.run.active.is_some() {
            return None;
        }
        if let Some(view) = self.run.parent.accepted_field() {
            return Some(view);
        }
        let s = self.run.parent.current()?;
        Some((s.time(), s.geometry(), s.field()))
    }
}

fn agree<T>(layout: &dyn Exchange, value: Result<T>) -> Result<T> {
    layout.agree_bytes(&[u8::from(value.is_ok())])?;
    value
}

fn block(
    rank: usize,
    generation: &[u8; 32],
    rows: impl Iterator<Item = (usize, [f64; 8])> + Clone,
) -> Vec<u8> {
    let mut w = Encoder::new();
    w.usize(rank);
    w.bytes(generation);
    w.usize(rows.clone().count());
    for (j, flux) in rows {
        w.usize(j);
        w.floats(&flux);
    }
    seal(BLOCK, &w.finish())
}

// Bind each sender's original bytes, including rank, cut and clock. The
// packet's own seal checks the received bytes but cannot compare them with
// the producer's copy. Split SHA-256 into sixteen unsigned 16-bit integers
// for an exact, order-independent integer reduction. For at most i32::MAX
// ranks the sum of absolute contributions in any column is below 2^48.
fn flux_words(packet: &[u8]) -> [i64; 16] {
    let h = digest(&[packet]);
    std::array::from_fn(|j| i64::from(u16::from_le_bytes([h[2 * j], h[2 * j + 1]])))
}

fn delivery_balance(sent: [i64; 16], accepted: bool, received: &[Vec<u8>]) -> [i64; 17] {
    let mut local = [0; 17];
    if !accepted {
        local[0] = 1;
        return local;
    }
    local[1..].copy_from_slice(&sent);
    for packet in received {
        for (sum, word) in local[1..].iter_mut().zip(flux_words(packet)) {
            *sum -= word;
        }
    }
    local
}

// All ranks vote before returning an error or starting another interval.
// The partial digest remains private to this trial until the final receipt.
fn deliver_interval(
    layout: &dyn Exchange,
    sweeps: &dyn metric::SweepTransport,
    rank: usize,
    mut local: Vec<u8>,
    append: impl FnOnce(&[Vec<u8>]) -> Result<()>,
) -> Result<(usize, usize)> {
    let size = layout.rank_count().get();
    let sent = flux_words(&local);
    let local_bytes = local.len();
    let mut out = vec![Vec::new(); size];
    if rank != WRITER {
        out[WRITER] = std::mem::take(&mut local);
    }
    let mut incoming = layout.direct_messages(&out)?;
    drop(out);
    let received = incoming.iter().map(Vec::len).sum::<usize>();
    let prepared = (|| -> Result<()> {
        if incoming.len() != size || !incoming[rank].is_empty() {
            return Err("invalid Lloyd witness routes".into());
        }
        if rank == WRITER {
            incoming[WRITER] = local;
            append(&incoming)?;
        } else if incoming.iter().any(|p| !p.is_empty()) {
            return Err("unexpected Lloyd witness delivery".into());
        }
        Ok(())
    })();
    let balance = delivery_balance(
        sent,
        prepared.is_ok(),
        if rank == WRITER { &incoming } else { &[] },
    );
    let totals = sweeps.sum_lloyd_delivery(balance);
    prepared?;
    if totals[0] != 0 {
        return Err("a rank rejected the Lloyd witness delivery".into());
    }
    if totals[1..].iter().any(|&v| v != 0) {
        return Err("Lloyd witness bytes differ from their producers".into());
    }
    Ok((received, received + local_bytes))
}

// Bind even an idle producer's sealed packet to this particular interval.
fn interval_key(generation: &[u8; 32], range: &Range<usize>) -> [u8; 32] {
    digest(&[
        b"lloyd-flux-interval-v1",
        generation,
        &(range.start as u64).to_le_bytes(),
        &(range.end as u64).to_le_bytes(),
    ])
}

// Each packet is in increasing ordinal order. Walk the canonical geometry
// once, consuming the next row from the left owner's decoder. The writer
// holds only the current sealed blocks and a decoder per rank.
fn append_interval(
    g: &ValidatedGeometry3,
    owners: &[usize],
    range: Range<usize>,
    key: &[u8; 32],
    blocks: &[Vec<u8>],
    witness: &mut RowDigest,
) -> Result<()> {
    let mut streams = Vec::with_capacity(blocks.len());
    for (rank, packet) in blocks.iter().enumerate() {
        let mut r = Decoder::new(unseal(packet, BLOCK)?);
        if r.usize()? != rank || r.bytes()? != key {
            return Err("wrong Lloyd close rank or generation".into());
        }
        let count = r.count(72)?;
        streams.push(Decoder::new(r.take(72 * count)?));
        r.finish()?;
    }
    for j in range {
        if j >= g.face_count() {
            return Err("invalid Lloyd face index".into());
        }
        let key = g.face_key_at(j);
        let rank = *owners
            .get(g.face_endpoints_at(j).left)
            .ok_or("missing Lloyd cell")?;
        let r = streams.get_mut(rank).ok_or("invalid Lloyd owner")?;
        if r.usize()? != j
            || !matches!(key, FaceKey3::Interior { .. })
            || (j > 0 && g.face_key_at(j - 1) >= key)
        {
            return Err("misrouted, duplicate or unordered Lloyd face".into());
        }
        let flux: [f64; 8] = r.floats()?;
        if !flux.iter().all(|v| v.is_finite()) {
            return Err("nonfinite Lloyd flux".into());
        }
        witness.append(|w| PeriodicMhd3::write_witness_flux(w, key, &flux));
    }
    for r in streams {
        r.finish()?;
    }
    Ok(())
}

fn receipt(generation: &[u8; 32], witness: &[u8; 32]) -> Vec<u8> {
    let mut w = Encoder::new();
    w.bytes(generation);
    w.bytes(witness);
    seal(RECEIPT, &w.finish())
}

fn verify(generation: &[u8; 32], packets: &[Vec<u8>]) -> Result<[u8; 32]> {
    let [packet] = packets else {
        return Err("missing Lloyd receipt".into());
    };
    let mut r = Decoder::new(unseal(packet, RECEIPT)?);
    if r.bytes()? != generation {
        return Err("stale Lloyd receipt".into());
    }
    let witness = r.bytes()?.try_into()?;
    r.finish()?;
    Ok(witness)
}

impl Parent {
    pub(in super::super) fn close_lloyd(
        mut sim: PeriodicMhd3,
        map: &CellMap,
        layout: &dyn Exchange,
        rank: usize,
        tick: u32,
        work: &mut Work<'_>,
    ) -> Result<Self> {
        let size = layout.rank_count().get();
        let total = sim.geometry().face_count();
        let setup = (|| -> Result<_> {
            let sweeps = work.sweeps.ok_or("missing Lloyd reduction transport")?;
            let set = map.incident.as_ref().ok_or("missing Lloyd face cut")?;
            if sim.dual.is_some()
                || size > i32::MAX as usize
                || rank >= size
                || map.owner.len() != sim.geometry().cells().len()
                || if work.gas_halo.is_some() {
                    sim.state.len() != map.global.len() || sim.staged.closing.is_none()
                } else {
                    sim.state.len() != map.owner.len()
                }
                || map.owner.iter().any(|&r| r >= size)
                || sim.staged.face_rows.len() != set.ordinals.len()
                || !sim.staged.face_flux.is_empty()
                || total == 0
                || set.ordinals.last().is_some_and(|&j| j >= total)
                || set.ordinals.windows(2).any(|p| p[0] >= p[1])
            {
                return Err("invalid Lloyd close inputs".into());
            }
            // Bind the native state, rate commitment, clock and actual
            // post-migration owners before collecting the flux blocks.
            let mut cut = Encoder::new();
            cut.usize(size);
            cut.u64(u64::from(tick));
            // Agree the number of collective rounds before entering them.
            cut.usize(total);
            cut.usize(FACES_PER_BLOCK);
            let image = if let Some(rates) = &sim.staged.closing {
                let n = if rates.owner_witness {
                    if work.field_key.is_none()
                        || !map.global.iter().copied().eq(map
                            .owner
                            .iter()
                            .enumerate()
                            .filter_map(|(i, &r)| (r == rank).then_some(i)))
                    {
                        return Err("incomplete synchronized cell owners".into());
                    }
                    cut.bytes(b"owner-cell-witness-v1");
                    cut.usize(map.owner.len());
                    cut.usize(cells::WIDTH);
                    map.global.len()
                } else if rank == WRITER {
                    map.owner.len()
                } else {
                    0
                };
                if !work.owner_parent
                    || sim.epoch.support.support_ordinals().is_none()
                    || sim.staged.raw.len() != n
                    || sim.staged.chi.len() != n
                    || sim.staged.defect.len() != n
                {
                    return Err("invalid transient Lloyd rate storage".into());
                }
                // The native witness requires all rate and flux rows. Until
                // the writer has both, agree on their inputs and sealed hashes.
                let mut prefix = Encoder::new();
                prefix.bytes(&rates.commitment);
                prefix.bytes(
                    &sim.epoch
                        .magnetic
                        .rates
                        .cells_and_faces()
                        .trajectory_digest(),
                );
                prefix.usize(sim.closure.auxiliary.intervals());
                prefix.floats(&sim.closure.bulk);
                prefix.float(sim.staged.timestep_limit);
                if let Some(key) = work.field_key {
                    let expected = if !rates.owner_witness && rank == WRITER {
                        map.owner.len()
                    } else {
                        map.global.len()
                    };
                    if work.gas_halo.is_none() || sim.closure.b.len() != expected {
                        return Err("wrong synchronized field storage".into());
                    }
                    prefix.bytes(b"owner-close-field-v1");
                    prefix.bytes(&key);
                } else {
                    for b in &sim.closure.b {
                        prefix.floats(b);
                    }
                }
                let key = digest(&[b"lloyd-rate-prefix-v1", &prefix.finish()]);
                if work.gas_halo.is_some() {
                    // The rate commitment already binds the owner gas
                    // digests, fields, path and cut. Native rows are
                    // encoded at their producers only after the receipt.
                    sim.parent_header(key)?.image(&[], &[])
                } else {
                    let (header, records) = sim.parent_sections_with_witness(key)?;
                    header.image(&[], &records)
                }
            } else {
                sim.checkpoint_bytes(&[])?
            };
            let generation = mhd_io::digest_rows(
                &[b"lloyd-close-intervals-v1", &image, &cut.finish()],
                &map.owner,
                |w, &owner| w.usize(owner),
            );
            Ok((generation, set, sweeps))
        })();
        let (generation, set, sweeps) = agree(layout, setup)?;
        layout.agree_bytes(&generation)?;
        let owned = sim.staged.closing.as_ref().is_some_and(|c| c.owner_witness);
        let mut witness = (rank == WRITER).then(|| {
            if owned {
                sim.start_cell_witness()
            } else {
                sim.start_flux_witness()
            }
        });
        if owned {
            let route = cells::Route {
                layout,
                sweeps,
                rank,
                tick,
                generation: &generation,
            };
            let inventory = route.stream(&sim, map, &mut witness)?;
            if let Some(p) = &mut work.profile {
                p.close_cell_blocks = Some(inventory);
            }
        }
        let mut own = 0;
        let mut received = 0;
        let mut peak_rows = 0;
        let mut peak_bytes = 0;
        let mut offset = 0;
        for start in (0..total).step_by(FACES_PER_BLOCK) {
            let range = start..total.min(start + FACES_PER_BLOCK);
            let key = interval_key(&generation, &range);
            let end = offset + set.ordinals[offset..].partition_point(|&j| j < range.end);
            let rows = set.ordinals[offset..end]
                .iter()
                .copied()
                .zip(sim.staged.face_rows[offset..end].iter().copied())
                .filter(|&(j, _)| map.owner[sim.geometry().face_endpoints_at(j).left] == rank);
            offset = end;
            let count = rows.clone().count();
            own += count;
            let local = block(rank, &key, rows);
            let (bytes, live) = deliver_interval(layout, sweeps, rank, local, |incoming| {
                let writer = witness.as_mut().ok_or("missing Lloyd flux writer")?;
                append_interval(
                    sim.geometry(),
                    &map.owner,
                    range.clone(),
                    &key,
                    incoming,
                    writer,
                )
            })?;
            received += bytes;
            peak_bytes = peak_bytes.max(live);
            peak_rows = peak_rows.max(if rank == WRITER { range.len() } else { count });
        }
        sim.staged.face_rows = Vec::new();
        let expected = witness.map(RowDigest::finish);
        let packets = layout.exchange(&[WRITER], &|_| {
            Ok(receipt(
                &generation,
                &expected.ok_or("wrong Lloyd receipt producer")?,
            ))
        })?;
        let verified = verify(&generation, &packets).and_then(|value| {
            if expected.is_some_and(|w| w != value) {
                return Err("changed Lloyd receipt".into());
            }
            Ok(value)
        });
        let witness = agree(layout, verified)?;
        layout.agree_bytes(&witness)?;
        if let Some(p) = &mut work.profile {
            p.close_flux_blocks = Some([total.div_ceil(FACES_PER_BLOCK), peak_rows, peak_bytes]);
            p.close_fluxes = Some([
                own,
                if rank == WRITER { total - own } else { 0 },
                total,
                received,
            ]);
        }
        let owners = sim
            .epoch
            .support
            .support_ordinals()
            .map(|_| map.owner.clone().into_boxed_slice());
        let keep_rows = work.owner_parent && owners.is_some();
        let parent = Self::Restage(Box::new(sim), witness, owners);
        if keep_rows {
            return parent.retain_rows(layout, rank, map, work);
        }
        Ok(parent)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::moving3::local_steps::moving_tests::cloud;
    use parallel::layout::LocalLayout;
    use std::{cell::Cell, num::NonZeroUsize};

    #[test]
    fn lloyd_flux_blocks_require_the_exact_cut_clock_and_coverage() -> Result<()> {
        let sim = cloud(false, true)?;
        let g = sim.geometry();
        let owners: Vec<_> = (0..g.cells().len()).map(|i| 2 * (i % 2)).collect();
        let key = [13; 32];
        let parts: Vec<Vec<_>> = (0..3)
            .map(|rank| {
                g.faces()
                    .iter()
                    .enumerate()
                    .filter(|(_, f)| owners[f.left as usize] == rank)
                    .map(|(j, f)| (j, sim.staged.face_flux[&f.key]))
                    .collect()
            })
            .collect();
        assert!(parts[1].is_empty() && parts[0].len() > 1 && !parts[2].is_empty());
        let blocks: Vec<_> = parts
            .iter()
            .enumerate()
            .map(|(rank, p)| block(rank, &key, p.iter().copied()))
            .collect();
        let join = |key: &[u8; 32], blocks: &[Vec<u8>]| -> Result<_> {
            let mut witness = sim.start_flux_witness();
            append_interval(g, &owners, 0..g.faces().len(), key, blocks, &mut witness)?;
            Ok(witness.finish())
        };
        assert_eq!(join(&key, &blocks)?, sim.derived_witness());
        // The middle rank is empty and must still contribute its envelope.
        let balance = |received: &[Vec<u8>]| {
            let mut total = [0; 17];
            for (rank, sent) in blocks.iter().enumerate() {
                let b = delivery_balance(
                    flux_words(sent),
                    true,
                    if rank == WRITER { received } else { &[] },
                );
                for (sum, v) in total.iter_mut().zip(b) {
                    *sum += v;
                }
            }
            total
        };
        assert_eq!(balance(&blocks), [0; 17]);
        assert_eq!(delivery_balance([0; 16], false, &[])[0], 1);
        let mut changed = blocks.clone();
        let mut rows = parts[2].clone();
        let first = &mut rows[0].1[0];
        *first = f64::from_bits(first.to_bits() ^ 1);
        changed[2] = block(2, &key, rows.into_iter());
        // Valid seal, route, order, finite values and full coverage alone
        // accept a different flux. The original producers disagree.
        assert_ne!(join(&key, &changed)?, sim.derived_witness());
        assert_ne!(balance(&changed), [0; 17]);
        assert!(join(&[4; 32], &blocks).is_err());
        let mut bad = blocks.clone();
        bad.swap(0, 2);
        assert!(join(&key, &bad).is_err());
        bad = blocks.clone();
        bad[0][31] ^= 4;
        assert!(join(&key, &bad).is_err());
        for change in 0..6 {
            let mut rows = parts[0].clone();
            match change {
                0 => {
                    rows.pop();
                }
                1 => rows[0] = rows[1],
                2 => rows[0] = parts[2][0],
                3 => rows[0].0 = g.faces().len(),
                4 => rows[0].1[6] = f64::NAN,
                _ => rows.swap(0, 1),
            }
            bad[0] = block(0, &key, rows.into_iter());
            assert!(join(&key, &bad).is_err());
        }
        let receipt = receipt(&key, &[4; 32]);
        assert_eq!(verify(&key, std::slice::from_ref(&receipt))?, [4; 32]);
        assert!(verify(&[16; 32], &[receipt]).is_err());
        assert!(verify(&key, &[]).is_err());
        Ok(())
    }

    #[test]
    fn lloyd_intervals_match_dense_witness_and_reject_stale_empty_packets() -> Result<()> {
        let mut sim = cloud(true, true)?;
        let total = sim.geometry().faces().len();
        assert!(total > FACES_PER_BLOCK);
        for (i, flux) in sim.staged.face_flux.values_mut().enumerate() {
            flux[7] = if i % 2 == 0 { -0. } else { 0. };
        }
        let g = sim.geometry();
        let owners: Vec<_> = (0..g.cells().len()).map(|i| (i % 2) * 2).collect();
        for width in [1, 37, FACES_PER_BLOCK, total] {
            let mut witness = sim.start_flux_witness();
            let mut prior = None;
            for start in (0..total).step_by(width) {
                let range = start..total.min(start + width);
                let key = interval_key(&[37; 32], &range);
                let mut blocks: Vec<_> = (0..3)
                    .map(|rank| {
                        let rows = range.clone().filter_map(|j| {
                            let f = &g.faces()[j];
                            (owners[f.left as usize] == rank)
                                .then(|| (j, sim.staged.face_flux[&f.key]))
                        });
                        block(rank, &key, rows)
                    })
                    .collect();
                append_interval(g, &owners, range.clone(), &key, &blocks, &mut witness)?;
                let current = std::mem::take(&mut blocks[1]);
                if let Some(stale) = prior.replace(current) {
                    let mut trial = sim.start_flux_witness();
                    assert!(
                        append_interval(g, &owners, range.clone(), &key, &blocks, &mut trial)
                            .is_err()
                    );
                    blocks[1] = stale;
                    assert!(append_interval(g, &owners, range, &key, &blocks, &mut trial).is_err());
                }
            }
            assert_eq!(witness.finish(), sim.derived_witness());
        }
        Ok(())
    }

    struct Fault(Cell<bool>);
    impl parallel::reduction::Reductions for Fault {
        fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N] {
            LocalLayout(self.ranks()).sum_words(local)
        }
        fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
            LocalLayout(self.ranks()).maxima(local)
        }
        fn broadcast_row(&self, owner: usize, row: &mut [f64]) {
            LocalLayout(self.ranks()).broadcast_row(owner, row)
        }
    }

    impl Layout for Fault {
        fn rank(&self) -> usize {
            0
        }
        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::MIN
        }
        fn packets<F>(
            &self,
            owners: &[usize],
            compute: F,
        ) -> std::result::Result<Vec<Vec<u8>>, String>
        where
            F: Fn(usize) -> std::result::Result<Vec<u8>, String> + Send + Sync,
        {
            let mut rows = LocalLayout(self.ranks()).packets(owners, compute)?;
            if self.0.get() && rows.len() == 1 && unseal(&rows[0], RECEIPT).is_ok() {
                self.0.set(false);
                rows[0][23] ^= 1;
            }
            Ok(rows)
        }
    }

    #[test]
    fn lloyd_close_rollback_retry_and_restart_match_serial() -> Result<()> {
        let layout = Fault(Cell::new(false));
        let cap = 1. / 512.;
        let motion = MeshMotion3::Planes(LloydConfig3 {
            iterations: 1,
            sound_speed_fraction: Some(0.1),
        });
        let start = || {
            MovingSteps3::new(cloud(false, true)?, motion, cap * 2., cap, 100_000)?
                .with_cell_step_caps(
                    (0..64)
                        .map(|i| if i % 4 < 2 { cap / 2. } else { cap })
                        .collect(),
                )
        };
        let mut serial = start()?;
        let mut run = start()?
            .distribute_partitioned_gas(&layout, None)?
            .with_owner_rollback::<true>()?;
        assert!(run.enable_lloyd_close()?);
        let meta = b"close\0";
        let mut windows = 0;
        let mut retried = false;
        while !serial.is_finished() {
            let before = serial.checkpoint_bytes(meta)?;
            if windows == 1 && !retried {
                // Reject the whole second window after the first compact
                // parent has been captured by the new opening owners.
                layout.0.set(true);
                let mut rejected = false;
                for _ in 0..16 {
                    match run.advance() {
                        Ok(step) => assert!(!step.event.synchronized),
                        Err(_) => {
                            rejected = true;
                            break;
                        }
                    }
                }
                assert!(rejected && !layout.0.get());
                assert_eq!(run.checkpoint_bytes(meta)?, before);
                assert!(run.resident_parent().is_some());
                retried = true;
            }
            let expected = serial.advance()?;
            let (got, profile) = run.advance_profiled(None)?;
            assert_eq!(got, expected);
            let image = serial.checkpoint_bytes(meta)?;
            assert_eq!(run.checkpoint_bytes(meta)?, image);
            assert_eq!(run.checkpoint_on_rank(meta, 0)?.as_ref(), Some(&image));
            if got.event.synchronized {
                windows += 1;
                let n = got.event.committed_faces;
                assert_eq!(profile.close_fluxes, Some([n, 0, n, 0]));
                assert!(run.resident_parent().is_none());
                let (time, g, b) = run.closed_field().unwrap();
                assert_eq!(time, got.event.time);
                assert_eq!(g.faces().len(), n);
                assert_eq!(b, serial.synchronized().field());
                let (replay, tag) = MovingSteps3::from_checkpoint(&image)?;
                assert_eq!(tag, meta);
                assert_eq!(replay.checkpoint_bytes(meta)?, image);
            } else {
                assert!(run.closed_field().is_none() && profile.close_fluxes.is_none());
            }
        }
        assert!(run.is_finished() && windows == 2 && retried);
        Ok(())
    }
}
