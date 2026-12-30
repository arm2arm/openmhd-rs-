use sha2::{Digest, Sha256};
use std::collections::BTreeMap;
use std::fmt::Write;
use std::sync::{Mutex, OnceLock};
use std::time::Instant;

type Name = &'static str;

#[derive(Default)]
struct Window {
    // Exclusive nanoseconds and entry count, by stage and MPI caller.
    stages: BTreeMap<(Name, Name), (u128, usize)>,
    peaks: BTreeMap<Name, usize>,
    // Cross-check only. Never add this to exclusive stages.
    solve_ns: u128,
    traffic: BTreeMap<(Name, Name), Vec<[usize; 4]>>,
}

struct Rank {
    rank: usize,
    size: usize,
    last: Instant,
    stack: Vec<(Name, Name)>,
    windows: Vec<Window>,
}

static PROFILE: OnceLock<Mutex<Rank>> = OnceLock::new();

pub fn start(rank: usize, size: usize) {
    let data = Rank {
        rank,
        size,
        last: Instant::now(),
        stack: vec![("other", "-")],
        windows: vec![Window::default()],
    };
    assert!(PROFILE.set(Mutex::new(data)).is_ok());
}

pub fn active() -> bool {
    PROFILE.get().is_some()
}

fn update(f: impl FnOnce(&mut Rank)) {
    if let Some(data) = PROFILE.get() {
        f(&mut data.lock().expect("rank profile"));
    }
}

impl Rank {
    fn current(&mut self) -> &mut Window {
        self.windows.last_mut().unwrap()
    }

    fn tick(&mut self, now: Instant) {
        let delta = now.duration_since(self.last).as_nanos();
        self.last = now;
        let key = *self.stack.last().unwrap();
        if self.stack.iter().any(|&(name, _)| name == "solve") {
            self.current().solve_ns += delta;
        }
        self.current().stages.entry(key).or_default().0 += delta;
    }
}

/// A boundary consumes the previous clock exactly once, including remainder.
pub fn window(index: usize) {
    if active() {
        window_at(index, Instant::now());
    }
}

pub fn window_at(index: usize, now: Instant) {
    update(|data| {
        assert_eq!(data.stack.len(), 1);
        assert_eq!(index, data.windows.len());
        data.tick(now);
        data.windows.push(Window::default());
    });
}

pub fn metric(name: Name, value: usize) {
    update(|data| {
        let peak = data.current().peaks.entry(name).or_default();
        *peak = (*peak).max(value);
    });
}

pub struct Stage(Name);

pub fn stage(name: Name) -> Stage {
    update(|data| {
        data.tick(Instant::now());
        let &(parent, context) = data.stack.last().unwrap();
        // The driver blocks on a single request. The MPI thread enters
        // and leaves its sub-stages before returning the reply.
        let caller = if name != "link" {
            context
        } else if parent == "sums" && data.stack.iter().any(|&(s, _)| s == "vector_gather") {
            "vector_gather"
        } else {
            parent
        };
        let key = (name, caller);
        data.stack.push(key);
        data.current().stages.entry(key).or_default().1 += 1;
    });
    Stage(name)
}

impl Drop for Stage {
    fn drop(&mut self) {
        update(|data| {
            data.tick(Instant::now());
            assert_eq!(data.stack.pop().unwrap().0, self.0);
        });
    }
}

/// Directed logical payload. For collectives this is the equivalent
/// all-peer relation, independent of MPI's tree, algorithm and headers.
pub fn traffic(kind: Name, words: impl Fn(usize) -> (usize, usize)) {
    update(|data| {
        let &(link, caller) = data.stack.last().unwrap();
        assert_eq!(link, "link");
        let (rank, size) = (data.rank, data.size);
        let rows = data
            .current()
            .traffic
            .entry((kind, caller))
            .or_insert_with(|| vec![[0; 4]; size]);
        for (r, row) in rows.iter_mut().enumerate() {
            if r != rank {
                let (sent, received) = words(r);
                row[0] += usize::from(sent > 0 || kind != "point");
                row[1] += usize::from(received > 0 || kind != "point");
                row[2] += 8 * sent;
                row[3] += 8 * received;
            }
        }
    });
}

/// Emit once after the measured program, with no exchanges or barriers.
/// A digest covers all rows so a truncated stage or metric cannot disappear.
pub fn finish() {
    update(|data| {
        data.tick(Instant::now());
        assert_eq!(data.stack.len(), 1);
        let mut text = String::new();
        let name = |s: Name| s.replace(' ', "_");
        for (w, window) in data.windows.iter().enumerate() {
            writeln!(text, "WP solve {w} {}", window.solve_ns).unwrap();
            for (&(s, c), &(ns, n)) in &window.stages {
                writeln!(text, "WP time {w} {} {} {ns} {n}", name(s), name(c)).unwrap();
            }
            for (s, v) in &window.peaks {
                writeln!(text, "WP peak {w} {s} {v}").unwrap();
            }
            for (&(kind, c), rows) in &window.traffic {
                for (r, &[a, b, x, y]) in rows.iter().enumerate() {
                    if r != data.rank {
                        writeln!(text, "WP peer {w} {kind} {} {r} {a} {b} {x} {y}", name(c))
                            .unwrap();
                    }
                }
            }
        }
        let digest = Sha256::digest(text.as_bytes());
        println!("{text}WP end {} {} {digest:x}", data.rank, data.size);
    });
}
