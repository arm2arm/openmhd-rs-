//! Results per index computed by all peers and stored by each of them.
use super::{Peers, current, share, timed};
use crate::map_indexed;
use rayon::prelude::*;
use std::num::NonZeroUsize;
use std::ops::Range;

/// Consecutive entries packed together.
const BLOCK: usize = 64;

/// The entries of process `rank` out of `size`.
pub fn range(rank: usize, size: usize, len: usize) -> Range<usize> {
    len * rank / size..len * (rank + 1) / size
}

/// Reader of a packed entry.
pub struct Words<'a>(&'a [f64]);

impl<'a> Words<'a> {
    pub fn new(message: &'a [f64]) -> Self {
        Self(message)
    }
    pub fn take(&mut self, count: usize) -> Option<&'a [f64]> {
        let (taken, rest) = self.0.split_at_checked(count)?;
        self.0 = rest;
        Some(taken)
    }
    pub fn float(&mut self) -> Option<f64> {
        self.take(1).map(|v| v[0])
    }
    pub fn floats<const N: usize>(&mut self) -> Option<[f64; N]> {
        self.take(N)?.try_into().ok()
    }
    /// A whole number written with [`Vec::push`] as binary64.
    pub fn index(&mut self) -> Option<usize> {
        self.float().map(|v| v as usize)
    }
}

