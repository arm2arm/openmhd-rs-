//! Explicit local thread pools. Outside `with_threads`, all maps remain serial.
//! Only independent outputs are parallelized; no floating-point reduction changes.
pub mod halo;
pub mod layout;
pub mod ordinals;
pub mod partition;
pub mod peers;
pub mod profile;
pub mod reduction;
pub mod time_bins;

use rayon::prelude::*;

/// Largest team the positional drivers accept. Results do not depend on the team size.
pub const MAX_CLI_THREADS: usize = 256;

pub fn with_threads<T: Send>(threads: usize, work: impl FnOnce() -> T + Send) -> Result<T, String> {
    if !(1..=MAX_CLI_THREADS).contains(&threads) {
        return Err(format!("threads must be between 1 and {MAX_CLI_THREADS}"));
    }
    if threads == 1 && rayon::current_thread_index().is_none() {
        return Ok(work());
    }
    // The first task of the team continues the calling thread.
    let peers = peers::current();
    let work = || match peers {
        Some(peers) => peers::scope(peers, work),
        None => work(),
    };
    with_team(std::num::NonZeroUsize::new(threads).unwrap(), work)
}

/// Makes the calling thread the first worker of the global Rayon pool. Its parallel
/// loops then start without waking a thread, and a pool of one has no other thread.
/// Fails if the pool exists already.
pub fn lead_team() -> Result<(), String> {
    let team = rayon::ThreadPoolBuilder::new().use_current_thread();
    team.build_global().map_err(|error| error.to_string())
}

/// Indexed collection retains input order, including deterministic first errors.
pub fn map<T: Send>(len: usize, work: impl Fn(usize) -> T + Sync + Send) -> Vec<T> {
    map_indexed(len, std::num::NonZeroUsize::new(32).unwrap(), work)
}

pub fn try_map<T: Send>(
    len: usize,
    work: impl Fn(usize) -> Result<T, String> + Sync + Send,
) -> Result<Vec<T>, String> {
    // Collect Results by index before resolving them: Rayon short-circuiting
    // alone does not promise the same first error as the serial implementation.
    map(len, work).into_iter().collect()
}

/// Active team size for scientific work. A call outside a Rayon team is serial.
pub fn team_size() -> usize {
    if rayon::current_thread_index().is_some() {
        rayon::current_num_threads()
    } else {
        1
    }
}

/// Ordered work with a caller-selected granularity. Geometry owners are much
/// more expensive than individual arithmetic operations and can use grain 1.
pub fn map_indexed<T: Send>(
    len: usize,
    min_grain: std::num::NonZeroUsize,
    work: impl Fn(usize) -> T + Sync + Send,
) -> Vec<T> {
    if team_size() > 1 {
        (0..len)
            .into_par_iter()
            .with_min_len(min_grain.get())
            .map(work)
            .collect()
    } else {
        (0..len).map(work).collect()
    }
}

/// Both results, found at the same time by a team and one after the other without one.
pub fn join<A: Send, B: Send>(
    a: impl FnOnce() -> A + Send,
    b: impl FnOnce() -> B + Send,
) -> (A, B) {
    if team_size() > 1 {
        rayon::join(a, b)
    } else {
        (a(), b())
    }
}

/// Whether `test` holds for every index.
pub fn all(len: usize, test: impl Fn(usize) -> bool + Sync + Send) -> bool {
    const PART: usize = 1024;
    let one = std::num::NonZeroUsize::MIN;
    let parts = map_indexed(len.div_ceil(PART), one, |part| {
        (part * PART..len.min((part + 1) * PART)).all(&test)
    });
    parts.into_iter().all(|good| good)
}

/// Turn every value into its result, in input order.
pub fn map_owned<A: Send, T: Send>(values: Vec<A>, work: impl Fn(A) -> T + Sync + Send) -> Vec<T> {
    if team_size() > 1 {
        values.into_par_iter().map(work).collect()
    } else {
        values.into_iter().map(work).collect()
    }
}

