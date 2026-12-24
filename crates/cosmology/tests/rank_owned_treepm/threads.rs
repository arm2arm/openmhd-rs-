//! In-process ranks for tests: one thread per rank and an all-gather through
//! shared slots. Every collective must be entered by all ranks, as with MPI.
use mhd_parallel::{layout::Layout, reduction::Reductions, with_team};
use std::{
    num::NonZeroUsize,
    sync::{Barrier, Mutex},
};

struct Shared {
    slots: Vec<Mutex<Vec<u8>>>,
    barrier: Barrier,
}

pub struct ThreadLayout<'a> {
    shared: &'a Shared,
    rank: usize,
    workers: NonZeroUsize,
}

pub fn run<T: Send>(
    ranks: usize,
    workers: usize,
    work: impl Fn(&ThreadLayout<'_>) -> T + Sync,
) -> Vec<T> {
    let shared = Shared {
        slots: (0..ranks).map(|_| Mutex::default()).collect(),
        barrier: Barrier::new(ranks),
    };
    std::thread::scope(|scope| {
        let teams: Vec<_> = (0..ranks)
            .map(|rank| {
                let (shared, work) = (&shared, &work);
                scope.spawn(move || {
                    work(&ThreadLayout {
                        shared,
                        rank,
                        workers: NonZeroUsize::new(workers).unwrap(),
                    })
                })
            })
            .collect();
        teams.into_iter().map(|t| t.join().unwrap()).collect()
    })
}

impl ThreadLayout<'_> {
    fn gather(&self, bytes: Vec<u8>) -> Vec<Vec<u8>> {
        *self.shared.slots[self.rank].lock().unwrap() = bytes;
        self.shared.barrier.wait();
        let all = self
            .shared
            .slots
            .iter()
            .map(|s| s.lock().unwrap().clone())
            .collect();
        self.shared.barrier.wait();
        all
    }

    fn words(&self, local: &[u64]) -> Vec<Vec<u64>> {
        self.gather(local.iter().flat_map(|w| w.to_le_bytes()).collect())
            .into_iter()
            .map(|row| {
                row.as_chunks()
                    .0
                    .iter()
                    .map(|w| u64::from_le_bytes(*w))
                    .collect()
            })
            .collect()
    }
}

impl Layout for ThreadLayout<'_> {
    fn rank(&self) -> usize {
        self.rank
    }
    fn ranks(&self) -> NonZeroUsize {
        NonZeroUsize::new(self.shared.slots.len()).unwrap()
    }
    fn agree(&self, generation: &[u8]) -> Result<(), String> {
        if self
            .gather(generation.to_vec())
            .iter()
            .any(|g| g != generation)
        {
            return Err("ranks disagree".into());
        }
        Ok(())
    }
    fn with_local_team<T, F>(&self, compute: F) -> Result<T, String>
    where
        T: Send,
        F: FnOnce() -> T + Send,
    {
        with_team(self.workers, compute)
    }
    fn packets<F>(&self, _: &[usize], _: F) -> Result<Vec<Vec<u8>>, String>
    where
        F: Fn(usize) -> Result<Vec<u8>, String> + Send + Sync,
    {
        Err("global packets are not part of the rank-owned method".into())
    }
    fn peer_messages(&self, out: &[Vec<u8>]) -> Result<Vec<Vec<u8>>, String> {
        assert!(out[self.rank].is_empty() && out.len() == self.ranks().get());
        let mut framed = Vec::new();
        for body in out {
            framed.extend_from_slice(&(body.len() as u64).to_le_bytes());
            framed.extend_from_slice(body);
        }
        Ok(self
            .gather(framed)
            .into_iter()
            .map(|row| {
                let mut at = 0;
                for to in 0.. {
                    let n = u64::from_le_bytes(row[at..at + 8].try_into().unwrap()) as usize;
                    at += 8;
                    if to == self.rank {
                        return row[at..at + n].to_vec();
                    }
                    at += n;
                }
                unreachable!()
            })
            .collect())
    }
}

impl Reductions for ThreadLayout<'_> {
    fn sum_words<const N: usize>(&self, local: [i64; N]) -> [i64; N] {
        let rows = self.words(&local.map(|x| x as u64));
        std::array::from_fn(|i| rows.iter().map(|r| r[i] as i64).sum())
    }
    fn maxima<const N: usize>(&self, local: [f64; N]) -> [f64; N] {
        let rows = self.words(&local.map(f64::to_bits));
        std::array::from_fn(|i| {
            rows.iter()
                .map(|r| f64::from_bits(r[i]))
                .fold(f64::NEG_INFINITY, f64::max)
        })
    }
    fn broadcast_row(&self, owner: usize, row: &mut [f64]) {
        let rows = self.words(&row.iter().map(|x| x.to_bits()).collect::<Vec<_>>());
        for (x, &w) in row.iter_mut().zip(&rows[owner]) {
            *x = f64::from_bits(w);
        }
    }
}
