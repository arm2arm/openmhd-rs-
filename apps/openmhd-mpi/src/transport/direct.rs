//! One variable-size message per communicating pair. Exchange sizes
//! first and agree on both displacement tables before calling Alltoallv.
use super::*;
use mpi::datatype::Partition;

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
        // Keep distinct valid addresses for empty outgoing and incoming buffers.
        let mut bytes = Vec::with_capacity(sent.end.max(1));
        for body in out {
            bytes.extend_from_slice(body)
        }
        let mut data = vec![0u8; received.end.max(1)];
        {
            let source = Partition::new(&bytes[..], &sent.counts[..], &sent.offsets[..]);
            let mut target =
                PartitionMut::new(&mut data[..], &received.counts[..], &received.offsets[..]);
            self.world.all_to_all_varcount_into(&source, &mut target);
        }
        let result = received
            .offsets
            .iter()
            .zip(received.counts)
            .map(|(&a, b)| data[a as usize..(a + b) as usize].to_vec())
            .collect();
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
