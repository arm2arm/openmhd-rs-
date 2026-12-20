mod peers;
mod relay;
use super::*;
use mhd_parallel::halo::{HaloPlan, HaloRows};
use mpi::{collective::SystemOperation, datatype::Partition};

#[derive(Default)]
pub(super) struct Traffic {
    calls: u64,
    plans: u64,
    subscriptions: u64,
    validation: u64,
    received: u64,
    full: u64,
    seconds: f64,
    last: [usize; 5],
    face_storage: Option<[usize; 2]>,
    domains: Option<[u64; 4]>,
}

enum Recipients<'a> {
    Global(&'a HaloPlan),
    Local(&'a FaceRoutes),
}

struct FixedDelivery<'a> {
    count: usize,
    local: &'a [usize],
    send: &'a [Vec<usize>],
    recv: &'a [Vec<usize>],
    recipients: Recipients<'a>,
}

/// MPI counts and displacements are in doubles. Check the entire displacement span.
struct Counts {
    sizes: Vec<Count>,
    offsets: Vec<Count>,
    total: usize,
}
impl Counts {
    fn new<const N: usize, T>(rows: &[Vec<T>]) -> Option<Self> {
        let mut end: Count = 0;
        let mut sizes = Vec::with_capacity(rows.len());
        let mut offsets = Vec::with_capacity(rows.len());
        for peer in rows {
            let size = Count::try_from(peer.len().checked_mul(N)?).ok()?;
            offsets.push(end);
            sizes.push(size);
            end = end.checked_add(size)?;
        }
        Some(Self {
            sizes,
            offsets,
            total: end as usize,
        })
    }
}
impl MpiLayout<'_> {
    fn record_plan(&self, stage: &str, subscriptions: usize, validation: u64) {
        let mut log = self.traffic.borrow_mut();
        let t = log.entry(stage.to_owned()).or_default();
        t.plans += 1;
        t.subscriptions += subscriptions as u64;
        t.validation += validation;
    }

    /// Plans, directed subscriptions processed, extra peer validation
    /// bytes, successful payload calls, received payload bytes and MPI time.
    pub fn halo_profile(&self, stage: &str) -> ([u64; 5], f64) {
        self.traffic.borrow().get(stage).map_or(([0; 5], 0.), |t| {
            (
                [t.plans, t.subscriptions, t.validation, t.calls, t.received],
                t.seconds,
            )
        })
    }

    /// Last sparse exchange: catalogue, locally produced, kept on producer,
    /// received from peers and sent to peers, all in rows.
    pub fn last_sparse_rows(&self, stage: &str) -> Option<[usize; 5]> {
        if !self.sparse {
            return None;
        }
        self.traffic.borrow().get(stage).map(|t| t.last)
    }
    /// Heap capacity of the last local face route and a conservative
    /// lower bound for the old owner array and per-face vector headers.
    pub fn last_face_storage(&self) -> Option<[usize; 2]> {
        self.traffic.borrow().get("moving-face")?.face_storage
    }

    /// Last mixed potential delivery, with the same conservative header
    /// bound as the face plan. The former recipient elements are extra.
    pub fn last_potential_storage(&self) -> Option<[usize; 2]> {
        self.traffic.borrow().get("moving-potential")?.face_storage
    }

    /// Current producer and peer list sizes for a direct cell exchange.
    pub fn last_cell_storage(&self, stage: &str) -> Option<[usize; 2]> {
        self.traffic.borrow().get(stage)?.face_storage
    }

    /// Cumulative successful exchanges for one stage, including idle calls.
    pub fn halo_calls(&self, stage: &str) -> u64 {
        self.traffic.borrow().get(stage).map_or(0, |t| t.calls)
    }
    /// Cumulative successful repeated-vector bytes. Direct and unique
    /// cross-domain sends, actual cross-domain receives, forwarded receives.
    pub fn vector_bytes(&self, stage: &str) -> Option<[u64; 4]> {
        self.traffic.borrow().get(stage)?.domains
    }
    pub fn report_halos(&self) {
        for (stage, t) in self.traffic.borrow().iter() {
            eprintln!(
                "openmhd-halo rank={} stage={stage} mode={} calls={} payload_bytes={} full_bytes={} payload_seconds={:.9}",
                self.rank(),
                if self.sparse { "sparse" } else { "full" },
                t.calls,
                t.received,
                t.full,
                t.seconds
            );
        }
    }

    fn check_plan<const N: usize>(&self, stage: &str, plan: &HaloPlan) -> Result<(), String> {
        let ranks = self.ranks().get();
        let mut identity = Encoder::new();
        identity.string(stage);
        identity.boolean(self.sparse);
        identity.boolean(self.domains.is_some());
        if let Some(d) = &self.domains {
            identity.boolean(d.forward);
        }
        identity.usize(N);
        identity.usize(plan.owners().len());
        for (i, &owner) in plan.owners().iter().enumerate() {
            identity.usize(owner);
            identity.usize(plan.receivers(i).len());
            for &peer in plan.receivers(i) {
                identity.usize(peer);
            }
        }
        self.agree_bytes(&identity.finish())?;
        plan.validate(ranks)?;
        if N == 0 {
            return Err("halo row width must be positive".into());
        }
        Ok(())
    }

    pub(super) fn fixed_halo<const N: usize, F>(
        &self,
        stage: &str,
        plan: &HaloPlan,
        compute: F,
    ) -> Result<HaloRows<N>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Sync + Send,
    {
        let rank = self.rank();
        let ranks = self.ranks().get();
        self.check_plan::<N>(stage, plan)?;
        let local: Vec<_> = plan
            .owners()
            .iter()
            .enumerate()
            .filter_map(|(i, &o)| (o == rank).then_some(i))
            .collect();
        let mut send = vec![Vec::new(); ranks];
        let mut recv = vec![Vec::new(); ranks];
        for (i, &owner) in plan.owners().iter().enumerate() {
            if !self.sparse {
                recv[owner].push(i);
            } else if owner == rank {
                for &peer in plan.receivers(i) {
                    if peer != rank {
                        send[peer].push(i);
                    }
                }
            } else if plan.wanted(i, rank) {
                recv[owner].push(i);
            }
        }
        let plan = FixedDelivery {
            count: plan.owners().len(),
            local: &local,
            send: &send,
            recv: &recv,
            recipients: Recipients::Global(plan),
        };
        self.transfer(stage, plan, compute)
    }

    pub(super) fn routed_faces<const N: usize, F>(
        &self,
        stage: &str,
        plan: &FaceRoutes,
        compute: F,
    ) -> Result<HaloRows<N>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Sync + Send,
    {
        let valid = self.local_face_routes()
            && N > 0
            && plan.rank() == self.rank()
            && plan.send().len() == self.ranks().get();
        let mut identity = Encoder::new();
        identity.string("local-moving-faces-v1");
        identity.string(stage);
        identity.boolean(valid);
        identity.usize(N);
        identity.usize(plan.count());
        identity.bytes(plan.signature());
        self.agree_bytes(&identity.finish())?;
        if !valid {
            return Err("invalid moving-face delivery layout".into());
        }
        let plan = FixedDelivery {
            count: plan.count(),
            local: plan.local(),
            send: plan.send(),
            recv: plan.recv(),
            recipients: Recipients::Local(plan),
        };
        self.transfer(stage, plan, compute)
    }

    fn transfer<const N: usize, F>(
        &self,
        stage: &str,
        plan: FixedDelivery<'_>,
        compute: F,
    ) -> Result<HaloRows<N>, String>
    where
        F: Fn(usize) -> Result<[f64; N], String> + Sync + Send,
    {
        let FixedDelivery {
            local,
            send,
            recv,
            count,
            ..
        } = plan;
        let rank = self.rank();
        let values = self
            .team
            .install(|| map_indexed(local.len(), NonZeroUsize::MIN, |j| compute(local[j])));
        self.work.set(self.work.get() + local.len() as u64);
        // Every rank observes the first failing global ordinal before any payload collective.
        let error = local
            .iter()
            .copied()
            .zip(&values)
            .find_map(|(i, v)| v.as_ref().err().map(|e| (i, e)));
        let mut first = u64::MAX;
        self.world.all_reduce_into(
            &error.map_or(u64::MAX, |(i, _)| i as u64),
            &mut first,
            SystemOperation::min(),
        );
        if first != u64::MAX {
            // A local face plan deliberately has no global owner array.
            // Only the producer of the first failing row reports a message.
            let message = error
                .filter(|(i, _)| *i as u64 == first)
                .map(|(_, e)| format!("{stage} row {first}: {e}"))
                .unwrap_or_default();
            let messages = self.exchange(message.as_bytes())?;
            return Err(messages
                .iter()
                .find(|m| !m.is_empty())
                .map(|m| String::from_utf8_lossy(m).into_owned())
                .unwrap_or_else(|| format!("{stage} row {first} failed")));
        }
        let owned: HaloRows<N> = local
            .iter()
            .copied()
            .zip(values.into_iter().collect::<Result<Vec<_>, _>>()?)
            .collect();
        let outgoing = Counts::new::<N, _>(send);
        let incoming = Counts::new::<N, _>(recv);
        let valid = i32::from(outgoing.is_some() && incoming.is_some());
        let mut all_valid = 0;
        self.world
            .all_reduce_into(&valid, &mut all_valid, SystemOperation::min());
        if all_valid == 0 {
            return Err("halo payload exceeds MPI count range".into());
        }
        let incoming = incoming.expect("collectively checked");
        // Keep separate valid base addresses even when every peer count is zero.
        let mut buffer = vec![0.; incoming.total.max(1)];
        let mut target =
            PartitionMut::new(&mut buffer[..], &incoming.sizes[..], &incoming.offsets[..]);
        let elapsed = if self.sparse {
            let outgoing = outgoing.expect("collectively checked");
            let mut packed: Vec<_> = send.iter().flatten().flat_map(|i| owned[i]).collect();
            if packed.is_empty() {
                packed.push(0.);
            }
            let source = Partition::new(&packed[..], &outgoing.sizes[..], &outgoing.offsets[..]);
            let start = Instant::now();
            self.world.all_to_all_varcount_into(&source, &mut target);
            start.elapsed().as_secs_f64()
        } else {
            let packed: Vec<_> = owned.values().flatten().copied().collect();
            let start = Instant::now();
            self.world
                .all_gather_varcount_into(&packed[..], &mut target);
            start.elapsed().as_secs_f64()
        };
        let full = (count - local.len()) as u64 * (N as u64) * 8;
        let received = if self.sparse {
            incoming.total as u64 * 8
        } else {
            full
        };
        self.bytes_received
            .set(self.bytes_received.get() + received);
        self.exchange_seconds
            .set(self.exchange_seconds.get() + elapsed);
        let mut traffic = self.traffic.borrow_mut();
        let t = traffic.entry(stage.to_owned()).or_default();
        t.calls += 1;
        t.full += full;
        t.received += received;
        t.seconds += elapsed;
        t.face_storage = match plan.recipients {
            Recipients::Local(p) => Some([
                p.storage(),
                count * (size_of::<usize>() + size_of::<Vec<usize>>()),
            ]),
            Recipients::Global(_) => None,
        };
        let mut result: HaloRows<N> = match plan.recipients {
            Recipients::Global(p) => owned
                .into_iter()
                .filter(|(i, _)| p.wanted(*i, rank))
                .collect(),
            Recipients::Local(p) => {
                let mut keep = p.kept().iter().copied().peekable();
                owned
                    .into_iter()
                    .filter(|(i, _)| keep.next_if_eq(i).is_some())
                    .collect()
            }
        };
        for (&i, words) in recv
            .iter()
            .flatten()
            .zip(buffer[..incoming.total].chunks_exact(N))
        {
            if self.sparse
                || matches!(plan.recipients, Recipients::Global(p) if p.owners()[i] != rank && p.wanted(i,rank))
            {
                result.insert(i, words.try_into().expect("fixed width"));
            }
        }
        if self.sparse {
            t.last = [
                count,
                local.len(),
                result.len() - incoming.total / N,
                incoming.total / N,
                send.iter().map(Vec::len).sum(),
            ];
        }
        Ok(result)
    }
}

