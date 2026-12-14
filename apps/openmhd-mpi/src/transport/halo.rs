use super::*;
use mhd_parallel::halo::{HaloPlan, HaloRows};
use mpi::{collective::SystemOperation, datatype::Partition};

#[derive(Default)]
pub(super) struct Traffic {
    calls: u64,
    received: u64,
    full: u64,
    seconds: f64,
    last: [usize; 5],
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
    /// Last sparse exchange: catalogue, locally produced, kept on producer,
    /// received from peers and sent to peers, all in rows.
    pub fn last_sparse_rows(&self, stage: &str) -> Option<[usize; 5]> {
        if !self.sparse {
            return None;
        }
        self.traffic.borrow().get(stage).map(|t| t.last)
    }
    /// Cumulative successful exchanges for one stage, including idle calls.
    pub fn halo_calls(&self, stage: &str) -> u64 {
        self.traffic.borrow().get(stage).map_or(0, |t| t.calls)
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
            let messages = self.exchange(error.map_or(&[], |(_, e)| e.as_bytes()))?;
            return Err(format!(
                "{stage} row {first}: {}",
                String::from_utf8_lossy(&messages[plan.owners()[first as usize]])
            ));
        }
        let owned: HaloRows<N> = local
            .iter()
            .copied()
            .zip(values.into_iter().collect::<Result<Vec<_>, _>>()?)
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
        let outgoing = Counts::new::<N, _>(&send);
        let incoming = Counts::new::<N, _>(&recv);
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
        let full = (plan.owners().len() - local.len()) as u64 * (N as u64) * 8;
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
        let mut result: HaloRows<N> = owned
            .into_iter()
            .filter(|(i, _)| plan.wanted(*i, rank))
            .collect();
        for (&i, words) in recv
            .iter()
            .flatten()
            .zip(buffer[..incoming.total].chunks_exact(N))
        {
            if plan.owners()[i] != rank && plan.wanted(i, rank) {
                result.insert(i, words.try_into().expect("fixed width"));
            }
        }
        if self.sparse {
            t.last = [
                plan.owners().len(),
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
struct Repeat<'m, 'w> {
    layout: &'m MpiLayout<'w>,
    stage: &'static str,
    cells: usize,
    local: usize,
    outgoing: Counts,
    incoming: Counts,
    send: Vec<usize>,
    keep: Vec<(usize, usize)>,
    receive: Vec<(usize, usize)>,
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
        let mut send = vec![vec![]; size];
        let mut recv = vec![vec![]; size];
        let mut keep = Vec::new();
        let mut local = 0;
        let mut dest = 0;
        for (i, &owner) in plan.owners().iter().enumerate() {
            let wanted = plan.wanted(i, rank);
            if owner == rank {
                if wanted {
                    keep.push((local, dest));
                }
                if self.sparse {
                    for &peer in plan.receivers(i) {
                        if peer != rank {
                            send[peer].push(local);
                        }
                    }
                } else {
                    for (peer, rows) in send.iter_mut().enumerate() {
                        if peer != rank {
                            rows.push(local);
                        }
                    }
                }
                local += 1;
            } else if wanted || !self.sparse {
                recv[owner].push(wanted.then_some(dest));
            }
            dest += usize::from(wanted);
        }
        let outgoing = Counts::new::<N, _>(&send);
        let incoming = Counts::new::<N, _>(&recv);
        let valid = outgoing.is_some() && incoming.is_some();
        self.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("repeated MPI halo exceeds count range".into());
        }
        let receive = recv
            .into_iter()
            .flatten()
            .enumerate()
            .filter_map(|(i, j)| j.map(|dest| (i, dest)))
            .collect();
        Ok(Box::new(Repeat {
            layout: self,
            stage,
            cells: plan.owners().len(),
            local,
            outgoing: outgoing.unwrap(),
            incoming: incoming.unwrap(),
            send: send.into_iter().flatten().collect(),
            keep,
            receive,
        }))
    }
}

impl<const N: usize> RepeatedRows<N> for Repeat<'_, '_> {
    fn apply(&self, local: &[[f64; N]]) -> Result<Vec<[f64; N]>, String> {
        let layout = self.layout;
        // An invalid peer still enters the payload collective with a
        // padded buffer. One reduction checks both input and output.
        let mut valid = local.len() == self.local && local.iter().flatten().all(|v| v.is_finite());
        let mut packed = vec![0.; self.outgoing.total.max(1)];
        if valid {
            for (&i, slot) in self.send.iter().zip(packed.chunks_exact_mut(N)) {
                slot.copy_from_slice(&local[i]);
            }
        }
        let mut received = vec![0_f64; self.incoming.total.max(1)];
        let source = Partition::new(
            &packed[..],
            &self.outgoing.sizes[..],
            &self.outgoing.offsets[..],
        );
        let mut target = PartitionMut::new(
            &mut received[..],
            &self.incoming.sizes[..],
            &self.incoming.offsets[..],
        );
        let start = Instant::now();
        layout.world.all_to_all_varcount_into(&source, &mut target);
        valid &= received.iter().all(|v| v.is_finite());
        let mut all_valid = 0;
        layout
            .world
            .all_reduce_into(&i32::from(valid), &mut all_valid, SystemOperation::min());
        let elapsed = start.elapsed().as_secs_f64();
        if all_valid == 0 {
            return Err(format!("invalid {} input or result", self.stage));
        }
        let mut values = vec![[0.; N]; self.keep.len() + self.receive.len()];
        for &(i, j) in &self.keep {
            values[j] = local[i];
        }
        for &(i, j) in &self.receive {
            values[j].copy_from_slice(&received[N * i..N * (i + 1)]);
        }
        let bytes = self.incoming.total as u64 * 8;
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
        t.last = [
            self.cells,
            self.local,
            self.keep.len(),
            self.incoming.total / N,
            self.send.len(),
        ];
        Ok(values)
    }
}
