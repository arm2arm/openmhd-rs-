//! Peers over MPI for programs that hold the same state on every rank.
//!
//! The program runs on its own thread and may use a Rayon team. All MPI calls
//! stay on the thread that initialized MPI, which serves the exchanges in
//! order.
use mhd_parallel::peers::{self, Peers};
use mpi::{topology::SimpleCommunicator, traits::*};
use std::collections::BTreeMap;
use std::sync::{
    Arc, Mutex,
    mpsc::{Receiver, RecvError, Sender, TryRecvError, channel},
};

type Table = Vec<Vec<f64>>;
type Reply = Result<Table, String>;
/// What this rank sends.
enum Outgoing {
    /// One message for each peer.
    Each(Table),
    /// The same message for all peers.
    Same(Vec<f64>),
}

/// The messages and the number of words expected from each peer.
type Request = (Outgoing, Vec<usize>);

struct Link {
    rank: usize,
    size: usize,
    own_polygons: bool,
    ends: Mutex<(Sender<Request>, Receiver<Reply>)>,
    times: Arc<Times>,
}

/// Calls, total seconds and largest resident memory of each recorded kernel.
type Times = Mutex<BTreeMap<&'static str, (u64, f64, u64)>>;

/// Shorter calls do not read the memory.
const MEMORY_SECONDS: f64 = 0.01;

/// Resident memory of this process in bytes, or 0 where Linux does not
/// report it.
fn resident() -> u64 {
    let status = std::fs::read_to_string("/proc/self/status").unwrap_or_default();
    let line = status.lines().find_map(|l| l.strip_prefix("VmRSS:"));
    let number = line.and_then(|l| l.split_whitespace().next());
    number.and_then(|n| n.parse().ok()).unwrap_or(0) * 1024
}

/// Poll for a while before sleeping, since most answers take microseconds.
fn receive<T>(from: &Receiver<T>) -> Result<T, RecvError> {
    for _ in 0..20_000 {
        match from.try_recv() {
            Err(TryRecvError::Empty) => std::hint::spin_loop(),
            other => return other.map_err(|_| RecvError),
        }
    }
    from.recv()
}

impl Link {
    fn ask(&self, out: Outgoing, counts: &[usize]) -> Reply {
        let ends = self.ends.lock().map_err(|_| "peer thread stopped")?;
        let stopped = |_| "MPI thread stopped".to_string();
        let request = (out, counts.to_vec());
        ends.0.send(request).map_err(|_| stopped(RecvError))?;
        receive(&ends.1).map_err(stopped)?
    }
}

impl Peers for Link {
    fn rank(&self) -> usize {
        self.rank
    }
    fn size(&self) -> usize {
        self.size
    }
    fn own_polygons(&self) -> bool {
        self.own_polygons
    }
    fn exchange(&self, out: Table, counts: &[usize]) -> Reply {
        let valid = out.len() == self.size
            && counts.len() == self.size
            && out[self.rank].is_empty()
            && counts[self.rank] == 0;
        if !valid {
            return Err("invalid peer message table".into());
        }
        self.ask(Outgoing::Each(out), counts)
    }
    fn broadcast(&self, message: Vec<f64>, counts: &[usize]) -> Reply {
        if counts.len() != self.size || counts[self.rank] != 0 {
            return Err("invalid peer message table".into());
        }
        self.ask(Outgoing::Same(message), counts)
    }
    fn record(&self, kernel: &'static str, seconds: f64) {
        if let Ok(mut times) = self.times.lock() {
            let entry = times.entry(kernel).or_default();
            entry.0 += 1;
            entry.1 += seconds;
            if seconds >= MEMORY_SECONDS {
                entry.2 = entry.2.max(resident());
            }
        }
    }
}

fn exchange(world: &SimpleCommunicator, out: Outgoing, counts: &[usize]) -> Reply {
    let rank = world.rank() as usize;
    let row = |r: usize| match &out {
        Outgoing::Each(rows) => &rows[r][..],
        Outgoing::Same(_) if r == rank => &[],
        Outgoing::Same(message) => &message[..],
    };
    let mut found: Table = counts.iter().map(|&n| vec![0.; n]).collect();
    let mut done = Vec::new();
    let mut received = 0;
    mpi::request::multiple_scope(2 * counts.len(), |scope, requests| {
        let ranks = |r: usize| world.process_at_rank(r as i32);
        for (r, row) in found.iter_mut().enumerate().filter(|(_, v)| !v.is_empty()) {
            requests.add(ranks(r).immediate_receive_into(scope, &mut row[..]));
            received += 1;
        }
        for r in (0..counts.len()).filter(|&r| !row(r).is_empty()) {
            requests.add(ranks(r).immediate_send(scope, row(r)));
        }
        requests.wait_all(&mut done);
        let mut full = true;
        for (i, status, row) in &done {
            if *i < received {
                full &= status.count(f64::equivalent_datatype()) as usize == row.len();
            }
        }
        full
    })
    .then_some(())
    .ok_or("short peer message")?;
    drop(done);
    if let Outgoing::Same(message) = out {
        found[rank] = message;
    }
    Ok(found)
}

/// Run `work` on this rank with all ranks of `world` as its peers. Print the
/// recorded times at the end, and the largest resident memory in GB at the end
/// of each kernel.
pub fn run<T: Send>(world: &SimpleCommunicator, work: impl FnOnce() -> T + Send) -> T {
    run_with(world, false, work)
}

/// As [`run`] for a program that reads the polygons of its own cells only.
pub fn run_divided<T: Send>(world: &SimpleCommunicator, work: impl FnOnce() -> T + Send) -> T {
    run_with(world, true, work)
}

fn run_with<T: Send>(
    world: &SimpleCommunicator,
    own_polygons: bool,
    work: impl FnOnce() -> T + Send,
) -> T {
    let (rank, size) = (world.rank() as usize, world.size() as usize);
    let (ask, asked) = channel();
    let (tell, told) = channel();
    let times = Arc::<Times>::default();
    let link = Link {
        times: Arc::clone(&times),
        rank,
        size,
        own_polygons,
        ends: Mutex::new((ask, told)),
    };
    let value = std::thread::scope(|threads| {
        let program = threads.spawn(move || peers::scope(Arc::new(link), work));
        // The link closes its end when the program has finished.
        while let Ok((out, counts)) = receive(&asked) {
            if tell.send(exchange(world, out, &counts)).is_err() {
                break;
            }
        }
        match program.join() {
            Ok(value) => value,
            Err(panic) => std::panic::resume_unwind(panic),
        }
    });
    for (kernel, (calls, seconds, memory)) in times.lock().expect("times").iter() {
        println!("TIME {rank} {seconds:.3} {calls} {kernel}");
        if *memory > 0 {
            println!("MEMORY {rank} {:.3} {kernel}", *memory as f64 / 1e9);
        }
    }
    value
}