// Krylov iterations reuse these compact slots and displacements.
// Each process holds only its producers and destinations. No global
// indices, receiver lists or ownership hashes cross MPI per iteration.
struct Pass {
    outgoing: Counts,
    incoming: Counts,
    send: Vec<usize>,
    receive: Vec<(usize, usize)>,
}

impl Pass {
    fn new<const N: usize>(lists: relay::Lists) -> Option<Self> {
        let outgoing = Counts::new::<N, _>(&lists.send)?;
        let incoming = Counts::new::<N, _>(&lists.recv)?;
        let receive = lists
            .recv
            .into_iter()
            .flatten()
            .enumerate()
            .filter_map(|(i, j)| j.map(|dest| (i, dest)))
            .collect();
        Some(Self {
            outgoing,
            incoming,
            send: lists.send.into_iter().flatten().collect(),
            receive,
        })
    }

    fn pack<const N: usize>(&self, source: &[[f64; N]], valid: bool) -> Vec<f64> {
        let mut packed = vec![0.; self.outgoing.total.max(1)];
        if valid {
            for (&i, slot) in self.send.iter().zip(packed.chunks_exact_mut(N)) {
                slot.copy_from_slice(&source[i]);
            }
        }
        packed
    }

    fn exchange<const N: usize>(
        &self,
        world: &SimpleCommunicator,
        packed: &[f64],
        values: &mut [[f64; N]],
        elapsed: &mut f64,
    ) -> bool {
        let mut received = vec![0_f64; self.incoming.total.max(1)];
        let source = Partition::new(packed, &self.outgoing.sizes[..], &self.outgoing.offsets[..]);
        let mut target = PartitionMut::new(
            &mut received[..],
            &self.incoming.sizes[..],
            &self.incoming.offsets[..],
        );
        let start = Instant::now();
        world.all_to_all_varcount_into(&source, &mut target);
        *elapsed += start.elapsed().as_secs_f64();
        for &(i, j) in &self.receive {
            values[j].copy_from_slice(&received[N * i..N * (i + 1)]);
        }
        received.iter().all(|v| v.is_finite())
    }
}

