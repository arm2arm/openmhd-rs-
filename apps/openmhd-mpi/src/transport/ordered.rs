//! One fixed-width running state in catalogue order. Only neighbours in
//! the agreed path exchange intermediate values. The last broadcasts.
//! Forward an error to the end even when an early participant fails.
use super::*;

const TAG: i32 = 0x4d33;

impl MpiLayout<'_> {
    pub(super) fn fold_path(
        &self,
        path: &[usize],
        seed: &[u8],
        step: &mhd_parallel::layout::FoldStep<'_>,
    ) -> Result<Vec<u8>, String> {
        let start = Instant::now();
        let size = self.ranks().get();
        let rank = self.rank();
        let mut plan = Encoder::new();
        plan.string("ordered-fold-v1");
        plan.bytes(seed);
        for &peer in path {
            plan.usize(peer);
        }
        // No participant may start a blocking receive until everyone has
        // agreed on a simple path, its initial state and its message length.
        self.agree(&plan.finish())?;
        let mut seen = vec![false; size];
        if path.is_empty()
            || path
                .iter()
                .any(|&r| r >= size || std::mem::replace(&mut seen[r], true))
        {
            return Err("invalid ordered fold path".into());
        }
        let length = seed
            .len()
            .checked_add(8)
            .and_then(|n| Count::try_from(n).ok())
            .ok_or("ordered fold exceeds MPI count range")?;
        let mut wire = vec![0u8; length as usize];
        let last = path[path.len() - 1];
        let mut error = None;
        let mut received = 0;
        let mut compute = std::time::Duration::ZERO;
        // The leading word is zero on success or the failing rank plus one.
        if let Some(i) = path.iter().position(|&peer| peer == rank) {
            if i == 0 {
                wire[8..].copy_from_slice(seed);
            } else {
                let from = self.world.process_at_rank(path[i - 1] as i32);
                let status = from.receive_into_with_tag(&mut wire[..], TAG);
                received += wire.len();
                if status.count(u8::equivalent_datatype()) != length {
                    error = Some("short ordered fold message".to_string());
                }
            }
            if error.is_none() && wire[..8] == [0; 8] {
                let begin = Instant::now();
                match step(i, &wire[8..]) {
                    Ok(next) if next.len() == seed.len() => wire[8..].copy_from_slice(&next),
                    Ok(_) => error = Some("ordered fold width changed".into()),
                    Err(e) => error = Some(e),
                }
                compute = begin.elapsed();
                self.work.set(self.work.get() + 1);
            }
            if error.is_some() {
                wire[..8].copy_from_slice(&((rank + 1) as u64).to_le_bytes());
            }
            if let Some(&next) = path.get(i + 1) {
                self.world
                    .process_at_rank(next as i32)
                    .send_with_tag(&wire[..], TAG);
            }
        }
        self.world
            .process_at_rank(last as i32)
            .broadcast_into(&mut wire[..]);
        if rank != last {
            received += wire.len();
        }
        self.bytes_received
            .set(self.bytes_received.get() + received as u64);
        self.exchange_seconds
            .set(self.exchange_seconds.get() + (start.elapsed() - compute).as_secs_f64());
        let status = u64::from_le_bytes(wire[..8].try_into().unwrap());
        if status != 0 {
            let errors = self.exchange(error.as_deref().unwrap_or("").as_bytes())?;
            let text = errors
                .get((status - 1) as usize)
                .ok_or("invalid ordered fold status")?;
            return Err(format!(
                "ordered fold on rank {}: {}",
                status - 1,
                String::from_utf8_lossy(text)
            ));
        }
        Ok(wire[8..].to_vec())
    }
}
