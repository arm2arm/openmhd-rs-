//! Opt-in per-rank communication accounting. Intercept the caller's
//! peer API, preserving specialized collectives and the existing scope.
//! No profiling operation initiates a peer exchange.
use super::{Peers, current, scope};
use std::collections::BTreeMap;
use std::sync::{Arc, Mutex};
use std::time::{Duration, Instant};

/// Inclusive work in one or more invocations of a named phase.
/// Word counts describe logical 64-bit payloads, excluding self copies.
/// They are independent of MPI's choice of collective algorithm.
#[derive(Clone, Copy, Debug, Default)]
pub struct Statistics {
    pub invocations: u64,
    pub elapsed: Duration,
    /// Peer operations, including empty and rejected calls.
    pub calls: u64,
    /// Includes time waiting for remote ranks.
    pub communication: Duration,
    /// Successful exchanges, length exchanges, broadcasts and gathers.
    pub sent: u64,
    pub received: u64,
    /// Local input words for successful sum and maximum reductions.
    pub reduced: u64,
}

#[derive(Clone, Debug, Default)]
pub struct Report {
    pub total: Statistics,
    /// Parents include their children. Never sum across nested phases.
    pub phases: BTreeMap<&'static str, Statistics>,
}

/// The scoped counter shared by timing hooks and the peer adapter.
#[derive(Default)]
pub struct Meter(Mutex<Report>);

impl Meter {
    fn request<T>(
        &self,
        [tx, rx, red]: [usize; 3],
        call: impl FnOnce() -> Result<T, String>,
    ) -> Result<T, String> {
        let start = Instant::now();
        let reply = call();
        let elapsed = start.elapsed();
        let mut data = self.0.lock().expect("profile");
        let s = &mut data.total;
        s.calls += 1;
        s.communication += elapsed;
        if reply.is_ok() {
            s.sent += tx as u64;
            s.received += rx as u64;
            s.reduced += red as u64;
        }
        reply
    }

    fn phase<T>(&self, name: &'static str, work: impl FnOnce() -> T) -> T {
        let before = self.0.lock().expect("profile").total;
        let start = Instant::now();
        let value = work();
        let elapsed = start.elapsed();
        let mut data = self.0.lock().expect("profile");
        let after = data.total;
        let phase = data.phases.entry(name).or_default();
        phase.invocations += 1;
        phase.elapsed += elapsed;
        phase.calls += after.calls - before.calls;
        phase.communication += after.communication - before.communication;
        phase.sent += after.sent - before.sent;
        phase.received += after.received - before.received;
        phase.reduced += after.reduced - before.reduced;
        value
    }
}

pub(super) fn within<T>(peers: &dyn Peers, name: &'static str, work: impl FnOnce() -> T) -> T {
    match peers.profiler() {
        Some(meter) => meter.phase(name, work),
        None => work(),
    }
}

/// Record an additional inclusive phase only when profiling is enabled.
/// Existing [super::timed] kernels are included automatically.
pub fn phase<T>(name: &'static str, work: impl FnOnce() -> T) -> T {
    match current() {
        Some(p) => within(&*p, name, work),
        None => work(),
    }
}

/// Run on the supplied peers with rank-local counters. Measure calls
/// through this thread's [current] peers only. Use one scope per rank on
/// the communication thread. A borrowed or retained unwrapped peer is
/// outside this profile.
pub fn measure<T>(peers: Arc<dyn Peers>, work: impl FnOnce() -> T) -> (T, Report) {
    let wrapper = Arc::new(Measured {
        peers,
        meter: Meter::default(),
    });
    let start = Instant::now();
    let value = scope(wrapper.clone(), work);
    let elapsed = start.elapsed();
    let mut report = std::mem::take(&mut *wrapper.meter.0.lock().expect("profile"));
    report.total.elapsed = elapsed;
    report.total.invocations = 1;
    (value, report)
}

struct Measured {
    peers: Arc<dyn Peers>,
    meter: Meter,
}

impl Measured {
    fn payload(&self, n: usize, counts: &[usize]) -> [usize; 3] {
        let others = self.size() - 1;
        [n * others, counts.iter().sum(), 0]
    }
}

impl Peers for Measured {
    fn rank(&self) -> usize {
        self.peers.rank()
    }
    fn size(&self) -> usize {
        self.peers.size()
    }
    fn own_polygons(&self) -> bool {
        self.peers.own_polygons()
    }
    fn record(&self, kernel: &'static str, seconds: f64) {
        self.peers.record(kernel, seconds);
    }
    fn profiler(&self) -> Option<&Meter> {
        Some(&self.meter)
    }

    fn exchange(&self, out: Vec<Vec<f64>>, counts: &[usize]) -> Result<Vec<Vec<f64>>, String> {
        let tx = out.iter().map(Vec::len).sum();
        self.meter.request([tx, counts.iter().sum(), 0], || {
            self.peers.exchange(out, counts)
        })
    }

    fn broadcast(&self, message: Vec<f64>, counts: &[usize]) -> Result<Vec<Vec<f64>>, String> {
        self.meter.request(self.payload(message.len(), counts), || {
            self.peers.broadcast(message, counts)
        })
    }

    fn gather(&self, message: Vec<f64>, counts: &[usize]) -> Result<Vec<f64>, String> {
        self.meter.request(self.payload(message.len(), counts), || {
            self.peers.gather(message, counts)
        })
    }

    fn lengths(&self, own: &[usize]) -> Result<Vec<usize>, String> {
        let other = self.size() - 1;
        self.meter
            .request([other, other, 0], || self.peers.lengths(own))
    }

    fn sum(&self, values: &mut [i64]) -> Result<(), String> {
        self.meter
            .request([0, 0, values.len()], || self.peers.sum(values))
    }

    fn most(&self, values: &mut [f64]) -> Result<(), String> {
        self.meter
            .request([0, 0, values.len()], || self.peers.most(values))
    }
}

#[cfg(test)]
mod tests;