struct Repeat<'m, 'w> {
    layout: &'m MpiLayout<'w>,
    stage: &'static str,
    cells: usize,
    local: usize,
    destinations: usize,
    keep: Vec<(usize, usize)>,
    first: Pass,
    next: Option<Pass>,
    node_rows: [usize; 3],
}

impl MpiLayout<'_> {
    pub(super) fn repeated<const N: usize>(
        &self,
        stage: &'static str,
        plan: HaloPlan,
    ) -> Result<Box<dyn RepeatedRows<N> + '_>, String> {
        self.check_plan::<N>(stage, &plan)?;
        let rank = self.rank();
        let size = self.ranks().get();
        let domains = self.domains.as_ref().filter(|_| N == 3);
        let mut routing = match domains {
            Some(d) => relay::Routing::vectors(&plan, rank, &d.group, d.forward),
            None => relay::Routing::new(size),
        };
        let mut keep = Vec::new();
        let mut local = 0;
        let mut dest = 0;
        let mut subscriptions = 0;
        for (i, &owner) in plan.owners().iter().enumerate() {
            subscriptions += plan.receivers(i).len();
            let wanted = plan.wanted(i, rank);
            if owner == rank {
                if wanted {
                    keep.push((local, dest));
                }
                if !self.sparse {
                    for (peer, rows) in routing.first.send.iter_mut().enumerate() {
                        if peer != rank {
                            rows.push(local);
                        }
                    }
                } else if domains.is_none() {
                    for &peer in plan.receivers(i) {
                        if peer != rank {
                            routing.first.send[peer].push(local);
                        }
                    }
                }
                local += 1;
            } else if domains.is_none() && (wanted || !self.sparse) {
                routing.first.recv[owner].push(wanted.then_some(dest));
            }
            dest += usize::from(wanted);
        }
        let first = Pass::new::<N>(routing.first);
        let forward = routing.next.is_some();
        let next = routing.next.and_then(Pass::new::<N>);
        let valid = first.is_some() && (!forward || next.is_some());
        self.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("repeated MPI halo exceeds count range".into());
        }
        self.record_plan(stage, subscriptions, 0);
        Ok(Box::new(Repeat {
            layout: self,
            stage,
            cells: plan.owners().len(),
            local,
            destinations: dest,
            first: first.unwrap(),
            next,
            keep,
            node_rows: [routing.direct, routing.unique, routing.incoming],
        }))
    }
}

