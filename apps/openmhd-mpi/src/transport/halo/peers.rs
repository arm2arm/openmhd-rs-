//! Build the two local index maps without broadcasting a receiver graph.
//! Peer ordinals are checked before the first variable-count collective.
use super::*;

fn signature(rows: impl IntoIterator<Item = usize>) -> [u8; 32] {
    let mut keys = Encoder::new();
    for row in rows {
        keys.usize(row);
    }
    digest(&[&keys.finish()])
}

impl MpiLayout<'_> {
    pub(in super::super) fn repeated_peers<const N: usize>(
        &self,
        stage: &'static str,
        plan: PeerPlan<'_>,
    ) -> Result<Box<dyn RepeatedRows<N> + '_>, String> {
        let rank = self.rank();
        let size = self.ranks().get();
        let valid =
            N > 0 && self.sparse && self.domains.is_none() && self.peers && plan.valid(rank, size);
        let mut generation = Encoder::new();
        generation.string("moving-peer-plan-v1");
        generation.string(stage);
        generation.usize(N);
        generation.boolean(valid);
        for &r in plan.owners {
            generation.usize(r);
        }
        self.agree_bytes(&generation.finish())?;
        if !valid {
            return Err("invalid direct MPI peer plan".into());
        }

        // Send a digest per directed pair. Equal message counts alone do
        // not detect a dropped ordinal replaced by a different valid one.
        let mut offered = Vec::with_capacity(32 * size);
        for ids in &plan.send {
            offered.extend(signature(ids.iter().copied()));
        }
        let mut actual = vec![0_u8; offered.len()];
        let start = Instant::now();
        self.world.all_to_all_into(&offered[..], &mut actual[..]);
        self.exchange_seconds
            .set(self.exchange_seconds.get() + start.elapsed().as_secs_f64());
        let validation = 32 * (size - 1) as u64;
        self.bytes_received
            .set(self.bytes_received.get() + validation);

        let mut routes = relay::Lists::new(size);
        let mut local = 0;
        let mut slot = vec![usize::MAX; plan.owners.len()];
        for (i, &r) in plan.owners.iter().enumerate() {
            if r == rank {
                slot[i] = local;
                local += 1;
            }
        }
        let mut keep = Vec::new();
        for (k, &i) in plan.wanted.iter().enumerate() {
            let from = plan.owners[i];
            if from == rank {
                keep.push((slot[i], k));
            } else {
                routes.recv[from].push(Some(k));
            }
        }
        let mut valid = true;
        for (peer, ids) in plan.send.iter().enumerate() {
            if peer != rank {
                let keys = routes.recv[peer].iter().flatten().map(|&k| plan.wanted[k]);
                valid &= actual[peer * 32..(peer + 1) * 32] == signature(keys);
                routes.send[peer].extend(ids.iter().map(|&i| slot[i]));
            }
        }
        let first = Pass::new::<N>(routes);
        valid &= first.is_some();
        self.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("peer projection keys or counts disagree".into());
        }
        let subscriptions =
            plan.send.iter().map(Vec::len).sum::<usize>() + plan.wanted.len() - keep.len();
        self.record_plan(stage, subscriptions, validation);
        Ok(Box::new(Repeat {
            layout: self,
            stage,
            cells: plan.owners.len(),
            local,
            destinations: plan.wanted.len(),
            keep,
            first: first.unwrap(),
            next: None,
            node_rows: [0; 3],
        }))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn signatures_check_order_and_ordinal_even_at_equal_counts() {
        assert_ne!(signature([1, 4]), signature([1, 5]));
        assert_ne!(signature([1, 4]), signature([4, 1]));
        assert_ne!(signature([]), signature([0]));
    }
}
