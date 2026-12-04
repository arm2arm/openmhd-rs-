mod halo;
use mhd_io::{Decoder, Encoder, digest};
use mhd_parallel::halo::{HaloPlan, HaloRows};
use mhd_parallel::{RankTeam, layout::Layout, map_indexed};
use mpi::{
    Count,
    datatype::{Partition, PartitionMut},
    topology::SimpleCommunicator,
    traits::*,
};
use std::{cell::Cell, num::NonZeroUsize, time::Instant};

/// MPI on the initialization thread, with rank-owned numerical work on a Rayon team.
pub struct MpiLayout<'a> {
    world: &'a SimpleCommunicator,
    pub team: RankTeam,
    sparse: bool,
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
            traffic: Default::default(),
            bytes_received: Cell::new(0),
            work: Cell::new(0),
            exchange_seconds: Cell::new(0.),
        }
    }
    pub fn sparse_halos(&self) -> bool {
        self.sparse
    }
    fn agree_bytes(&self, input: &[u8]) -> Result<(), String> {
        let hash = digest(&[input]);
        let mut hashes = vec![0u8; 32 * self.ranks().get()];
        self.world.all_gather_into(&hash[..], &mut hashes[..]);
        if hashes.chunks_exact(32).any(|h| h != hash) {
            return Err("MPI ranks disagree on the input generation or work ownership".into());
        }
        Ok(())
    }
    fn exchange(&self, send: &[u8]) -> Result<Vec<Vec<u8>>, String> {
        self.exchange_packets(send, false)?
            .ok_or_else(|| "missing all-rank exchange".into())
    }
    fn exchange_packets(
        &self,
        send: &[u8],
        root_only: bool,
    ) -> Result<Option<Vec<Vec<u8>>>, String> {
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
        let root = self.world.process_at_rank(0);
        if root_only && self.rank() != 0 {
            root.gather_varcount_into(send);
            self.exchange_seconds
                .set(self.exchange_seconds.get() + start.elapsed().as_secs_f64());
            return Ok(None);
        }
        let mut bytes = vec![0u8; end as usize];
        {
            let mut target = PartitionMut::new(&mut bytes[..], &counts[..], &offsets[..]);
            if root_only {
                root.gather_varcount_into_root(send, &mut target);
            } else {
                self.world.all_gather_varcount_into(send, &mut target);
            }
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
        Ok(Some(result))
    }

    fn compute_packets<F>(
        &self,
        owners: &[usize],
        compute: F,
        root_only: bool,
    ) -> Result<Option<Vec<Vec<u8>>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Sync + Send,
    {
        // Check the collective plan before a rank can exit early on bad ownership.
        let mut plan = Encoder::new();
        plan.boolean(root_only);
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
        let body = self.encode_local_packets(&local, compute);
        let messages = self.exchange_packets(&body, root_only)?;
        let result = messages
            .map(|messages| decode_packets(owners, messages))
            .transpose();
        if root_only {
            self.agree_result(result)
        } else {
            result
        }
    }

    fn encode_local_packets<F>(&self, local: &[usize], compute: F) -> Vec<u8>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Sync + Send,
    {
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
        msg.finish()
    }
}

fn decode_packets(owners: &[usize], messages: Vec<Vec<u8>>) -> Result<Vec<Vec<u8>>, String> {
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

impl Layout for MpiLayout<'_> {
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
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        self.compute_packets(owners, compute, false)?
            .ok_or_else(|| "missing all-rank owner packets".into())
    }
    fn packets_to_root<F>(
        &self,
        owners: &[usize],
        compute: F,
    ) -> Result<Option<Vec<Vec<u8>>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        self.compute_packets(owners, compute, true)
    }
    fn owned_packets_to_root<F>(
        &self,
        count: usize,
        local: &[usize],
        owners_at_root: Option<&[usize]>,
        compute: F,
    ) -> Result<Option<Vec<Vec<u8>>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Sync + Send,
    {
        let rank = self.rank();
        let ranks = self.ranks().get();
        let valid_root = match owners_at_root {
            Some(owners) => rank == 0 && owners.len() == count && owners.iter().all(|&r| r < ranks),
            None => rank != 0,
        };
        let valid = valid_root
            && local.last().is_none_or(|&i| i < count)
            && local.windows(2).all(|pair| pair[0] < pair[1]);
        let mut plan = Encoder::new();
        plan.string("openmhd-owned-packets-to-root-v1");
        plan.usize(count);
        plan.boolean(valid);
        let agreement = self.agree(&plan.finish());
        if !valid {
            return Err("invalid rank-local packet ownership".into());
        }
        agreement?;

        let body = self.encode_local_packets(local, compute);
        let messages = self.exchange_packets(&body, true)?;
        let result = match (owners_at_root, messages) {
            (Some(owners), Some(messages)) => decode_packets(owners, messages).map(Some),
            (None, None) => Ok(None),
            _ => Err("rank-local packet gather completed at the wrong rank".into()),
        };
        self.agree_result(result)
    }
    fn packet_from_root<F>(&self, prepare: F) -> Result<Vec<u8>, String>
    where
        F: FnOnce() -> Result<Vec<Vec<u8>>, String>,
    {
        let rank = self.rank();
        let prepared = if rank == 0 {
            prepare()
                .and_then(|packets| {
                    if packets.len() != self.ranks().get() {
                        return Err("expected one root packet per MPI rank".into());
                    }
                    let mut counts = Vec::with_capacity(packets.len());
                    let mut offsets = Vec::with_capacity(packets.len());
                    let mut total: Count = 0;
                    for packet in &packets {
                        let count = Count::try_from(packet.len())
                            .map_err(|_| "root packet exceeds MPI_Count range")?;
                        counts.push(count);
                        offsets.push(total);
                        total = total
                            .checked_add(count)
                            .ok_or("root distribution exceeds MPI_Scatterv count range")?;
                    }
                    let mut bytes = Vec::new();
                    bytes
                        .try_reserve_exact(total as usize)
                        .map_err(|_| "root packet distribution allocation failed")?;
                    for packet in packets {
                        bytes.extend(packet);
                    }
                    Ok((bytes, counts, offsets))
                })
                .map(Some)
        } else {
            Ok(None)
        };
        let start = Instant::now();
        let root = self.world.process_at_rank(0);
        let mut ready = i32::from(prepared.is_ok());
        root.broadcast_into(&mut ready);
        let prepared = prepared?;
        if ready == 0 {
            return Err("MPI root could not prepare the rank packets".into());
        }

        let mut count: Count = 0;
        if let Some((_, counts, _)) = &prepared {
            root.scatter_into_root(&counts[..], &mut count);
        } else {
            root.scatter_into(&mut count);
        }
        let mut bytes = vec![0u8; count as usize];
        if let Some((send, counts, offsets)) = &prepared {
            let partition = Partition::new(&send[..], &counts[..], &offsets[..]);
            root.scatter_varcount_into_root(&partition, &mut bytes[..]);
        } else {
            root.scatter_varcount_into(&mut bytes[..]);
            self.bytes_received
                .set(self.bytes_received.get() + count as u64);
        }
        self.exchange_seconds
            .set(self.exchange_seconds.get() + start.elapsed().as_secs_f64());
        Ok(bytes)
    }
}
