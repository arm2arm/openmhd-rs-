//! The producer of a Riemann problem need not own either adjacent cell.
//! Deliver one result per distinct recipient, yet preserve both incidences.
mod writer;

use super::stencil::FaceDelivery;
use super::{FaceRateSample, OperatorMesh3, RawPotentialRate3, Result, Vec3, distributed};
use mhd_io::{Decoder, Encoder};
use moving_mesh::parallel::{
    halo::{FaceRoutes, HaloPlan, HaloRows, PeerPlan, RepeatedRows},
    layout::{Exchange, Layout},
};
use std::collections::BTreeMap;

/// Canonical face ordinals in this rank's compact sample array. The rank
/// owning the left endpoint is responsible for serializing a shared sample.
#[derive(Debug)]
pub(in super::super) struct Incident {
    pub ordinals: Vec<usize>,
    slots: moving_mesh::parallel::ordinals::OrdinalIndex,
    left: BTreeMap<usize, Vec<usize>>,
}

impl Incident {
    pub fn new(ends: &[[usize; 2]], owner: &[usize], rank: usize) -> Result<Self> {
        Self::from_faces(ends.iter().copied().map(Ok), owner, rank)
    }

    /// The opening geometry already streams the two cell ordinals in
    /// face order. Keep no second catalogue of remote endpoints.
    pub fn from_faces(
        ends: impl IntoIterator<Item = Result<[usize; 2]>>,
        owner: &[usize],
        rank: usize,
    ) -> Result<Self> {
        let mut ordinals = Vec::new();
        let mut left = BTreeMap::<usize, Vec<usize>>::new();
        let mut count = 0;
        for (j, pair) in ends.into_iter().enumerate() {
            let [l, r] = pair?;
            if l >= owner.len() || r >= owner.len() {
                return Err("unknown incident face endpoint".into());
            }
            if owner[l] == rank {
                left.entry(l).or_default().push(j);
            }
            if owner[l] == rank || owner[r] == rank {
                ordinals.push(j);
            }
            count += 1;
        }
        let slots = moving_mesh::parallel::ordinals::OrdinalIndex::new(&ordinals, count)
            .ok_or("unordered incident face ordinals")?;
        Ok(Self {
            ordinals,
            slots,
            left,
        })
    }

    pub fn index_bytes(&self) -> usize {
        self.slots.bytes()
    }

    pub fn left(&self, i: usize) -> &[usize] {
        self.left.get(&i).map_or(&[], Vec::as_slice)
    }
    pub fn slot(&self, j: usize) -> Option<usize> {
        self.slots.get(j)
    }
}

// Ordinal, dyadic tick, flux (8), EMF (3), B (3), signal speed and flags.
type Row = [f64; 19];
const SUMMARY: u64 = 0x4d33414700000004;
const SYNCHRONIZED: u64 = 0x4d33414700000005;
type PacketResult<T> = std::result::Result<T, String>;
type CellRate = (RawPotentialRate3, f64, Vec3, f64);

/// The global list remains the dense and relay reference. A direct
/// rank retains its own jobs, locally retained rows and peer ordinals.
pub(in super::super) enum CellPlan {
    Global(HaloPlan),
    Local(FaceRoutes),
}

