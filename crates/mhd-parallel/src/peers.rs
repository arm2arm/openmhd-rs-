//! Processes that hold the same replicated state and share one solve.
//!
//! Every process runs the same program on the same data. Inside a scope a
//! kernel may split its work, exchange values and return the same result on
//! every process. A kernel that finds no scope does all the work itself.
use rayon::prelude::*;
use std::{cell::RefCell, sync::Arc};

/// Point-to-point exchange among processes numbered from zero.
pub trait Peers: Send + Sync {
    fn rank(&self) -> usize;
    fn size(&self) -> usize;
    /// Send `out[r]` to each process `r` and return what every process sent
    /// here. `counts[r]` is the number of values expected from `r`. The
    /// entries of this process are empty and zero. All processes call this in
    /// the same order.
    fn exchange(&self, out: Vec<Vec<f64>>, counts: &[usize]) -> Result<Vec<Vec<f64>>, String>;
    /// Like exchange, with independent local work that may run while
    /// messages are in flight. The callback must not communicate or enter
    /// profile stages. A synchronous transport completes the exchange first.
    fn exchange_during(
        &self,
        out: Vec<Vec<f64>>,
        counts: &[usize],
        ready: &mut dyn FnMut(),
    ) -> Result<Vec<Vec<f64>>, String> {
        let found = self.exchange(out, counts)?;
        ready();
        Ok(found)
    }
    /// Send one message to every other process and return the message of each,
    /// including this one. An implementation should not copy the message for
    /// every receiver, since it can be a table of the whole mesh.
    fn broadcast(&self, message: Vec<f64>, counts: &[usize]) -> Result<Vec<Vec<f64>>, String> {
        let rank = self.rank();
        let copy = |r| {
            if r == rank {
                Vec::new()
            } else {
                message.clone()
            }
        };
        let mut found = self.exchange((0..self.size()).map(copy).collect(), counts)?;
        found[rank] = message;
        Ok(found)
    }
    /// As [`Peers::broadcast`], with the messages of all processes one after another.
    fn gather(&self, message: Vec<f64>, counts: &[usize]) -> Result<Vec<f64>, String> {
        Ok(self.broadcast(message, counts)?.concat())
    }
    /// The length of the message that each process will send here, from the
    /// lengths of the own messages to each of them. Both are zero for this one.
    fn lengths(&self, own: &[usize]) -> Result<Vec<usize>, String> {
        let others = |r: usize| r != self.rank();
        let out = own.iter().enumerate();
        let out = out.map(|(r, &n)| others(r).then_some(n as f64).into_iter().collect());
        let ones: Vec<_> = (0..self.size()).map(|r| usize::from(others(r))).collect();
        let found = self.exchange(out.collect(), &ones)?;
        let count = |row: &Vec<f64>| row.first().map_or(0, |&n| n as usize);
        Ok(found.iter().map(count).collect())
    }
    /// Adds the numbers of all processes, entry by entry. Sums may wrap.
    fn sum(&self, values: &mut [i64]) -> Result<(), String> {
        let own = values.iter().map(|&x| f64::from_bits(x as u64)).collect();
        let found = self.broadcast(own, &others(self, values.len()))?;
        for (i, value) in values.iter_mut().enumerate() {
            let words = found.iter().map(|row| row[i].to_bits() as i64);
            *value = words.fold(0, i64::wrapping_add);
        }
        Ok(())
    }
    /// The largest number of all processes, entry by entry. No entry is NaN.
    fn most(&self, values: &mut [f64]) -> Result<(), String> {
        let found = self.broadcast(values.to_vec(), &others(self, values.len()))?;
        for (i, value) in values.iter_mut().enumerate() {
            let rows = found.iter().map(|row| row[i]);
            *value = rows.fold(f64::NEG_INFINITY, f64::max);
        }
        Ok(())
    }
    /// Whether the program reads the polygons of a mesh only for its own
    /// cells, those of [`range`]. A mesh then keeps no others.
    fn own_polygons(&self) -> bool {
        false
    }
    /// Take note of the wall time of a kernel. Kernels may contain others.
    fn record(&self, _kernel: &'static str, _seconds: f64) {}
    /// Present only inside an opt-in [profile::measure] scope.
    fn profiler(&self) -> Option<&profile::Meter> {
        None
    }
}

/// Run `work` and report its wall time to `peers`.
pub fn timed<T>(peers: Option<&dyn Peers>, kernel: &'static str, work: impl FnOnce() -> T) -> T {
    let _stage = crate::profile::stage(kernel);
    let Some(peers) = peers else {
        return work();
    };
    let start = std::time::Instant::now();
    let value = profile::within(peers, kernel, work);
    peers.record(kernel, start.elapsed().as_secs_f64());
    value
}

/// As [`timed`], for the peers of the calling thread.
pub fn noted<T>(kernel: &'static str, work: impl FnOnce() -> T) -> T {
    timed(current().as_deref(), kernel, work)
}

/// The same count for every process but this one.
fn others<P: Peers + ?Sized>(peers: &P, count: usize) -> Vec<usize> {
    let mut counts = vec![count; peers.size()];
    counts[peers.rank()] = 0;
    counts
}

/// As [`Peers::exchange`] for messages whose lengths only the sender knows.
/// Lengths travel first. The own message stays empty.
pub fn exchange_sized(peers: &dyn Peers, out: Vec<Vec<f64>>) -> Result<Vec<Vec<f64>>, String> {
    let own: Vec<_> = out.iter().map(Vec::len).collect();
    let counts = peers.lengths(&own)?;
    peers.exchange(out, &counts)
}

/// Send one message to all others and return the message of each process,
/// including the own one.
pub fn share(peers: &dyn Peers, message: Vec<f64>) -> Result<Vec<Vec<f64>>, String> {
    let counts = known(peers, message.len())?;
    peers.broadcast(message, &counts)
}

/// As [`share`], with the messages of all processes one after another.
pub fn share_joined(peers: &dyn Peers, message: Vec<f64>) -> Result<Vec<f64>, String> {
    let counts = known(peers, message.len())?;
    peers.gather(message, &counts)
}

/// Whether all processes of the calling thread hold the same numbers, bit for bit.
/// Without other processes this is true.
pub fn alike(numbers: &[f64]) -> bool {
    let Some(peers) = current().filter(|peers| peers.size() > 1) else {
        return true;
    };
    let mix = |sum: u64, x: u64| (sum.rotate_left(5) ^ x).wrapping_mul(0x9E37_79B9_7F4A_7C15);
    let pieces: Vec<u64> = (numbers.par_chunks(4096))
        .map(|piece| piece.iter().fold(0, |sum, x| mix(sum, x.to_bits())))
        .collect();
    let sum = pieces.into_iter().fold(numbers.len() as u64, mix);
    // Two halves, since a message holds numbers and not bits.
    let halves = [(sum >> 32) as f64, (sum & 0xFFFF_FFFF) as f64];
    let mut ends = [halves[0], halves[1], -halves[0], -halves[1]];
    peers.most(&mut ends).is_ok() && ends[0] == -ends[2] && ends[1] == -ends[3]
}

/// The lengths of the messages of all others, and zero for this process.
fn known(peers: &dyn Peers, own: usize) -> Result<Vec<usize>, String> {
    let mut counts = vec![0; peers.size()];
    counts[peers.rank()] = own as i64;
    peers.sum(&mut counts)?;
    counts[peers.rank()] = 0;
    Ok(counts.into_iter().map(|n| n as usize).collect())
}

thread_local! {
    static CURRENT: RefCell<Option<Arc<dyn Peers>>> = const { RefCell::new(None) };
}

struct Restore(Option<Arc<dyn Peers>>);
impl Drop for Restore {
    fn drop(&mut self) {
        CURRENT.with(|slot| *slot.borrow_mut() = self.0.take());
    }
}

/// Run `work` with `peers` available to the kernels it calls on this thread.
/// Tasks on other threads of a team do not see them, so that only the calling
/// thread communicates.
pub fn scope<T>(peers: Arc<dyn Peers>, work: impl FnOnce() -> T) -> T {
    let _restore = Restore(CURRENT.with(|slot| slot.borrow_mut().replace(peers)));
    work()
}

pub fn current() -> Option<Arc<dyn Peers>> {
    CURRENT.with(|slot| slot.borrow().clone())
}

mod layout;
pub mod profile;
pub use layout::PeerLayout;
mod part;
pub use part::{Part, ordered};
mod rows;
pub use rows::{
    Words, agree, map_dealt_rows, map_rows, own_range, range, share_rows, try_map_shared,
    try_own_shared, try_ranges_shared,
};

/// Peers inside one process, one thread each, for tests.
pub mod local {
    use super::*;
    use std::sync::{Barrier, Mutex};