/// Write one independent result per index into caller-owned storage.
pub fn fill_indexed<T: Send>(
    output: &mut [T],
    min_grain: std::num::NonZeroUsize,
    work: impl Fn(usize) -> T + Sync + Send,
) {
    if team_size() > 1 {
        output
            .par_iter_mut()
            .with_min_len(min_grain.get())
            .enumerate()
            .for_each(|(i, slot)| *slot = work(i));
    } else {
        for (i, slot) in output.iter_mut().enumerate() {
            *slot = work(i);
        }
    }
}

/// Update each entry of `values` in place, independently of the others.
pub fn update_indexed<T: Send>(
    values: &mut [T],
    min_grain: std::num::NonZeroUsize,
    work: impl Fn(usize, &mut T) + Sync + Send,
) {
    if team_size() > 1 {
        values
            .par_iter_mut()
            .with_min_len(min_grain.get())
            .enumerate()
            .for_each(|(i, value)| work(i, value));
    } else {
        for (i, value) in values.iter_mut().enumerate() {
            work(i, value);
        }
    }
}

/// Work on consecutive blocks of `values` in place. `work` gets the index of the first
/// entry of its block. Returns what it returns, in the order of the blocks.
pub fn update_blocks<T: Send, S: Send>(
    values: &mut [T],
    block: std::num::NonZeroUsize,
    work: impl Fn(usize, &mut [T]) -> S + Sync + Send,
) -> Vec<S> {
    let block = block.get();
    let work = |(k, values)| work(k * block, values);
    if team_size() > 1 {
        values.par_chunks_mut(block).enumerate().map(work).collect()
    } else {
        values.chunks_mut(block).enumerate().map(work).collect()
    }
}

/// Compute independent entries concurrently; commit in ascending ordinal
/// order with bounded temporary storage. The one-thread path streams directly.
/// A team computes the next batch while the calling thread commits the last
/// one, so at most two batches are stored. After a failed commit the entries of
/// the next batch may have been computed, but they are never committed.
pub fn visit_ordered<T: Send, E>(
    len: usize,
    batch: std::num::NonZeroUsize,
    min_grain: std::num::NonZeroUsize,
    compute: impl Fn(usize) -> T + Sync + Send,
    mut commit: impl FnMut(usize, T) -> Result<(), E>,
) -> Result<(), E> {
    if team_size() == 1 {
        for i in 0..len {
            commit(i, compute(i))?;
        }
    } else {
        let part = |start: usize| {
            let n = len.saturating_sub(start).min(batch.get());
            map_indexed(n, min_grain, |j| compute(start + j))
        };
        let mut completed = part(0);
        for start in (0..len).step_by(batch.get()) {
            let mut store = || {
                let entries = std::mem::take(&mut completed).into_iter().enumerate();
                for (j, item) in entries {
                    commit(start + j, item)?;
                }
                Ok(())
            };
            let next = start.saturating_add(batch.get());
            if next < len {
                let (following, stored) = overlap(|| part(next), store);
                stored?;
                completed = following;
            } else {
                store()?;
            }
        }
    }
    Ok(())
}