/// Object-safe view, confined to this solver. No communicator enters
/// a Rayon closure. Layout's local fallback follows the same routing.
pub(in super::super) trait Transport: Exchange {
    fn local_rank(&self) -> usize;
    fn local_face_routes(&self) -> bool;
    fn deliver_local(
        &self,
        plan: &FaceRoutes,
        solve: &(dyn Fn(usize) -> PacketResult<Row> + Send + Sync),
    ) -> PacketResult<HaloRows<19>>;
    fn writer_values(
        &self,
        ids: &[usize],
        evaluate: &(dyn Fn(usize) -> Result<CellRate> + Send + Sync),
    ) -> Result<Vec<CellRate>>;
    fn peer_vectors(&self) -> bool;
    fn repeat_peers(
        &self,
        stage: &'static str,
        plan: PeerPlan<'_>,
    ) -> PacketResult<Box<dyn RepeatedRows<3> + '_>>;
    fn repeat_vector(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> PacketResult<Box<dyn RepeatedRows<3> + '_>>;
    fn repeat_scalar(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> PacketResult<Box<dyn RepeatedRows<1> + '_>>;
    fn predict_local_potential(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 6]> + Send + Sync),
    ) -> PacketResult<HaloRows<6>>;
    fn predict_potential(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 6]> + Send + Sync),
    ) -> PacketResult<HaloRows<6>>;
    fn predict_local_field(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 5]> + Send + Sync),
    ) -> PacketResult<HaloRows<5>>;
    fn predict_field(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 5]> + Send + Sync),
    ) -> PacketResult<HaloRows<5>>;
    fn closed_vector(
        &self,
        stage: &'static str,
        plan: &CellPlan,
        compute: &(dyn Fn(usize) -> PacketResult<Vec3> + Send + Sync),
    ) -> PacketResult<HaloRows<3>>;
    fn closed_scalar(
        &self,
        plan: &CellPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 1]> + Send + Sync),
    ) -> PacketResult<HaloRows<1>>;
    fn predict_local_gas(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 7]> + Send + Sync),
    ) -> PacketResult<HaloRows<7>>;
    fn predict_gas(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 7]> + Send + Sync),
    ) -> PacketResult<HaloRows<7>>;
    fn ordered(
        &self,
        path: &[usize],
        seed: &[u8],
        step: &moving_mesh::parallel::layout::FoldStep<'_>,
    ) -> PacketResult<Vec<u8>>;
    fn fold_input(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 12]> + Send + Sync),
    ) -> PacketResult<HaloRows<12>>;
    fn local_fold_input(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 12]> + Send + Sync),
    ) -> PacketResult<HaloRows<12>>;
    fn deliver(
        &self,
        plan: &HaloPlan,
        solve: &(dyn Fn(usize) -> PacketResult<Row> + Send + Sync),
    ) -> PacketResult<HaloRows<19>>;
}

impl<L: Layout> Transport for L {
    fn local_face_routes(&self) -> bool {
        Layout::local_face_routes(self)
    }
    fn deliver_local(
        &self,
        plan: &FaceRoutes,
        solve: &(dyn Fn(usize) -> PacketResult<Row> + Send + Sync),
    ) -> PacketResult<HaloRows<19>> {
        self.face_rows("moving-face", plan, solve)
    }
    fn peer_vectors(&self) -> bool {
        self.peer_halos()
    }
    fn repeat_peers(
        &self,
        stage: &'static str,
        plan: PeerPlan<'_>,
    ) -> PacketResult<Box<dyn RepeatedRows<3> + '_>> {
        self.repeat_peer_halo(stage, plan)
    }
    fn repeat_vector(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> PacketResult<Box<dyn RepeatedRows<3> + '_>> {
        self.repeat_halo(stage, plan)
    }
    fn repeat_scalar(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> PacketResult<Box<dyn RepeatedRows<1> + '_>> {
        self.repeat_halo(stage, plan)
    }
    fn predict_local_potential(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 6]> + Send + Sync),
    ) -> PacketResult<HaloRows<6>> {
        self.face_rows("moving-potential", plan, compute)
    }
    fn predict_potential(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 6]> + Send + Sync),
    ) -> PacketResult<HaloRows<6>> {
        self.halo_rows("moving-potential", plan, compute)
    }
    fn predict_local_field(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 5]> + Send + Sync),
    ) -> PacketResult<HaloRows<5>> {
        self.face_rows("moving-field", plan, compute)
    }
    fn predict_field(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 5]> + Send + Sync),
    ) -> PacketResult<HaloRows<5>> {
        self.halo_rows("moving-field", plan, compute)
    }
    fn local_rank(&self) -> usize {
        self.rank()
    }
    fn writer_values(
        &self,
        ids: &[usize],
        evaluate: &(dyn Fn(usize) -> Result<CellRate> + Send + Sync),
    ) -> Result<Vec<CellRate>> {
        self.with_local_team(|| {
            moving_mesh::parallel::map_indexed(ids.len(), std::num::NonZeroUsize::MIN, |k| {
                evaluate(ids[k])
            })
            .into_iter()
            .collect::<Result<Vec<_>>>()
        })?
    }
    fn closed_vector(
        &self,
        stage: &'static str,
        plan: &CellPlan,
        compute: &(dyn Fn(usize) -> PacketResult<Vec3> + Send + Sync),
    ) -> PacketResult<HaloRows<3>> {
        match plan {
            CellPlan::Global(p) => self.halo_rows(stage, p, compute),
            CellPlan::Local(p) => self.face_rows(stage, p, compute),
        }
    }
    fn closed_scalar(
        &self,
        plan: &CellPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 1]> + Send + Sync),
    ) -> PacketResult<HaloRows<1>> {
        match plan {
            CellPlan::Global(p) => self.halo_rows("moving-closed-phi", p, compute),
            CellPlan::Local(p) => self.face_rows("moving-closed-phi", p, compute),
        }
    }
    fn predict_local_gas(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 7]> + Send + Sync),
    ) -> PacketResult<HaloRows<7>> {
        self.face_rows("moving-gas", plan, compute)
    }
    fn predict_gas(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 7]> + Send + Sync),
    ) -> PacketResult<HaloRows<7>> {
        self.halo_rows("moving-gas", plan, compute)
    }
    fn ordered(
        &self,
        path: &[usize],
        seed: &[u8],
        step: &moving_mesh::parallel::layout::FoldStep<'_>,
    ) -> PacketResult<Vec<u8>> {
        self.ordered_fold(path, seed, step)
    }
    fn fold_input(
        &self,
        plan: &HaloPlan,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 12]> + Send + Sync),
    ) -> PacketResult<HaloRows<12>> {
        self.halo_rows("moving-fold", plan, compute)
    }
    fn local_fold_input(
        &self,
        plan: &FaceRoutes,
        compute: &(dyn Fn(usize) -> PacketResult<[f64; 12]> + Send + Sync),
    ) -> PacketResult<HaloRows<12>> {
        self.face_rows("moving-fold", plan, compute)
    }
    fn deliver(
        &self,
        plan: &HaloPlan,
        solve: &(dyn Fn(usize) -> PacketResult<Row> + Send + Sync),
    ) -> PacketResult<HaloRows<19>> {
        self.halo_rows("moving-face", plan, solve)
    }
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub(in super::super) enum Delivery {
    Faces,
    Stencil,
    Projection,
    Metric,
    Assembly,
    Clipped,
    Window,
    Fitted,
    Linear,
    Potential,
    Synchronized,
    CompactLloyd,
    OwnerProofs,
    LocalLloyd,
}