    type Mail = Mutex<Vec<Vec<Vec<f64>>>>;
    struct Member {
        rank: usize,
        size: usize,
        own_polygons: bool,
        shared: Arc<(Barrier, Mail)>,
    }

    impl Peers for Member {
        fn rank(&self) -> usize {
            self.rank
        }
        fn size(&self) -> usize {
            self.size
        }
        fn own_polygons(&self) -> bool {
            self.own_polygons
        }
        fn exchange(&self, out: Vec<Vec<f64>>, counts: &[usize]) -> Result<Vec<Vec<f64>>, String> {
            let (barrier, mail) = &*self.shared;
            let post = |rows| mail.lock().expect("mail")[self.rank] = rows;
            assert!(out.len() == self.size && out[self.rank].is_empty());
            post(out);
            barrier.wait();
            let found: Vec<_> = {
                let mail = mail.lock().expect("mail");
                mail.iter().map(|rows| rows[self.rank].clone()).collect()
            };
            barrier.wait();
            if !found.iter().map(Vec::len).eq(counts.iter().copied()) {
                return Err("unexpected message length".into());
            }
            Ok(found)
        }
    }

    /// Run `work(rank)` on `size` threads that are peers of each other.
    pub fn run<T: Send>(size: usize, work: impl Fn(usize) -> T + Sync) -> Vec<T> {
        run_with(size, false, work)
    }

