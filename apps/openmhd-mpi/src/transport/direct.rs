//! One variable-size message per communicating pair. Exchange sizes
//! first and agree on both tables. Pairs without a message do not communicate.
use super::*;

struct Span {
    counts: Vec<Count>,
    offsets: Vec<Count>,
    end: usize,
}

fn span(lengths: &[u64]) -> Option<Span> {
    let mut counts = Vec::with_capacity(lengths.len());
    let mut offsets = Vec::with_capacity(lengths.len());
    let mut end: Count = 0;
    for &n in lengths {
        let n = Count::try_from(n).ok()?;
        counts.push(n);
        offsets.push(end);
        end = end.checked_add(n)?;
    }
    Some(Span {
        counts,
        offsets,
        end: end as usize,
    })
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
        let tables = span(&sizes).zip(span(&incoming));
        self.agree(&[u8::from(tables.is_some())])?;
        let (sent, received) = tables.ok_or("peer messages exceed MPI count range")?;
        drop(sent);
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
            .set(self.bytes_received.get() + (received.end + 8 * (n - 1)) as u64);
        self.exchange_seconds
            .set(self.exchange_seconds.get() + time.elapsed().as_secs_f64());
        Ok(result)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn zero_counts_and_displacement_overflow() {
        let m = Count::MAX as u64;
        let t = span(&[0, m, 0]).unwrap();
        assert_eq!(t.offsets, [0, 0, Count::MAX]);
        assert_eq!(t.end, m as usize);
        assert!(span(&[m, 1]).is_none());
        assert!(span(&[m + 1]).is_none());
    }
}
