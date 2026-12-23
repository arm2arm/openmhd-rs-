//! Processes that hold the same replicated state and share one solve.
//!
//! Every process runs the same program on the same data. Inside a scope a
//! kernel may split its work, exchange values and return the same result on
//! every process. A kernel that finds no scope does all the work itself.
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
    /// Take note of the wall time of a kernel. Kernels may contain others.
    fn record(&self, _kernel: &'static str, _seconds: f64) {}
}

/// Run `work` and report its wall time to `peers`.
pub fn timed<T>(peers: Option<&dyn Peers>, kernel: &'static str, work: impl FnOnce() -> T) -> T {
    let Some(peers) = peers else {
        return work();
    };
    let start = std::time::Instant::now();
    let value = work();
    peers.record(kernel, start.elapsed().as_secs_f64());
    value
}

/// As [`timed`], for the peers of the calling thread.
pub fn noted<T>(kernel: &'static str, work: impl FnOnce() -> T) -> T {
    timed(current().as_deref(), kernel, work)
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

/// Peers inside one process, one thread each, for tests.
pub mod local {
    use super::*;
    use std::sync::{Barrier, Mutex};

    type Mail = Mutex<Vec<Vec<Vec<f64>>>>;
    struct Member {
        rank: usize,
        size: usize,
        shared: Arc<(Barrier, Mail)>,
    }

    impl Peers for Member {
        fn rank(&self) -> usize {
            self.rank
        }
        fn size(&self) -> usize {
            self.size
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
        let shared = Arc::new((Barrier::new(size), Mutex::new(vec![Vec::new(); size])));
        std::thread::scope(|threads| {
            let started: Vec<_> = (0..size)
                .map(|rank| {
                    let shared = Arc::clone(&shared);
                    let work = &work;
                    threads.spawn(move || {
                        scope(Arc::new(Member { rank, size, shared }), || work(rank))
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
