//! Tables of which each process holds its own entries and copies of a few others.
use super::{Peers, current, exchange_sized, timed};
use rayon::prelude::*;
use std::{num::NonZeroUsize, ops::Range};

/// The entries of a long table that one process holds, in their global order:
/// a run of its own entries, and copies of entries of others before and after it.
/// Only processes with copies of each other's entries exchange messages.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Part {
    /// First entry of each process, then the number of all entries.
    bounds: Vec<usize>,
    /// The global index of each entry here.
    names: Vec<u32>,
    own: Range<usize>,
    /// For a process that has copies of own entries: their places here.
    give: Vec<(usize, Vec<u32>)>,
    /// For a process whose entries have copies here: the places of the copies.
    take: Vec<(usize, Range<usize>)>,
}

impl Part {
    /// All processes call this together. `copies` are global indices in any order.
    pub fn new(peers: &dyn Peers, bounds: &[usize], mut copies: Vec<u32>) -> Result<Self, String> {
        let (rank, size) = (peers.rank(), peers.size());
        let rising = bounds.windows(2).all(|pair| pair[0] <= pair[1]);
        if bounds.len() != size + 1 || !rising || bounds[size] > u32::MAX as usize {
            return Err("invalid bounds of a divided table".into());
        }
        let mine = bounds[rank]..bounds[rank + 1];
        copies.retain(|&name| !mine.contains(&(name as usize)));
        copies.par_sort_unstable();
        copies.dedup();
        if copies
            .last()
            .is_some_and(|&last| last as usize >= bounds[size])
        {
            return Err("copy of an unknown entry".into());
        }
        let before = copies.partition_point(|&name| (name as usize) < mine.start);
        let own = before..before + mine.len();
        let after = copies.split_off(before);
        let mut names = copies;
        names.extend(mine.clone().map(|name| name as u32));
        names.extend(after);
        let place = |name: usize| names.partition_point(|&other| (other as usize) < name);
        let ranges = (0..size).filter(|&r| r != rank);
        let ranges = ranges.map(|r| (r, place(bounds[r])..place(bounds[r + 1])));
        let take: Vec<_> = ranges.filter(|(_, range)| !range.is_empty()).collect();
        let mut wanted = vec![Vec::new(); size];
        for (r, range) in &take {
            let names = names[range.clone()].par_iter();
            wanted[*r] = names.map(|&n| f64::from(n)).collect();
        }
        let wanted = exchange_sized(peers, wanted)?;
        let mut give = Vec::new();
        for (r, wanted) in wanted.iter().enumerate().filter(|(_, row)| !row.is_empty()) {
            let place = |&name: &f64| {
                let name = name as usize;
                mine.contains(&name)
                    .then(|| (own.start + name - mine.start) as u32)
            };
            let places: Option<Vec<_>> = wanted.par_iter().map(place).collect();
            give.push((r, places.ok_or("wanted entry of another process")?));
        }
        Ok(Self {
            bounds: bounds.to_vec(),
            names,
            own,
            give,
            take,
        })
    }

    /// First entry of each process, then the number of all entries.
    pub fn bounds(&self) -> &[usize] {
        &self.bounds
    }

    /// Entries held here.
    pub fn len(&self) -> usize {
        self.names.len()
    }

    pub fn is_empty(&self) -> bool {
        self.names.is_empty()
    }

    /// Places of the own entries.
    pub fn own(&self) -> Range<usize> {
        self.own.clone()
    }

    /// Global index of an entry here.
    pub fn name(&self, place: usize) -> usize {
        self.names[place] as usize
    }

    /// Place of a global index, if this process holds the entry.
    pub fn place(&self, name: usize) -> Option<usize> {
        let first = self.names.get(self.own.start).map_or(0, |&n| n as usize);
        match name.checked_sub(first) {
            Some(k) if k < self.own.len() => Some(self.own.start + k),
            _ => self.names.binary_search(&(name as u32)).ok(),
        }
    }

    /// Processes that send here in [`Part::fill`].
    pub fn neighbours(&self) -> usize {
        self.take.len()
    }

    /// Puts the values of their owners into all copies.
    pub fn fill<const N: usize>(
        &self,
        peers: &dyn Peers,
        rows: &mut [[f64; N]],
    ) -> Result<(), String> {
        if rows.len() != self.len() {
            return Err("wrong length of a divided table".into());
        }
        let mut out = vec![Vec::new(); peers.size()];
        let given: Vec<Vec<f64>> = (self.give.par_iter())
            .map(|(_, places)| {
                let mut words = Vec::with_capacity(N * places.len());
                places.iter().for_each(|&i| words.extend(rows[i as usize]));
                words
            })
            .collect();
        for ((r, _), words) in self.give.iter().zip(given) {
            out[*r] = words;
        }
        let mut counts = vec![0; peers.size()];
        self.take
            .iter()
            .for_each(|(r, range)| counts[*r] = N * range.len());
        let found = peers.exchange(out, &counts)?;
        for (r, range) in &self.take {
            let words = found[*r].as_chunks::<N>().0;
            rows.get_mut(range.clone())
                .filter(|rows| rows.len() == words.len())
                .ok_or("short copies")?
                .copy_from_slice(words);
        }
        Ok(())
    }