#[derive(Clone, Copy)]
pub(in super::super) struct Route<'a> {
    pub transport: &'a dyn Transport,
    pub cells: &'a [usize],
    pub incident: &'a Incident,
    pub lloyd_close: bool,
    pub writer_cells: Option<&'a [usize]>,
    pub tick: u32,
    pub stencil: Option<&'a super::stencil::Stencil>,
    pub screen: Option<&'a super::super::projection::Partitioned<'a>>,
}

fn pack(j: usize, tick: u32, solution: distributed::Solution) -> PacketResult<Row> {
    let (flux, target, sample, fallback, dual, donor) = solution;
    if dual.is_some() || flux[5..] != target || fallback > 1 {
        return Err("unsupported routed face solution".into());
    }
    let mut row = [0.; 19];
    row[0] = j as f64;
    row[1] = f64::from(tick);
    row[2..10].copy_from_slice(&flux);
    row[10..13].copy_from_slice(&sample.electromotive);
    row[13..16].copy_from_slice(&sample.magnetic);
    row[16] = sample.max_speed;
    row[17] = fallback as f64;
    row[18] = f64::from(u8::from(donor));
    Ok(row)
}

fn unpack(j: usize, tick: u32, r: Row) -> Result<distributed::Solution> {
    if r[0] != j as f64
        || r[1] != f64::from(tick)
        || !r.iter().all(|v| v.is_finite())
        || r[16] < 0.
        || !r[17..].iter().all(|&x| x == 0. || x == 1.)
    {
        return Err("invalid moving face halo".into());
    }
    Ok((
        r[2..10].try_into().unwrap(),
        r[7..10].try_into().unwrap(),
        FaceRateSample {
            electromotive: r[10..13].try_into().unwrap(),
            magnetic: r[13..16].try_into().unwrap(),
            max_speed: r[16],
        },
        r[17] as usize,
        None,
        r[18] == 1.,
    ))
}

/// These counts are local to the left cell until the cell-rate exchange.
/// A shared face is counted only once irrespective of where it was solved.
#[derive(Clone, Copy, Default)]
pub(super) struct Counts {
    pub solves: usize,
    pub fallback: usize,
}

pub(super) struct CellRates {
    pub raw: Vec<Vec3>,
    pub chi: Vec<f64>,
    pub target: Vec<Vec3>,
    pub limits: Vec<f64>,
    pub counts: Counts,
    pub published: Vec<[f64; 8]>,
}