/// Give every process the entries of all. `own` holds those of [`range`], or
/// `None` after an error. Returns `None` in every process if one had an error
/// or a message is not complete. Call on the communicating thread.
pub fn share_rows<T: Send + Sync>(
    peers: &dyn Peers,
    len: usize,
    own: Option<Vec<T>>,
    write: impl Fn(&T, &mut Vec<f64>) + Sync + Send,
    read: impl Fn(&mut Words<'_>) -> Option<T> + Sync + Send,
) -> Option<Vec<T>> {
    let (rank, size) = (peers.rank(), peers.size());
    let grain = NonZeroUsize::MIN;
    // Block lengths, then blocks. A message without lengths marks an error.
    let message = own.as_ref().map_or_else(Vec::new, |own| {
        let blocks = map_indexed(own.len().div_ceil(BLOCK), grain, |b| {
            let mut words = Vec::new();
            let end = own.len().min((b + 1) * BLOCK);
            own[b * BLOCK..end]
                .iter()
                .for_each(|x| write(x, &mut words));
            words
        });
        let mut message = Vec::with_capacity(blocks.iter().map(|b| b.len() + 1).sum::<usize>() + 1);
        message.push(blocks.len() as f64);
        message.extend(blocks.iter().map(|b| b.len() as f64));
        blocks.iter().for_each(|b| message.extend_from_slice(b));
        message
    });
    let messages = timed(Some(peers), "row messages", || share(peers, message)).ok()?;
    if messages.iter().any(Vec::is_empty) {
        return None;
    }
    let mut own = own;
    let mut all = Vec::with_capacity(len);
    for (r, message) in messages.iter().enumerate() {
        if r == rank {
            all.append(own.as_mut()?);
            continue;
        }
        let mut words = Words(message);
        let count = words.index()?;
        let entries = range(r, size, len).len();
        if count != entries.div_ceil(BLOCK) {
            return None;
        }
        let lengths = words.take(count)?;
        let blocks: Option<Vec<_>> = lengths.iter().map(|&n| words.take(n as usize)).collect();
        let blocks = blocks?;
        let decoded = map_indexed(count, grain, |b| -> Option<Vec<T>> {
            let mut words = Words(blocks[b]);
            let entries = entries.min((b + 1) * BLOCK) - b * BLOCK;
            let found = (0..entries)
                .map(|_| read(&mut words))
                .collect::<Option<_>>()?;
            words.0.is_empty().then_some(found)
        });
        for block in decoded {
            all.append(&mut block?);
        }
    }
    Some(all)
}

/// Compute `len` entries, shared by the current peers if there are any. The
/// result and the first error are those of one process. Call on the
/// communicating thread of every peer.
pub fn try_map_shared<T: Send + Sync, E: Send>(
    len: usize,
    work: impl Fn(usize) -> Result<T, E> + Sync + Send,
    write: impl Fn(&T, &mut Vec<f64>) + Sync + Send,
    read: impl Fn(&mut Words<'_>) -> Option<T> + Sync + Send,
) -> Result<Vec<T>, E> {
    let compute = |range: Range<usize>| -> Result<Vec<T>, E> {
        map_indexed(range.len(), NonZeroUsize::MIN, |k| work(range.start + k))
            .into_iter()
            .collect()
    };
    try_ranges_shared(len, compute, write, read)
}

/// As [`try_map_shared`] for a `work` that prepares a whole range at once.
pub fn try_ranges_shared<T: Send + Sync, E>(
    len: usize,
    work: impl Fn(Range<usize>) -> Result<Vec<T>, E>,
    write: impl Fn(&T, &mut Vec<f64>) + Sync + Send,
    read: impl Fn(&mut Words<'_>) -> Option<T> + Sync + Send,
) -> Result<Vec<T>, E> {
    if let Some(peers) = current().filter(|p| p.size() > 1) {
        let own = work(range(peers.rank(), peers.size(), len)).ok();
        if let Some(all) = share_rows(&*peers, len, own, write, read) {
            return Ok(all);
        }
    }
    work(0..len)
}

/// As [`try_ranges_shared`] for peers that can only do the work of their own
/// range. After an error of another peer the result is `failed`.
pub fn try_own_shared<T: Send + Sync, E>(
    len: usize,
    work: impl Fn(Range<usize>) -> Result<Vec<T>, E>,
    write: impl Fn(&T, &mut Vec<f64>) + Sync + Send,
    read: impl Fn(&mut Words<'_>) -> Option<T> + Sync + Send,
    failed: E,
) -> Result<Vec<T>, E> {
    let Some(peers) = current().filter(|p| p.size() > 1) else {
        return work(0..len);
    };
    match work(range(peers.rank(), peers.size(), len)) {
        Ok(own) => share_rows(&*peers, len, Some(own), write, read).ok_or(failed),
        Err(error) => {
            share_rows(&*peers, len, None, write, read);
            Err(error)
        }
    }
}

/// Compute `len` rows of numbers, shared by the current peers if there are any.
/// The work of a process may use what only its own [`own_range`] prepared. It
/// runs on the current Rayon pool, also when the caller is no thread of it.
///
/// # Panics
/// If the processes lose contact. None can go on alone then.
pub fn map_rows<const N: usize>(
    len: usize,
    min_grain: NonZeroUsize,
    work: impl Fn(usize) -> [f64; N] + Sync + Send,
) -> Vec<[f64; N]> {
    let own = own_range(len);
    let rows: Vec<_> = (own.into_par_iter())
        .with_min_len(min_grain.get())
        .map(work)
        .collect();
    let Some(peers) = current().filter(|p| p.size() > 1) else {
        return rows;
    };
    let counts: Vec<usize> = (0..peers.size())
        .map(|r| {
            if r == peers.rank() {
                0
            } else {
                N * range(r, peers.size(), len).len()
            }
        })
        .collect();
    let messages = timed(Some(&*peers), "row messages", || {
        peers.broadcast(rows.into_flattened(), &counts)
    });
    let messages = messages.unwrap_or_else(|error| panic!("lost contact: {error}"));
    // Blocks of the result with the messages that fill them.
    let mut all = vec![[0.; N]; len];
    let mut rest = &mut all[..];
    let mut blocks = Vec::new();
    for message in &messages {
        for part in message.as_chunks::<N>().0.chunks(BLOCK * BLOCK) {
            let (block, more) = rest.split_at_mut(part.len());
            blocks.push((block, part));
            rest = more;
        }
    }
    assert!(rest.is_empty(), "lost rows");
    let blocks = blocks.into_par_iter();
    blocks.for_each(|(block, part)| block.copy_from_slice(part));
    all
}

/// As [`map_rows`], for rows whose costs differ much between parts of the table.
/// The processes take runs of `run` rows in turn, so that each gets some of every part.
///
/// # Panics
/// As [`map_rows`].
pub fn map_dealt_rows<const N: usize>(
    len: usize,
    run: NonZeroUsize,
    work: impl Fn(usize) -> [f64; N] + Sync + Send,
) -> Vec<[f64; N]> {
    let run = run.get();
    let (rank, size) = current().map_or((0, 1), |p| (p.rank(), p.size()));
    let runs = move |r: usize| (r * run..len).step_by(size * run);
    let ends = |first: usize| first..(first + run).min(len);
    let own: Vec<usize> = runs(rank).collect();
    let rows = own
        .into_par_iter()
        .flat_map_iter(|first| ends(first).map(&work));
    let rows: Vec<[f64; N]> = rows.collect();
    let Some(peers) = current().filter(|_| size > 1) else {
        return rows;
    };
    let count = |r: usize| runs(r).map(|first| ends(first).len()).sum::<usize>();
    let mut counts: Vec<usize> = (0..size).map(|r| N * count(r)).collect();
    counts[rank] = 0;
    let messages = timed(Some(&*peers), "row messages", || {
        peers.broadcast(rows.into_flattened(), &counts)
    });
    let messages = messages.unwrap_or_else(|error| panic!("lost contact: {error}"));
    let mut all = vec![[0.; N]; len];
    all.par_chunks_mut(run).enumerate().for_each(|(k, rows)| {
        let (r, before) = (k % size, k / size * run);
        let found = &messages[r].as_chunks::<N>().0[before..before + rows.len()];
        rows.copy_from_slice(found);
    });
    all
}

/// The entries of this process among its current peers, or all.
pub fn own_range(len: usize) -> Range<usize> {
    current().map_or(0..len, |p| range(p.rank(), p.size(), len))
}

/// Whether `ok` holds on all peers. Without peers it is `ok`.
pub fn agree(ok: bool) -> bool {
    match current().filter(|p| p.size() > 1) {
        Some(peers) => {
            let mut bad = [f64::from(u8::from(!ok))];
            peers.most(&mut bad).is_ok() && bad == [0.]
        }
        None => ok,
    }
}

#[cfg(test)]
mod tests {
    use super::super::local;
    use super::*;

    #[test]
    fn dealt_rows_come_back_in_order() {
        let row = |i: usize| [i as f64, 1. / (1. + i as f64)];
        for len in [0, 1, 15, 16, 33, 1000] {
            let expected: Vec<_> = (0..len).map(row).collect();
            for size in [1, 2, 5] {
                let run = NonZeroUsize::new(16).unwrap();
                for found in local::run(size, |_| map_dealt_rows(len, run, row)) {
                    assert_eq!(found, expected);
                }
            }
        }
    }

    #[test]
    fn peers_share_rows_of_numbers() {
        let row = |i: usize| [i as f64, 1. / (1. + i as f64), -0.];
        for len in [0, 1, 7, 10_000] {
            let expected: Vec<_> = (0..len).map(row).collect();
            for size in [1, 2, 5] {
                for (own, found) in local::run(size, |_| {
                    let own = own_range(len);
                    let work = |i| {
                        if own.contains(&i) {
                            row(i)
                        } else {
                            [f64::NAN; 3]
                        }
                    };
                    let found = map_rows(len, NonZeroUsize::MIN, work);
                    (own, found)
                }) {
                    assert_eq!(found, expected);
                    assert!(own.len() * size < len + size);
                }
            }
        }
    }

    #[test]
    fn peers_share_entries_and_errors() {
        let write = |x: &Vec<f64>, out: &mut Vec<f64>| {
            out.push(x.len() as f64);
            out.extend(x);
        };
        let read = |words: &mut Words<'_>| {
            let n = words.index()?;
            words.take(n).map(<[f64]>::to_vec)
        };
        let entry = |i: usize| vec![1. / (1. + i as f64); i % 5];
        for len in [0, 1, 200, 1000] {
            let expected: Vec<_> = (0..len).map(entry).collect();
            for size in [1, 2, 3] {
                for found in local::run(size, |_| {
                    let good = try_map_shared(len, |i| Ok::<_, usize>(entry(i)), write, read);
                    // The second half of the entries fails.
                    let check = |i| if 2 * i < len { Ok(entry(i)) } else { Err(i) };
                    let own = |r: Range<usize>| r.map(check).collect::<Result<Vec<_>, _>>();
                    let own = try_own_shared(len, own, write, read, len);
                    (good, try_map_shared(len, check, write, read), own.is_err())
                }) {
                    assert_eq!(found.2, len > 1);
                    assert_eq!(found.0.as_ref(), Ok(&expected));
                    assert_eq!(found.1.err(), (len > 1).then(|| len.div_ceil(2)));
                }
            }
        }
    }
}
