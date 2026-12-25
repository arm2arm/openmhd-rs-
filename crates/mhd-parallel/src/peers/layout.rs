//! The current peers as the ranks of a distributed solver.
use super::{Peers, exchange_sized, share};
use crate::{layout::Layout, partition::Curve, reduction::Reductions};
use std::{num::NonZeroUsize, sync::Arc};

/// Ranks that hold the same program state but own parts of one solve.
pub struct PeerLayout {
    peers: Arc<dyn Peers>,
}

fn digest(bytes: &[u8]) -> [u32; 8] {
    use sha2::{Digest, Sha256};
    let hash: [u8; 32] = Sha256::digest(bytes).into();
    std::array::from_fn(|k| u32::from_le_bytes(std::array::from_fn(|i| hash[4 * k + i])))
}

/// Bytes as numbers of 8 bytes each, after their count. No arithmetic touches them.
fn pack(bytes: &[u8]) -> Vec<f64> {
    if bytes.is_empty() {
        return Vec::new();
    }
    let (words, rest) = bytes.as_chunks::<8>();
    let mut last = [0; 8];
    last[..rest.len()].copy_from_slice(rest);
    let mut out = Vec::with_capacity(words.len() + 2);
    out.push(bytes.len() as f64);
    out.extend(words.iter().map(|word| f64::from_le_bytes(*word)));
    out.extend((!rest.is_empty()).then_some(f64::from_le_bytes(last)));
    out
}

fn unpack(words: &[f64]) -> Result<Vec<u8>, String> {
    let Some((&count, words)) = words.split_first() else {
        return Ok(Vec::new());
    };
    let bytes: Vec<_> = words.iter().map(|word| word.to_le_bytes()).collect();
    let mut bytes = bytes.into_flattened();
    let count = count as usize;
    if count > bytes.len() || bytes.len() - count > 7 {
        return Err("wrong length of a peer message".into());
    }
    bytes.truncate(count);
    Ok(bytes)
}

impl PeerLayout {
    /// Local work runs on the current Rayon pool.
    pub fn new(peers: Arc<dyn Peers>) -> Self {
        Self { peers }
    }
}

impl Layout for PeerLayout {
    fn partition_curve(&self) -> Curve {
        Curve::PeanoHilbert
    }
    fn agree(&self, generation: &[u8]) -> Result<(), String> {
        // Equal digests have equal largest and smallest words.
        let mut words = [0.; 16];
        for (k, part) in digest(generation).iter().enumerate() {
            (words[k], words[8 + k]) = (f64::from(*part), -f64::from(*part));
        }
        self.peers.most(&mut words)?;
        if (0..8).all(|k| words[k] == -words[8 + k]) {
            Ok(())
        } else {
            Err("the ranks disagree".into())
        }
    }
    fn rank(&self) -> usize {
        self.peers.rank()
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::new(self.peers.size()).unwrap_or(NonZeroUsize::MIN)
    }
    fn with_local_team<T, F>(&self, compute: F) -> Result<T, String>
    where
        T: Send,
        F: FnOnce() -> T + Send,
    {
        // A worker thread runs the maps inside in parallel.
        Ok(rayon::scope(|_| compute()))
    }
    fn packets<F>(&self, owners: &[usize], compute: F) -> Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        let size = self.peers.size();
        if owners.iter().any(|&rank| rank >= size) {
            return Err("owner outside the peers".into());
        }
        let mine: Vec<usize> = (0..owners.len())
            .filter(|&i| owners[i] == self.peers.rank())
            .collect();
        let work = |k: usize| compute(mine[k]);
        let own: Result<Vec<_>, _> =
            rayon::scope(|_| crate::map_indexed(mine.len(), NonZeroUsize::MIN, work))
                .into_iter()
                .collect();
        // The lengths, then the bytes. A message without a mark is an error.
        let message = own.as_ref().map_or_else(
            |_| Vec::new(),
            |own| {
                let lengths = own.iter().map(|bytes| bytes.len() as f64);
                let mut message: Vec<f64> = [0.].into_iter().chain(lengths).collect();
                message.extend(pack(&own.concat()));
                message
            },
        );
        let found = share(&*self.peers, message)?;
        own?;
        let mut parts = Vec::with_capacity(size);
        for (rank, message) in found.iter().enumerate() {
            let count = owners.iter().filter(|&&owner| owner == rank).count();
            let (lengths, words) = message
                .get(1..)
                .and_then(|words| words.split_at_checked(count))
                .ok_or("another rank failed")?;
            parts.push((lengths.iter(), unpack(words)?, 0));
        }
        let mut next = |&owner: &usize| {
            let (lengths, bytes, first) = &mut parts[owner];
            let last = *first + *lengths.next()? as usize;
            let packet = bytes.get(*first..last)?.to_vec();
            *first = last;
            Some(packet)
        };
        let packets: Option<Vec<_>> = owners.iter().map(&mut next).collect();
        packets.ok_or_else(|| "short packet message".into())
    }
    fn peer_messages(&self, out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        let rank = self.peers.rank();
        if out.len() != self.peers.size() || !out[rank].is_empty() {
            return Err("invalid direct messages".into());
        }
        let out = crate::map_indexed(out.len(), NonZeroUsize::MIN, |r| pack(&out[r]));
        let found = exchange_sized(&*self.peers, out)?;
        found.iter().map(|words| unpack(words)).collect()
    }
}

