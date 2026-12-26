mod direct;
mod domains;
mod halo;
mod ordered;
mod reduction;
use domains::Domains;
use mhd_io::{Decoder, Encoder, digest};
use mhd_parallel::halo::{FaceRoutes, HaloPlan, HaloRows, PeerPlan, RepeatedRows};
use mhd_parallel::{RankTeam, layout::Layout, map_indexed, partition::Curve};
use mpi::{
    Count, collective::SystemOperation, datatype::PartitionMut, topology::SimpleCommunicator,
    traits::*,
};
use std::{cell::Cell, num::NonZeroUsize, time::Instant};

/// MPI on the initialization thread, with rank-owned numerical work on a Rayon team.
pub struct MpiLayout<'a> {
    world: &'a SimpleCommunicator,
    pub team: RankTeam,
    sparse: bool,
    peers: bool,
    curve: Curve,
    domains: Option<Domains>,
    traffic: std::cell::RefCell<std::collections::BTreeMap<String, halo::Traffic>>,
    pub bytes_received: Cell<u64>,
    pub work: Cell<u64>,
    pub exchange_seconds: Cell<f64>,
}
impl<'a> MpiLayout<'a> {
    pub fn new(world: &'a SimpleCommunicator, team: RankTeam, sparse: bool) -> Self {
        Self {
            world,
            team,
            sparse,
            peers: false,
            curve: Curve::Morton,
            domains: None,
            traffic: Default::default(),
            bytes_received: Cell::new(0),
            work: Cell::new(0),
            exchange_seconds: Cell::new(0.),
        }
    }
    /// Use the local row and transpose maps in restricted projection solves.
    /// This mode needs direct sparse delivery. Node relay plans stay global.
    pub fn with_peer_halos(mut self) -> Self {
        self.peers = true;
        self
    }
    pub fn with_curve(mut self, curve: Curve) -> Self {
        self.curve = curve;
        self
    }
    fn agree_bytes(&self, input: &[u8]) -> Result<(), String> {
        // Equal digests have equal largest and smallest words.
        let hash = digest(&[input]);
        let mut words = [0_i64; 16];
        for (k, part) in hash.as_chunks::<4>().0.iter().enumerate() {
            let word = i64::from(u32::from_le_bytes(*part));
            (words[k], words[8 + k]) = (word, -word);
        }
        let mut most = [0_i64; 16];
        self.world
            .all_reduce_into(&words[..], &mut most[..], SystemOperation::max());
        if (0..8).any(|k| most[k] != -most[8 + k]) {
            return Err("MPI ranks disagree on the input generation or work ownership".into());
        }
        Ok(())
    }
    fn exchange(&self, send: &[u8]) -> Result<Vec<Vec<u8>>, String> {
        let start = Instant::now();
        let n = self.ranks().get();
        let mut sizes = vec![0u64; n];
        self.world
            .all_gather_into(&(send.len() as u64), &mut sizes[..]);
        let mut counts = Vec::with_capacity(n);
        let mut offsets = Vec::with_capacity(n);
        let mut end: Count = 0;
        for v in sizes {
            let count =
                Count::try_from(v).map_err(|_| "MPI rank message exceeds MPI_Count range")?;
            offsets.push(end);
            counts.push(count);
            end = end
                .checked_add(count)
                .ok_or("MPI exchange exceeds all-gatherv count range")?;
        }
        let mut bytes = vec![0u8; end as usize];
        {
            let mut target = PartitionMut::new(&mut bytes[..], &counts[..], &offsets[..]);
            self.world.all_gather_varcount_into(send, &mut target);
        }
        let result = offsets
            .iter()
            .zip(counts)
            .map(|(&a, n)| bytes[a as usize..(a + n) as usize].to_vec())
            .collect();
        self.bytes_received
            .set(self.bytes_received.get() + end as u64 - send.len() as u64);
        self.exchange_seconds
            .set(self.exchange_seconds.get() + start.elapsed().as_secs_f64());
        Ok(result)
    }
}
impl Layout for MpiLayout<'_> {
    fn partition_curve(&self) -> Curve {
        self.curve
    }
    fn agree(&self, input: &[u8]) -> Result<(), String> {
        self.agree_bytes(input)
    }
    fn rank(&self) -> usize {
        self.world.rank() as usize
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::new(self.world.size() as usize).unwrap()
    }
    fn with_local_team<T, F>(&self, compute: F) -> Result<T, String>
    where
        T: Send,
        F: FnOnce() -> T + Send,
    {
        Ok(self.team.install(compute))
    }
    fn ordered_fold(
        &self,
        path: &[usize],
        seed: &[u8],
        step: &mhd_parallel::layout::FoldStep<'_>,
    ) -> Result<Vec<u8>, String> {
        self.fold_path(path, seed, step)
    }
    fn peer_messages(&self, out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        self.exchange_direct(out)
    }
    fn peer_halos(&self) -> bool {
        self.peers
    }
    fn local_face_routes(&self) -> bool {
        self.peers && self.sparse && self.domains.is_none()
    }
    fn face_rows<const N: usize, F>(
        &self,
        stage: &str,
        plan: &FaceRoutes,
        compute: F,
    ) -> Result<HaloRows<N>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Send + Sync,
    {
        self.routed_faces(stage, plan, compute)
    }
    fn repeat_peer_halo<const N: usize>(
        &self,
        stage: &'static str,
        plan: PeerPlan<'_>,
    ) -> Result<Box<dyn RepeatedRows<N> + '_>, String> {
        self.repeated_peers(stage, plan)
    }
    fn repeat_halo<const N: usize>(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> Result<Box<dyn RepeatedRows<N> + '_>, String> {
        self.repeated(stage, plan)
    }
    fn halo_rows<const N: usize, F>(
        &self,
        stage: &str,
        plan: &HaloPlan,
        compute: F,
    ) -> Result<HaloRows<N>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Sync + Send,
    {
        self.fixed_halo(stage, plan, compute)
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Sync + Send,
    {
        // Check the collective plan before a rank can exit early on bad ownership.
        let mut plan = Encoder::new();
        for &owner in owners {
            plan.usize(owner);
        }
        self.agree(&plan.finish())?;
        let size = self.ranks().get();
        let rank = self.rank();
        if owners.iter().any(|&r| r >= size) {
            return Err("MPI owner outside communicator".into());
        }
        let local: Vec<_> = owners
            .iter()
            .enumerate()
            .filter_map(|(i, &r)| (r == rank).then_some(i))
            .collect();
        let rows = self
            .team
            .install(|| map_indexed(local.len(), NonZeroUsize::MIN, |j| compute(local[j])));
        self.work.set(self.work.get() + rows.len() as u64);
        let mut msg = Encoder::new();
        msg.usize(rows.len());
        for (&i, row) in local.iter().zip(rows) {
            msg.usize(i);
            match row {
                Ok(body) => {
                    msg.boolean(true);
                    msg.bytes(&body);
                }
                Err(e) => {
                    msg.boolean(false);
                    msg.string(&e);
                }
            }
        }
        let messages = self.exchange(&msg.finish())?;
        let mut assembled: Vec<Option<Result<Vec<u8>, String>>> =
            (0..owners.len()).map(|_| None).collect();
        for (source, body) in messages.iter().enumerate() {
            let mut d = Decoder::new(body);
            let count = d.count(17)?;
            for _ in 0..count {
                let i = d.usize()?;
                if owners.get(i) != Some(&source) || assembled[i].is_some() {
                    return Err("duplicate or misowned MPI row".into());
                }
                let success = d.boolean()?;
                assembled[i] = Some(if success {
                    Ok(d.bytes()?.to_vec())
                } else {
                    Err(d.string()?)
                });
            }
            d.finish()?;
        }
        assembled
            .into_iter()
            .map(|row| row.ok_or_else(|| String::from("missing MPI row"))?)
            .collect()
    }
}