impl<const N: usize> RepeatedRows<N> for Repeat<'_, '_> {
    fn apply(&self, local: &[[f64; N]]) -> Result<Vec<[f64; N]>, String> {
        let layout = self.layout;
        // An invalid peer still enters both payload collectives with
        // padded buffers. One reduction checks input and both outputs.
        let mut valid = local.len() == self.local && local.iter().flatten().all(|v| v.is_finite());
        let mut values = vec![[0.; N]; self.destinations];
        let mut elapsed = 0.;
        let packed = self.first.pack(local, valid);
        valid &= self
            .first
            .exchange(layout.world, &packed, &mut values, &mut elapsed);
        if let Some(next) = &self.next {
            let local_comm = &layout.domains.as_ref().expect("relay group").local;
            let packed = next.pack(&values, valid);
            valid &= next.exchange(local_comm, &packed, &mut values, &mut elapsed);
        }
        let mut all_valid = 0;
        let start = Instant::now();
        layout
            .world
            .all_reduce_into(&i32::from(valid), &mut all_valid, SystemOperation::min());
        elapsed += start.elapsed().as_secs_f64();
        if all_valid == 0 {
            return Err(format!("invalid {} input or result", self.stage));
        }
        for &(i, j) in &self.keep {
            values[j] = local[i];
        }
        let forwarded = self.next.as_ref().map_or(0, |p| p.incoming.total);
        let bytes = (self.first.incoming.total + forwarded) as u64 * 8;
        layout
            .bytes_received
            .set(layout.bytes_received.get() + bytes);
        layout
            .exchange_seconds
            .set(layout.exchange_seconds.get() + elapsed);
        layout.work.set(layout.work.get() + self.local as u64);
        let mut traffic = layout.traffic.borrow_mut();
        let t = traffic.entry(self.stage.to_owned()).or_default();
        t.calls += 1;
        t.full += ((self.cells - self.local) * N) as u64 * 8;
        t.received += bytes;
        t.seconds += elapsed;
        if layout.domains.is_some() && N == 3 {
            let totals = t.domains.get_or_insert([0; 4]);
            for (counter, rows) in totals.iter_mut().zip(self.node_rows) {
                *counter += (rows * N) as u64 * 8;
            }
            totals[3] += forwarded as u64 * 8;
        }
        t.last = [
            self.cells,
            self.local,
            self.keep.len(),
            (self.first.incoming.total + forwarded) / N,
            self.first.send.len() + self.next.as_ref().map_or(0, |p| p.send.len()),
        ];
        Ok(values)
    }
}