    /// As [`run`] for peers with [`Peers::own_polygons`].
    pub fn run_divided<T: Send>(size: usize, work: impl Fn(usize) -> T + Sync) -> Vec<T> {
        run_with(size, true, work)
    }

    fn run_with<T: Send>(
        size: usize,
        own_polygons: bool,
        work: impl Fn(usize) -> T + Sync,
    ) -> Vec<T> {
        let shared = Arc::new((Barrier::new(size), Mutex::new(vec![Vec::new(); size])));
        std::thread::scope(|threads| {
            let started: Vec<_> = (0..size)
                .map(|rank| {
                    let shared = Arc::clone(&shared);
                    let work = &work;
                    threads.spawn(move || {
                        let member = Member {
                            rank,
                            size,
                            own_polygons,
                            shared,
                        };
                        scope(Arc::new(member), || work(rank))
                    })
                })
                .collect();
            let joined = started.into_iter().map(|t| t.join().expect("peer"));
            joined.collect()
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_shared_message_reaches_every_process() {
        let found = local::run(3, |rank| {
            share(&*current().unwrap(), vec![rank as f64; 2 * rank]).unwrap()
        });
        for messages in found {
            assert_eq!(messages, [vec![], vec![1.; 2], vec![2.; 4]]);
        }
        for joined in local::run(3, |rank| {
            share_joined(&*current().unwrap(), vec![rank as f64; 2 * rank]).unwrap()
        }) {
            assert_eq!(joined, [1., 1., 2., 2., 2., 2.]);
        }
    }

    #[test]
    fn peers_exchange_unequal_messages_and_the_scope_ends() {
        let sums = local::run(3, |rank| {
            let peers = current().unwrap();
            let message = |from: usize, to: usize| vec![(10 * from + to) as f64; from + to];
            let mut total = 0.;
            for _ in 0..4 {
                let out = |to| {
                    if to == rank {
                        Vec::new()
                    } else {
                        message(rank, to)
                    }
                };
                let counts: Vec<_> = (0..3)
                    .map(|r| if r == rank { 0 } else { r + rank })
                    .collect();
                let got = peers.exchange((0..3).map(out).collect(), &counts).unwrap();
                for (from, row) in got.iter().enumerate().filter(|(r, _)| *r != rank) {
                    assert_eq!(*row, message(from, rank));
                    total += row.iter().sum::<f64>();
                }
            }
            total
        });
        assert_eq!(sums, [4. * (10. + 40.), 4. * (1. + 63.), 4. * (4. + 36.)]);
        assert!(current().is_none());
    }
}
