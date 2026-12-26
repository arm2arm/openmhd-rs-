//! One variable-size message per communicating pair. Exchange sizes
//! first and agree that both tables fit. Pairs without a message do not communicate.
use super::*;

/// Number of all bytes, if each message fits the count of an MPI call.
fn total(lengths: &[u64]) -> Option<u64> {
    let fit = lengths.iter().all(|&n| Count::try_from(n).is_ok());
    fit.then(|| lengths.iter().sum())
}

impl MpiLayout<'_> {
    pub(super) fn exchange_direct(&self, out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        let time = Instant::now();
        let n = self.ranks().get();
        let valid = out.len() == n && out[self.rank()].is_empty();
        self.agree(&[u8::from(valid)])?;
        if !valid {
            return Err("invalid peer payload table".into());
        }
        let sizes: Vec<_> = out.iter().map(|b| b.len() as u64).collect();
        let mut incoming = vec![0u64; n];
        self.world.all_to_all_into(&sizes[..], &mut incoming[..]);
        let tables = total(&sizes).and(total(&incoming));
        self.agree(&[u8::from(tables.is_some())])?;
        let received = tables.ok_or("peer messages exceed MPI count range")?;
        // Only pairs with something to say exchange a message.
        let mut result: Vec<Vec<u8>> = incoming.iter().map(|&n| vec![0; n as usize]).collect();
        let full = |list: &[u64]| list.iter().filter(|&&n| n > 0).count();
        let mut done = Vec::new();
        let complete =
            mpi::request::multiple_scope(full(&sizes) + full(&incoming), |scope, requests| {
                let ranks = |r: usize| self.world.process_at_rank(r as i32);
                let mut posted = 0;
                for (r, row) in result.iter_mut().enumerate().filter(|(_, v)| !v.is_empty()) {
                    requests.add(ranks(r).immediate_receive_into(scope, &mut row[..]));
                    posted += 1;
                }
                for (r, row) in out.iter().enumerate().filter(|(_, v)| !v.is_empty()) {
                    requests.add(ranks(r).immediate_send(scope, &row[..]));
                }
                requests.wait_all(&mut done);
                let whole = |status: &mpi::point_to_point::Status, row: &[u8]| {
                    status.count(u8::equivalent_datatype()) as usize == row.len()
                };
                (done.iter()).all(|(i, status, row)| *i >= posted || whole(status, row))
            });
        drop(done);
        if !complete {
            return Err("short peer message".into());
        }
        self.bytes_received
            .set(self.bytes_received.get() + received + 8 * (n as u64 - 1));
        self.exchange_seconds
            .set(self.exchange_seconds.get() + time.elapsed().as_secs_f64());
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn every_message_must_fit_a_count() {
        let m = Count::MAX as u64;
        assert_eq!(total(&[0, m, 0, m]), Some(2 * m));
        assert!(total(&[0, m + 1]).is_none());
    }
}