    /// Computes the own rows from their places and copies the others.
    ///
    /// # Panics
    /// If there are no peers or they lose contact. No process can go on alone.
    pub fn rows<const N: usize>(
        &self,
        min_grain: NonZeroUsize,
        work: impl Fn(usize) -> [f64; N] + Sync + Send,
    ) -> Vec<[f64; N]> {
        let mut rows = vec![[0.; N]; self.len()];
        rows[self.own()]
            .par_iter_mut()
            .with_min_len(min_grain.get())
            .enumerate()
            .for_each(|(k, row)| *row = work(self.own.start + k));
        self.renew(&mut rows);
        rows
    }

    /// As [`Part::fill`] with the current peers.
    ///
    /// # Panics
    /// As [`Part::rows`].
    pub fn renew<const N: usize>(&self, rows: &mut [[f64; N]]) {
        let peers = current().expect("a divided table needs its peers");
        timed(Some(&*peers), "copies", || self.fill(&*peers, rows))
            .unwrap_or_else(|error| panic!("lost contact: {error}"));
    }
}

/// Runs `work` in one process after the other. Each starts from the values that
/// the one before returned, and all get the last ones. Sums over a divided table
/// then have the same rounding as over the whole one.
pub fn ordered<const N: usize>(
    peers: &dyn Peers,
    start: [f64; N],
    work: impl FnOnce([f64; N]) -> [f64; N],
) -> Result<[f64; N], String> {
    let (rank, size) = (peers.rank(), peers.size());
    let mut work = Some(work);
    let mut state = start;
    for turn in 0..size {
        if turn == rank
            && let Some(work) = work.take()
        {
            state = work(state);
        }
        let (mut out, mut counts) = (vec![Vec::new(); size], vec![0; size]);
        let next = turn + 1;
        if next < size && turn == rank {
            out[next] = state.to_vec();
        }
        if next < size && next == rank {
            counts[turn] = N;
        }
        let mut found = if next < size {
            peers.exchange(out, &counts)?
        } else {
            // The last process tells all others.
            let mut counts = vec![0; size];
            if rank != turn {
                counts[turn] = N;
            }
            let message = if rank == turn {
                state.to_vec()
            } else {
                Vec::new()
            };
            peers.broadcast(message, &counts)?
        };
        let found = std::mem::take(&mut found[turn]);
        if !found.is_empty() {
            state = found.try_into().map_err(|_| "short sum")?;
        }
    }
    Ok(state)
}

#[cfg(test)]
mod tests {
    use super::super::local;
    use super::*;

    #[test]
    fn copies_follow_their_owners() {
        let row = |name: usize| [name as f64, -0.5 * name as f64];
        for bounds in [vec![0, 4, 9, 20], vec![0, 0, 12, 20], vec![0, 20, 20, 20]] {
            local::run(3, |rank| {
                let peers = current().unwrap();
                let mine = bounds[rank]..bounds[rank + 1];
                // Every third entry, some of them own, and one of them twice.
                let copies = (0..20).step_by(3).chain([3]).collect();
                let part = Part::new(&*peers, &bounds, copies).unwrap();
                assert_eq!(part.own().len(), mine.len());
                let rows = part.rows(NonZeroUsize::MIN, |place| row(part.name(place)));
                for (place, found) in rows.iter().enumerate() {
                    assert_eq!(*found, row(part.name(place)));
                    assert_eq!(part.place(part.name(place)), Some(place));
                }
                for name in 0..20 {
                    let held = name % 3 == 0 || mine.contains(&name);
                    assert_eq!(part.place(name).is_some(), held);
                }
                assert!(Part::new(&*peers, &bounds, vec![20]).is_err());
            });
        }
    }

    #[test]
    fn ordered_sums_keep_the_rounding_of_one_process() {
        let value = |i: usize| (i as f64 * 0.7).sin() * 10_f64.powi(i as i32 % 9);
        let add = |range: Range<usize>, sum: f64| range.fold(sum, |sum, i| sum + value(i));
        let whole = add(0..1000, 0.1);
        for size in [1, 2, 7] {
            for sum in local::run(size, |rank| {
                let own = super::super::range(rank, size, 1000);
                ordered(&*current().unwrap(), [0.1], |[sum]| [add(own, sum)]).unwrap()
            }) {
                assert_eq!(sum, [whole]);
            }
        }
    }

    #[test]
    fn reductions_cover_all_processes() {
        for found in local::run(3, |rank| {
            let peers = current().unwrap();
            let mut sums = [rank as i64 - 5, i64::MAX, 7 * i64::from(rank == 1)];
            peers.sum(&mut sums).unwrap();
            let mut most = [rank as f64, -(rank as f64)];
            peers.most(&mut most).unwrap();
            (sums, most)
        }) {
            assert_eq!(found, ([-12, i64::MAX - 2, 7], [2., 0.]));
        }
    }
}