impl Reductions for PeerLayout {
    fn sum_words<const N: usize>(&self, mut local: [i64; N]) -> [i64; N] {
        self.sum_slice(&mut local);
        local
    }
    fn maxima<const N: usize>(&self, mut local: [f64; N]) -> [f64; N] {
        self.max_slice(&mut local);
        local
    }
    // The reductions cannot report an error, and no rank can go on alone.
    fn sum_slice(&self, values: &mut [i64]) {
        self.peers.sum(values).unwrap_or_else(lost);
    }
    fn max_slice(&self, values: &mut [f64]) {
        self.peers.most(values).unwrap_or_else(lost);
    }
    fn broadcast_row(&self, owner: usize, row: &mut [f64]) {
        // One rank gives the bits and all others zeros.
        let own = |x: &f64| {
            if owner == self.peers.rank() {
                x.to_bits() as i64
            } else {
                0
            }
        };
        let mut words: Vec<i64> = row.iter().map(own).collect();
        self.peers.sum(&mut words).unwrap_or_else(lost);
        for (x, word) in row.iter_mut().zip(words) {
            *x = f64::from_bits(word as u64);
        }
    }
}

fn lost(error: String) {
    panic!("lost contact: {error}")
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::peers::{current, local};

    #[test]
    fn peers_act_as_ranks() {
        for size in [1, 2, 5] {
            local::run(size, |rank| {
                let layout = PeerLayout::new(current().unwrap());
                assert_eq!((layout.rank(), layout.ranks().get()), (rank, size));
                assert!(layout.agree(b"same words").is_ok());
                assert_eq!(layout.agree(&[rank as u8]).is_ok(), size == 1);
                let all = size as i64;
                let sums = layout.sum_words([rank as i64, i64::MIN + 7 * i64::from(rank == 0), -1]);
                assert_eq!(sums[0], all * (all - 1) / 2);
                assert_eq!(sums[2], -all);
                let largest = layout.maxima([rank as f64, -(rank as f64)]);
                assert_eq!(largest, [size as f64 - 1., 0.]);
                let mut row = [rank as f64; 3];
                layout.broadcast_row(size - 1, &mut row);
                assert_eq!(row, [size as f64 - 1.; 3]);
                // Every length around a word, from and to every rank.
                let bytes = |from: usize, to: usize| {
                    let count = if from == to { 0 } else { 3 * from + to };
                    (0..count).map(|k| (250 + k) as u8).collect::<Vec<_>>()
                };
                let out: Vec<_> = (0..size).map(|to| bytes(rank, to)).collect();
                let expected: Vec<_> = (0..size).map(|from| bytes(from, rank)).collect();
                assert_eq!(layout.peer_messages(&out).unwrap(), expected);
                let owners: Vec<usize> = (0..23).map(|i| i * i % size).collect();
                let packet = |i: usize| Ok(vec![i as u8; i % 4]);
                let found = layout.packets(&owners, packet).unwrap();
                assert!((0..23).all(|i| Ok(&found[i]) == packet(i).as_ref()));
                let broken = |i: usize| {
                    if i == 3 {
                        Err("no".to_string())
                    } else {
                        packet(i)
                    }
                };
                assert!(layout.packets(&owners, broken).is_err());
            });
        }
    }
}