impl Route<'_> {
    pub(super) fn visit(
        self,
        mesh: &OperatorMesh3,
        solve: impl Fn(usize) -> Result<distributed::Solution> + Send + Sync,
        mut scatter: impl FnMut(usize, Result<distributed::Solution>) -> Result<()>,
    ) -> Result<Vec<Counts>> {
        if self.cells.len() != mesh.cells().len() || mesh.face_count() as u64 > 1 << 53 {
            return Err("incompatible moving face catalogue".into());
        }
        let tick = self.tick;
        let compute = |j| pack(j, tick, solve(j).map_err(|e| e.to_string())?);
        let rows = match self.stencil.map(|s| &s.delivery) {
            Some(FaceDelivery::Local(plan)) => self.transport.deliver_local(plan, &compute)?,
            None if self.transport.local_face_routes() => {
                let ranks = self.transport.rank_count();
                let jobs = distributed::face_owners(mesh, ranks, self.transport.rank_curve())?;
                let rows = mesh.face_endpoints().zip(jobs).map(|(f, job)| {
                    (
                        job,
                        [
                            self.cells[f.left],
                            self.cells[f.right.expect("periodic operator")],
                        ],
                    )
                });
                let plan = FaceRoutes::new(self.transport.local_rank(), ranks.get(), rows)?;
                self.transport.deliver_local(&plan, &compute)?
            }
            delivery => {
                let producers = if let Some(FaceDelivery::Global(jobs)) = delivery {
                    jobs.clone()
                } else {
                    distributed::owners(mesh, self.transport)?
                };
                let plan = HaloPlan::new(
                    producers,
                    mesh.face_endpoints().enumerate().flat_map(|(j, f)| {
                        [
                            (j, self.cells[f.left]),
                            (j, self.cells[f.right.expect("periodic operator")]),
                        ]
                    }),
                )?;
                self.transport.deliver(&plan, &compute)?
            }
        };
        let checked = (|| -> Result<_> {
            if rows.len() != self.incident.ordinals.len() {
                return Err("incomplete moving face halo".into());
            }
            let mut counts = vec![Counts::default(); self.cells.len()];
            for ((j, row), &expected) in rows.into_iter().zip(&self.incident.ordinals) {
                if j != expected {
                    return Err("misrouted moving face halo".into());
                }
                let solution = unpack(j, tick, row)?;
                let c = &mut counts[mesh.endpoints_at(j).left];
                c.solves += 1 + usize::from(solution.5);
                c.fallback += solution.3;
                scatter(j, Ok(solution))?;
            }
            Ok(counts)
        })();
        // A bad local payload must stop peers before their next collective.
        self.transport.agree_bytes(&[u8::from(checked.is_ok())])?;
        checked
    }

    fn local(
        self,
        ids: &[usize],
        counts: &[Counts],
        evaluate: impl Fn(usize) -> Result<(RawPotentialRate3, f64, Vec3, f64)> + Send + Sync,
    ) -> Result<CellRates> {
        let local = (|| -> Result<_> {
            let values = self
                .writer_cells
                .map(|_| self.transport.writer_values(ids, &evaluate))
                .transpose()?;
            let mut rows = CellRates {
                raw: Vec::with_capacity(ids.len()),
                chi: Vec::with_capacity(ids.len()),
                limits: Vec::with_capacity(ids.len()),
                target: Vec::with_capacity(ids.len()),
                counts: Counts::default(),
                published: Vec::new(),
            };
            for (k, &i) in ids.iter().enumerate() {
                let (rate, chi, target, bound) = match &values {
                    Some(v) => v[k],
                    None => evaluate(i)?,
                };
                let a = rate.combine(rate.transport);
                let left = self.incident.left(i).len();
                if !a
                    .iter()
                    .chain(&target)
                    .chain([&chi, &bound])
                    .all(|x| x.is_finite())
                    || bound <= 0.
                    || !(left..=2 * left).contains(&counts[i].solves)
                    || counts[i].fallback > left
                {
                    return Err("invalid moving owner rate".into());
                }
                rows.raw.push(a);
                rows.chi.push(chi);
                rows.limits.push(bound);
                rows.target.push(target);
                rows.counts.solves += counts[i].solves;
                rows.counts.fallback += counts[i].fallback;
            }
            Ok(rows)
        })();
        self.transport.agree_bytes(&[u8::from(local.is_ok())])?;
        local
    }

    /// One clock and diagnostics record per rank. Neither the per-cell
    /// target nor the cleaning rate is needed by a non-owner.
    pub(super) fn partial(
        self,
        ids: &[usize],
        counts: &[Counts],
        evaluate: impl Fn(usize) -> Result<CellRate> + Send + Sync,
    ) -> Result<(CellRates, f64)> {
        let mut rows = self.local(ids, counts, evaluate)?;
        let tick = self.tick;
        let ranks: Vec<_> = (0..self.transport.rank_count().get()).collect();
        let data = self.transport.exchange(&ranks, &|rank| {
            let mut w = Encoder::new();
            w.usize(rank);
            w.u64(u64::from(tick));
            w.usize(rows.limits.len());
            w.usize(rows.counts.solves);
            w.usize(rows.counts.fallback);
            w.float(rows.limits.iter().copied().fold(f64::MAX, f64::min));
            Ok(mhd_io::seal(SUMMARY, &w.finish()))
        })?;
        let checked = (|| -> Result<_> {
            if data.len() != ranks.len() {
                return Err("missing moving rate summary".into());
            }
            let mut bound = f64::MAX;
            let mut counts = Counts::default();
            let mut size = vec![0; ranks.len()];
            for &r in self.cells {
                size[r] += 1;
            }
            for (i, p) in data.iter().enumerate() {
                let mut r = Decoder::new(mhd_io::unseal(p, SUMMARY)?);
                if r.usize()? != i || r.u64()? != u64::from(tick) || r.usize()? != size[i] {
                    return Err("bad rate summary identity".into());
                }
                counts.solves = counts
                    .solves
                    .checked_add(r.usize()?)
                    .ok_or("solve count overflow")?;
                counts.fallback = counts
                    .fallback
                    .checked_add(r.usize()?)
                    .ok_or("fallback count overflow")?;
                let dt = r.float()?;
                if !dt.is_finite() || dt <= 0. || (size[i] == 0 && dt != f64::MAX) {
                    return Err("invalid moving timestep summary".into());
                }
                bound = bound.min(dt);
                r.finish()?;
            }
            Ok((counts, bound))
        })();
        self.transport.agree_bytes(&[u8::from(checked.is_ok())])?;
        let (totals, limit) = checked?;
        rows.counts = totals;
        Ok((rows, limit))
    }

    /// The common magnetic projection needs one combined raw rate and one
    /// target per cell. A Lloyd close routes the fluxes separately to
    /// one witness writer. All other keyed parents keep their full maps.
    pub(super) fn collect<const KEYED: bool>(
        self,
        mesh: &OperatorMesh3,
        faces: &[[f64; 8]],
        generation: Option<[u8; 32]>,
        counts: &[Counts],
        evaluate: impl Fn(usize) -> Result<(RawPotentialRate3, f64, Vec3, f64)> + Send + Sync,
    ) -> Result<CellRates> {
        let incident = self.incident;
        let tick = self.tick;
        let publish = KEYED && !self.lloyd_close;
        let packets = self.transport.exchange(self.cells, &|i| {
            let (rate, chi, target, bound) = evaluate(i).map_err(|e| e.to_string())?;
            let mut w = Encoder::new();
            if let Some(key) = generation {
                w.bytes(&key);
            }
            w.usize(i);
            w.u64(u64::from(tick));
            w.floats(&rate.combine(rate.transport));
            w.float(chi);
            w.floats(&target);
            w.float(bound);
            w.usize(counts[i].solves);
            w.usize(counts[i].fallback);
            if publish {
                for &j in incident.left(i) {
                    w.usize(j);
                    w.floats(&faces[incident.slot(j).ok_or("missing outgoing face")?]);
                }
            }
            let body = w.finish();
            Ok(if generation.is_some() {
                mhd_io::seal(SYNCHRONIZED, &body)
            } else {
                body
            })
        })?;
        let n = self.cells.len();
        if packets.len() != n {
            return Err("missing moving rate packet".into());
        }
        let mut left = vec![0usize; n];
        for f in mesh.face_endpoints() {
            left[f.left] += 1;
        }
        let mut out = CellRates {
            raw: Vec::with_capacity(n),
            chi: Vec::with_capacity(n),
            target: Vec::with_capacity(n),
            limits: Vec::with_capacity(n),
            counts: Counts::default(),
            published: if publish {
                vec![[f64::NAN; 8]; mesh.face_count()]
            } else {
                Vec::new()
            },
        };
        for (i, p) in packets.iter().enumerate() {
            let mut r = if let Some(key) = generation {
                let mut r = Decoder::new(mhd_io::unseal(p, SYNCHRONIZED)?);
                if r.bytes()? != key {
                    return Err("wrong synchronized rate generation".into());
                }
                r
            } else {
                Decoder::new(p)
            };
            if r.usize()? != i || r.u64()? != u64::from(tick) {
                return Err("moving rate identity or clock".into());
            }
            let a: Vec3 = r.floats()?;
            let phi = r.float()?;
            let b: Vec3 = r.floats()?;
            let limit = r.float()?;
            let solves = r.usize()?;
            let fallback = r.usize()?;
            if !a
                .iter()
                .chain(&b)
                .chain([&phi, &limit])
                .all(|x| x.is_finite())
                || limit <= 0.
                || !(left[i]..=2 * left[i]).contains(&solves)
                || fallback > left[i]
            {
                return Err("invalid moving cell rate".into());
            }
            out.raw.push(a);
            out.chi.push(phi);
            out.target.push(b);
            out.limits.push(limit);
            out.counts.solves += solves;
            out.counts.fallback += fallback;
            if publish {
                for _ in 0..left[i] {
                    let j = r.usize()?;
                    let row = out
                        .published
                        .get_mut(j)
                        .ok_or("unexpected moving face index")?;
                    if mesh.endpoints_at(j).left != i || !row[0].is_nan() {
                        return Err("duplicate or misowned moving flux".into());
                    }
                    *row = r.floats()?;
                    if !row.iter().all(|x| x.is_finite()) {
                        return Err("nonfinite published moving flux".into());
                    }
                }
            }
            r.finish()?;
        }
        Ok(out)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn incident_slots_deduplicate_endpoints_preserve_images_and_allow_idle_ranks() -> Result<()> {
        let ends = [[1, 1], [0, 2], [0, 2], [1, 2], [3, 0]];
        let cells = [1, 0, 1, 3];
        let first = Incident::new(&ends, &cells, 0)?;
        assert_eq!(first.ordinals, [0, 3]);
        assert_eq!(first.left(1), [0, 3]);
        let second = Incident::new(&ends, &cells, 1)?;
        assert_eq!(second.ordinals, [1, 2, 3, 4]);
        assert_eq!(second.left(0), [1, 2]);
        assert_eq!(second.slot(0), None);
        assert_eq!(second.slot(3), Some(2));
        let idle = Incident::new(&ends, &cells, 2)?;
        assert!(idle.ordinals.is_empty());
        assert_eq!(idle.index_bytes(), 0);
        assert!(Incident::new(&[[0, cells.len()]], &cells, 1).is_err());
        assert!(
            Incident::from_faces([Ok([0, 2]), Err("missing endpoint".into())], &cells, 1).is_err()
        );
        for width in [1, 4, 65, 96] {
            let owners = (0..83).map(|i| (i * 7 + 1) % width).collect::<Vec<_>>();
            let all = (0..519)
                .map(|i| [i % 83, (13 * i + 2) % 83])
                .collect::<Vec<_>>();
            for rank in 0..width {
                let set = Incident::new(&all, &owners, rank)?;
                let expected = all
                    .iter()
                    .enumerate()
                    .filter_map(|(j, &[l, r])| {
                        (owners[l] == rank || owners[r] == rank).then_some(j)
                    })
                    .collect::<Vec<_>>();
                assert_eq!(set.ordinals, expected);
                assert!(set.index_bytes() <= (4 * expected.len()).min(8 * all.len().div_ceil(32)));
                for j in 0..=all.len() {
                    assert_eq!(set.slot(j), expected.binary_search(&j).ok());
                }
            }
        }
        Ok(())
    }
    #[test]
    fn moving_face_payload_rejects_bad_ordinal_clock_flags_and_signal() {
        let mut row = [0.; 19];
        row[0] = 27.;
        row[1] = 128.;
        row[16] = 0.5;
        let sol = unpack(27, 128, row).unwrap();
        assert_eq!(pack(27, 128, sol).unwrap(), row);
        for (i, x) in [
            (0, 13.),
            (1, 127.),
            (3, f64::INFINITY),
            (10, f64::NAN),
            (16, -1.),
            (17, 2.),
            (18, 0.5),
        ] {
            let mut r = row;
            r[i] = x;
            assert!(unpack(27, 128, r).is_err());
        }
    }
}
