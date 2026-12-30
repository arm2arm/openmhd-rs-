//! Peers over MPI for programs that hold the same state on every rank.
//!
//! All MPI calls stay on the thread that initialized MPI. With [`run`] the program
//! has its own thread and may use any Rayon team, and the first thread serves the
//! exchanges in order. With [`run_here`] the program itself stays on that thread.
//! This saves the handover between two threads, which takes about a millisecond
//! where both share one core.
use mhd_parallel::peers::{self, Peers};
#[cfg(feature = "wave-profile")]
use mhd_parallel::profile;
use mpi::{
    Count, collective::SystemOperation, datatype::PartitionMut, topology::SimpleCommunicator,
    traits::*,
};
use std::cell::RefCell;
use std::collections::BTreeMap;
use std::sync::{
    Arc, Mutex,
    mpsc::{Receiver, RecvError, Sender, TryRecvError, channel},
};

type Table = Vec<Vec<f64>>;
type Reply = Result<Answer, String>;

/// What all ranks do next.
enum Request {
    /// One message for each peer, and the number of words expected from each.
    Each(Table, Vec<usize>, Option<Sender<()>>),
    /// The same message for all peers.
    Same(Vec<f64>, Vec<usize>),
    /// As `Same`, with one answer for all.
    Joined(Vec<f64>, Vec<usize>),
    /// One number for each peer.
    Lengths(Vec<u64>),
    Sum(Vec<i64>),
    Most(Vec<f64>),
}

enum Answer {
    Table(Table),
    Lengths(Vec<u64>),
    Words(Vec<i64>),
    Floats(Vec<f64>),
}

struct Link {
    rank: usize,
    size: usize,
    own_polygons: bool,
    polls: u32,
    /// Ways to and from the MPI thread, unless the program runs there.
    ends: Option<Mutex<(Sender<Request>, Receiver<Reply>)>>,
    times: Arc<Times>,
}