/// Compute independent entries, then let each entry add to its rows. Every row
/// receives its contributions in ascending entry order, as in a serial loop
/// over the entries, so the sums do not depend on the team. `targets` names at
/// most two different rows. One batch of entries is stored at a time.
pub fn accumulate_ordered<T, R, E>(
    rows: &mut [R],
    len: usize,
    batch: std::num::NonZeroUsize,
    compute: impl Fn(usize) -> Result<T, E> + Sync + Send,
    targets: impl Fn(usize, &T) -> [Option<usize>; 2] + Sync + Send,
    add: impl Fn(usize, &T, usize, &mut R) -> Result<(), E> + Sync + Send,
) -> Result<(), E>
where
    T: Send + Sync,
    R: Default + Send,
    E: Send,
{
    let grain = std::num::NonZeroUsize::MIN;
    for start in (0..len).step_by(batch.get()) {
        let n = (len - start).min(batch.get());
        let entries = map_indexed(n, grain, |k| compute(start + k))
            .into_iter()
            .collect::<Result<Vec<_>, _>>()?;
        let mut pairs: Vec<_> = entries
            .iter()
            .enumerate()
            .flat_map(|(k, entry)| {
                let [a, b] = targets(start + k, entry);
                debug_assert!(a.is_none() || a != b);
                [a, b].into_iter().flatten().map(move |row| (row, k))
            })
            .collect();
        pairs.sort_unstable();
        let mut touched: Vec<_> = pairs
            .chunk_by(|a, b| a.0 == b.0)
            .map(|run| (run, std::mem::take(&mut rows[run[0].0]), Ok(())))
            .collect();
        let work = |(run, row, result): &mut (&[(usize, usize)], R, Result<(), E>)| {
            *result = run
                .iter()
                .try_for_each(|&(target, k)| add(start + k, &entries[k], target, row));
        };
        if team_size() > 1 {
            touched.par_iter_mut().for_each(work);
        } else {
            touched.iter_mut().for_each(work);
        }
        for (run, row, result) in touched {
            rows[run[0].0] = row;
            result?;
        }
        // Entries may own several heap blocks each; free them on the team.
        map_owned(entries, drop);
    }
    Ok(())
}

/// Run `background` on another team member while this thread runs
/// `foreground`; outside a team both run here, `background` first. The two
/// must be independent, so the results do not depend on the team size.
pub fn overlap<A: Send, B>(
    background: impl FnOnce() -> A + Send,
    foreground: impl FnOnce() -> B,
) -> (A, B) {
    if team_size() > 1 {
        let mut done = None;
        let b = rayon::in_place_scope(|scope| {
            scope.spawn(|_| done = Some(background()));
            foreground()
        });
        (done.expect("scoped work completes"), b)
    } else {
        let a = background();
        (a, foreground())
    }
}

/// Release `value` on a team member so large maps are freed off the calling
/// thread; outside a team it is dropped here.
pub fn discard<T: Send + 'static>(value: T) {
    if team_size() > 1 {
        rayon::spawn(move || drop(value));
    } else {
        drop(value);
    }
}

/// Execution entry point for resource-declared jobs. The legacy CLI keeps its
/// existing 1–MAX_CLI_THREADS validation. This entry point accepts an explicit nonzero team.
pub fn with_team<T: Send>(
    threads: std::num::NonZeroUsize,
    work: impl FnOnce() -> T + Send,
) -> Result<T, String> {
    let active = rayon::current_thread_index().is_some();
    if (active && rayon::current_num_threads() == threads.get()) || (!active && threads.get() == 1)
    {
        return Ok(work());
    }
    if active && threads.get() > 1 {
        return Err(
            "cannot start a second multithreaded team inside an active Rayon worker".into(),
        );
    }
    let pool = rayon::ThreadPoolBuilder::new()
        .num_threads(threads.get())
        .build()
        .map_err(|e| format!("thread pool: {e}"))?;
    Ok(pool.install(work))
}

/// A team owned by the MPI initialization thread. Reuse its workers across Krylov
/// iterations and Runge–Kutta stages. MPI calls remain on the calling thread.
pub struct RankTeam(Option<rayon::ThreadPool>);
impl RankTeam {
    pub fn new(threads: std::num::NonZeroUsize) -> Result<Self, String> {
        if rayon::current_thread_index().is_some() {
            return Err("rank teams must be created on the MPI initialization thread".into());
        }
        if threads.get() == 1 {
            return Ok(Self(None));
        }
        rayon::ThreadPoolBuilder::new()
            .num_threads(threads.get())
            .build()
            .map(|pool| Self(Some(pool)))
            .map_err(|e| e.to_string())
    }
    pub fn install<T: Send>(&self, work: impl FnOnce() -> T + Send) -> T {
        match &self.0 {
            Some(pool) => pool.install(work),
            None => work(),
        }
    }
}

/// Runs a positional scientific driver with an optional leading `--threads N`.
/// Existing commands without the option keep their serial execution.
pub fn run_cli<T: Send, E: std::fmt::Display>(
    args: &[String],
    run: impl FnOnce(&[String]) -> Result<T, E> + Send,
) -> Result<T, String> {
    let (threads, rest) = if args.first().is_some_and(|s| s == "--threads") {
        let n = args
            .get(1)
            .and_then(|s| s.parse::<std::num::NonZeroUsize>().ok())
            .ok_or("--threads requires a positive integer")?;
        (n, &args[2..])
    } else {
        (std::num::NonZeroUsize::MIN, args)
    };
    with_team(threads, || run(rest).map_err(|error| error.to_string()))?
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::num::NonZeroUsize;

    const LEN: usize = 1_000;

    #[test]
    fn overlapped_batches_commit_in_order_and_stop_at_the_first_error() {
        for threads in [1, 2, 5] {
            for batch in [1, 7, LEN, 2 * LEN] {
                let batch = NonZeroUsize::new(batch).unwrap();
                let visit = |stop: usize| {
                    let mut seen = Vec::new();
                    let end = with_threads(threads, || {
                        visit_ordered(
                            LEN,
                            batch,
                            NonZeroUsize::MIN,
                            |i| 3 * i,
                            |i, x| {
                                if i == stop {
                                    return Err(i);
                                }
                                seen.push((i, x));
                                Ok(())
                            },
                        )
                    });
                    (seen, end.unwrap())
                };
                for stop in [0, 6, 7, 500, LEN] {
                    let (seen, end) = visit(stop);
                    assert!(seen.into_iter().eq((0..stop).map(|i| (i, 3 * i))));
                    assert_eq!(end, if stop < LEN { Err(stop) } else { Ok(()) });
                }
            }
        }
        visit_ordered(
            0,
            NonZeroUsize::MIN,
            NonZeroUsize::MIN,
            |i| i,
            |_, _| Err(()),
        )
        .unwrap();
    }

    #[test]
    fn rows_add_their_entries_in_serial_order() {
        let ends = |i: usize| [(7 * i) % 37, (11 * i + 1) % 41];
        let value = |i: usize| 1. / (i as f64 + 0.3) - 0.01;
        let mut serial = vec![0.1_f64; 41];
        for i in 0..LEN {
            let [a, b] = ends(i);
            if a != b {
                serial[a] += value(i);
                serial[b] -= value(i);
            }
        }
        for threads in [1, 2, 5] {
            for batch in [1, 13, 256, 2 * LEN] {
                let mut rows = vec![0.1_f64; 41];
                let sum = |stop: usize, rows: &mut [f64]| {
                    accumulate_ordered(
                        rows,
                        LEN,
                        NonZeroUsize::new(batch).unwrap(),
                        |i| if i < stop { Ok(value(i)) } else { Err(i) },
                        |i, _| {
                            let [a, b] = ends(i);
                            if a == b {
                                [None; 2]
                            } else {
                                [Some(a), Some(b)]
                            }
                        },
                        |i, x, row, sum| {
                            *sum += if row == ends(i)[0] { *x } else { -x };
                            Ok(())
                        },
                    )
                };
                with_threads(threads, || {
                    sum(LEN, &mut rows).unwrap();
                    assert_eq!(sum(700, &mut [0.; 41]), Err(700));
                })
                .unwrap();
                assert!(
                    rows.iter()
                        .zip(&serial)
                        .all(|(a, b)| a.to_bits() == b.to_bits())
                );
            }
        }
    }
}