thread_local! {
    /// The processes to talk to, on the MPI thread of a program under [`run_here`].
    static HERE: RefCell<Option<SimpleCommunicator>> = const { RefCell::new(None) };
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

/// Poll for a while before sleeping, since most answers take microseconds. With
/// a single core for both threads, polling only keeps the other one waiting.
fn receive<T>(from: &Receiver<T>, polls: u32) -> Result<T, RecvError> {
    for _ in 0..polls {
        match from.try_recv() {
            Err(TryRecvError::Empty) => std::hint::spin_loop(),
            other => return other.map_err(|_| RecvError),
        }
    }
    from.recv()
}

fn polls() -> u32 {
    let cores = std::thread::available_parallelism().map_or(1, usize::from);
    if cores > 1 { 20_000 } else { 0 }
}

impl Link {
    fn ask(&self, request: Request) -> Reply {
        #[cfg(feature = "wave-profile")]
        let _link = profile::stage("link");
        let Some(ends) = &self.ends else {
            return HERE.with_borrow(|world| match world {
                Some(world) => serve(world, request),
                None => Err("only the MPI thread can talk to peers".into()),
            });
        };
        let ends = ends.lock().map_err(|_| "peer thread stopped")?;
        let stopped = |_| "MPI thread stopped".to_string();
        ends.0.send(request).map_err(|_| stopped(RecvError))?;
        receive(&ends.1, self.polls).map_err(stopped)?
    }
    fn validate(&self, out: &Table, counts: &[usize]) -> Result<(), String> {
        if out.len() != self.size
            || counts.len() != self.size
            || !out[self.rank].is_empty()
            || counts[self.rank] != 0
        {
            return Err("invalid peer message table".into());
        }
        Ok(())
    }

    fn table(&self, request: Request) -> Result<Table, String> {
        match self.ask(request)? {
            Answer::Table(table) => Ok(table),
            _ => Err("wrong answer of the MPI thread".into()),
        }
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
    fn exchange(&self, out: Table, counts: &[usize]) -> Result<Table, String> {
        self.validate(&out, counts)?;
        self.table(Request::Each(out, counts.to_vec(), None))
    }
    fn exchange_during(
        &self,
        out: Table,
        counts: &[usize],
        ready: &mut dyn FnMut(),
    ) -> Result<Table, String> {
        // With run_here the caller is the MPI thread. No asynchronous
        // progress is assumed, so use the synchronous schedule there.
        let Some(ends) = &self.ends else {
            let found = self.exchange(out, counts)?;
            ready();
            return Ok(found);
        };
        self.validate(&out, counts)?;
        #[cfg(feature = "wave-profile")]
        let _link = profile::stage("link");
        let ends = ends.lock().map_err(|_| "peer thread stopped")?;
        #[cfg(feature = "wave-profile")]
        let nonempty = counts.iter().any(|&n| n > 0) || out.iter().any(|row| !row.is_empty());
        let (posted, start) = channel();
        let request = Request::Each(out, counts.to_vec(), Some(posted));
        ends.0.send(request).map_err(|_| "MPI thread stopped")?;
        receive(&start, self.polls).map_err(|_| "MPI thread stopped before posting")?;
        {
            // Posting has ended on the MPI thread. The driver now owns the
            // profile stack through completion, so work and wait never overlap
            // in the exclusive clock.
            #[cfg(feature = "wave-profile")]
            let _work = profile::stage(if nonempty {
                "mpi_callback"
            } else {
                "mpi_empty_callback"
            });
            ready();
        }
        #[cfg(feature = "wave-profile")]
        let _wait = profile::stage("mpi_wait");
        let answer = match ends.1.try_recv() {
            Ok(reply) => {
                #[cfg(feature = "wave-profile")]
                let _complete = nonempty.then(|| profile::stage("mpi_reply_ready"));
                reply
            }
            Err(TryRecvError::Empty) => {
                receive(&ends.1, self.polls).map_err(|_| "MPI thread stopped")?
            }
            Err(TryRecvError::Disconnected) => return Err("MPI thread stopped".into()),
        };
        match answer? {
            Answer::Table(table) => Ok(table),
            _ => Err("wrong answer of the MPI thread".into()),
        }
    }
    fn broadcast(&self, message: Vec<f64>, counts: &[usize]) -> Result<Table, String> {
        if counts.len() != self.size || counts[self.rank] != 0 {
            return Err("invalid peer message table".into());
        }
        self.table(Request::Same(message, counts.to_vec()))
    }
    fn gather(&self, message: Vec<f64>, counts: &[usize]) -> Result<Vec<f64>, String> {
        if counts.len() != self.size || counts[self.rank] != 0 {
            return Err("invalid peer message table".into());
        }
        match self.ask(Request::Joined(message, counts.to_vec()))? {
            Answer::Floats(all) => Ok(all),
            _ => Err("wrong answer of the MPI thread".into()),
        }
    }
    fn lengths(&self, own: &[usize]) -> Result<Vec<usize>, String> {
        if own.len() != self.size {
            return Err("invalid peer message table".into());
        }
        let own = own.iter().map(|&n| n as u64).collect();
        match self.ask(Request::Lengths(own))? {
            Answer::Lengths(found) => Ok(found.into_iter().map(|n| n as usize).collect()),
            _ => Err("wrong answer of the MPI thread".into()),
        }
    }
    fn sum(&self, values: &mut [i64]) -> Result<(), String> {
        match self.ask(Request::Sum(values.to_vec()))? {
            Answer::Words(found) => values.copy_from_slice(&found),
            _ => return Err("wrong answer of the MPI thread".into()),
        }
        Ok(())
    }
    fn most(&self, values: &mut [f64]) -> Result<(), String> {
        match self.ask(Request::Most(values.to_vec()))? {
            Answer::Floats(found) => values.copy_from_slice(&found),
            _ => return Err("wrong answer of the MPI thread".into()),
        }
        Ok(())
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

/// Largest number of words in one reduction.
const WORDS: usize = 1 << 24;

fn serve(world: &SimpleCommunicator, request: Request) -> Reply {
    match request {
        Request::Each(out, counts, posted) => {
            exchange(world, &out, &counts, posted).map(Answer::Table)
        }
        Request::Same(message, counts) => broadcast(world, message, &counts).map(Answer::Table),
        Request::Joined(message, counts) => {
            let (all, _) = gathered(world, &message, &counts)?;
            Ok(Answer::Floats(all))
        }
        Request::Lengths(own) => {
            let mut found = vec![0_u64; own.len()];
            #[cfg(feature = "wave-profile")]
            profile::traffic("lengths", |_| (1, 1));
            #[cfg(feature = "wave-profile")]
            let _mpi = profile::stage("mpi_lengths");
            world.all_to_all_into(&own[..], &mut found[..]);
            Ok(Answer::Lengths(found))
        }
        Request::Sum(own) => {
            let mut found = vec![0_i64; own.len()];
            for (own, found) in own.chunks(WORDS).zip(found.chunks_mut(WORDS)) {
                #[cfg(feature = "wave-profile")]
                profile::traffic("sum", |_| (own.len(), own.len()));
                #[cfg(feature = "wave-profile")]
                let _mpi = profile::stage("mpi_sum");
                world.all_reduce_into(own, found, SystemOperation::sum());
            }
            Ok(Answer::Words(found))
        }
        Request::Most(own) => {
            let mut found = vec![0_f64; own.len()];
            for (own, found) in own.chunks(WORDS).zip(found.chunks_mut(WORDS)) {
                #[cfg(feature = "wave-profile")]
                profile::traffic("max", |_| (own.len(), own.len()));
                #[cfg(feature = "wave-profile")]
                let _mpi = profile::stage("mpi_max");
                world.all_reduce_into(own, found, SystemOperation::max());
            }
            Ok(Answer::Floats(found))
        }
    }
}

/// Only ranks with something to say to each other exchange messages.
fn exchange(
    world: &SimpleCommunicator,
    out: &[Vec<f64>],
    counts: &[usize],
    posted: Option<Sender<()>>,
) -> Result<Table, String> {
    #[cfg(feature = "wave-profile")]
    profile::traffic("point", |r| (out[r].len(), counts[r]));
    let mut found: Table = counts.iter().map(|&n| vec![0.; n]).collect();
    #[cfg(feature = "wave-profile")]
    {
        profile::metric("tmp.mpi_send", out.iter().map(profile::capacity).sum());
        profile::metric("tmp.mpi_receive", found.iter().map(profile::capacity).sum());
    }
    let mut done = Vec::new();
    let mut received = 0;
    let sent = out.iter().filter(|row| !row.is_empty()).count();
    let wanted = counts.iter().filter(|&&n| n > 0).count();
    mpi::request::multiple_scope(sent + wanted, |scope, requests| {
        #[cfg(feature = "wave-profile")]
        let post = profile::stage("mpi_post");
        let ranks = |r: usize| world.process_at_rank(r as i32);
        for (r, row) in found.iter_mut().enumerate().filter(|(_, v)| !v.is_empty()) {
            requests.add(ranks(r).immediate_receive_into(scope, &mut row[..]));
            received += 1;
        }
        for (r, row) in out.iter().enumerate().filter(|(_, v)| !v.is_empty()) {
            requests.add(ranks(r).immediate_send(scope, &row[..]));
        }
        #[cfg(feature = "wave-profile")]
        drop(post);
        #[cfg(feature = "wave-profile")]
        let _wait = posted.is_none().then(|| profile::stage("mpi_wait"));
        // Even a disconnected driver cannot leave live requests behind.
        if let Some(posted) = posted {
            let _ = posted.send(());
        }
        requests.wait_all(&mut done);
        #[cfg(feature = "wave-profile")]
        drop(_wait);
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
    Ok(found)
}

/// The messages of all ranks one after another, and their lengths.
fn gathered(
    world: &SimpleCommunicator,
    message: &[f64],
    counts: &[usize],
) -> Result<(Vec<f64>, Vec<Count>), String> {
    let rank = world.rank() as usize;
    let mut sizes = Vec::with_capacity(counts.len());
    let mut offsets = Vec::with_capacity(counts.len());
    let mut end: Count = 0;
    for (r, &n) in counts.iter().enumerate() {
        let n = if r == rank { message.len() } else { n };
        let n = Count::try_from(n).map_err(|_| "message exceeds the MPI count range")?;
        sizes.push(n);
        offsets.push(end);
        end = end
            .checked_add(n)
            .ok_or("messages exceed the MPI count range")?;
    }
    let mut all = vec![0.; end as usize];
    #[cfg(feature = "wave-profile")]
    profile::metric("tmp.gather_joined", profile::capacity(&all));
    {
        let mut target = PartitionMut::new(&mut all[..], &sizes[..], &offsets[..]);
        #[cfg(feature = "wave-profile")]
        profile::traffic("gather", |r| (message.len(), counts[r]));
        #[cfg(feature = "wave-profile")]
        let _mpi = profile::stage("mpi_gather");
        world.all_gather_varcount_into(message, &mut target);
    }
    Ok((all, sizes))
}

fn broadcast(
    world: &SimpleCommunicator,
    message: Vec<f64>,
    counts: &[usize],
) -> Result<Table, String> {
    let rank = world.rank() as usize;
    let (all, sizes) = gathered(world, &message, counts)?;
    let mut rest = &all[..];
    let mut found = Vec::with_capacity(sizes.len());
    for (r, &n) in sizes.iter().enumerate() {
        let (row, more) = rest.split_at(n as usize);
        rest = more;
        found.push(if r == rank { Vec::new() } else { row.to_vec() });
    }
    found[rank] = message;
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

/// As [`run`] with the program on the calling thread, which becomes the first of the
/// Rayon team. The program must talk to its peers from this thread only, so not from
/// inside parallel loops or another team.
pub fn run_here<T>(world: &SimpleCommunicator, work: impl FnOnce() -> T) -> T {
    mhd_parallel::lead_team().expect("a Rayon team that starts here");
    let times = Arc::<Times>::default();
    let link = Link {
        times: Arc::clone(&times),
        rank: world.rank() as usize,
        size: world.size() as usize,
        own_polygons: false,
        polls: 0,
        ends: None,
    };
    HERE.set(Some(world.duplicate()));
    let value = peers::scope(Arc::new(link), work);
    HERE.set(None);
    print(&times, world.rank());
    value
}

fn print(times: &Times, rank: i32) {
    for (kernel, (calls, seconds, memory)) in times.lock().expect("times").iter() {
        println!("TIME {rank} {seconds:.3} {calls} {kernel}");
        if *memory > 0 {
            println!("MEMORY {rank} {:.3} {kernel}", *memory as f64 / 1e9);
        }
    }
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
        polls: polls(),
        ends: Some(Mutex::new((ask, told))),
    };
    let value = std::thread::scope(|threads| {
        // Not on a Rayon worker: these programs start their own team of threads.
        let program = threads.spawn(move || peers::scope(Arc::new(link), work));
        // The link closes its end when the program has finished.
        while let Ok(request) = receive(&asked, polls()) {
            if tell.send(serve(world, request)).is_err() {
                break;
            }
        }
        match program.join() {
            Ok(value) => value,
            Err(panic) => std::panic::resume_unwind(panic),
        }
    });
    print(&times, world.rank());
    value
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;

    /// The local peer mock is synchronous. Exercise the actual driver's
    /// posting and completion channels separately from transport progress.
    #[test]
    fn local_work_can_finish_before_the_server_replies() {
        let (ask, requests) = channel();
        let (reply, responses) = channel();
        let (finished, work) = channel();
        let link = Link {
            rank: 0,
            size: 2,
            own_polygons: false,
            polls: 0,
            ends: Some(Mutex::new((ask, responses))),
            times: Arc::default(),
        };
        let server = std::thread::spawn(move || {
            let Request::Each(out, counts, Some(posted)) = requests.recv().unwrap() else {
                panic!("expected an exchange with notification");
            };
            assert_eq!(out[1], [1.]);
            assert_eq!(counts, [0, 1]);
            assert!(matches!(work.try_recv(), Err(TryRecvError::Empty)));
            posted.send(()).unwrap();
            work.recv_timeout(Duration::from_secs(5)).unwrap();
            reply
                .send(Ok(Answer::Table(vec![vec![], vec![2.]])))
                .unwrap();
        });
        let mut calls = 0;
        let found = link
            .exchange_during(vec![vec![], vec![1.]], &[0, 1], &mut || {
                calls += 1;
                finished.send(()).unwrap();
            })
            .unwrap();
        server.join().unwrap();
        assert_eq!(calls, 1);
        assert_eq!(found[1], [2.]);
    }
}
