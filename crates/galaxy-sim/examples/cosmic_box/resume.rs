//! Check histories before opening any output on a divided source restart.
//! Only the endpoint and immutable birth data can be recovered from the
//! checkpoint. Earlier phase coordinates and box samples are diagnostics.
use super::{BIRTHS, HOLES, Result, SOURCES, SourceHistory, Universe, WINDS, peers};
use galaxy_types::EntityId;
use peers::{Peers, exchange_sized};
use std::{
    fs::{self, File},
    io::{BufRead, BufReader, Read, Write},
    path::Path,
};

const BAD: &str = "invalid MPI source history";

// Everyone leaves before the next exchange or before any file is opened for
// append. Report one detailed error before returning to the MPI profiler.
// Otherwise another rank can abort while the diagnostic is still pending.
fn agree<T>(local: Result<T>) -> Result<T> {
    let team = peers::current().ok_or(BAD)?;
    let rank = team.rank();
    let mut failed = [if local.is_err() { rank as f64 } else { -1. }];
    team.most(&mut failed)?;
    if failed[0] < 0. {
        return local;
    }
    let reporter = failed[0] as usize;
    if rank == reporter
        && let Err(error) = &local
    {
        let _ = writeln!(std::io::stderr().lock(), "{BAD} on rank {rank}: {error}");
    }
    // Wait for the reporting rank before any process starts to shut down.
    team.sum(&mut [0])?;
    Err(format!("{BAD} on rank {reporter}").into())
}

struct Rows(BufReader<File>);

impl Rows {
    fn open(path: &Path) -> Result<Self> {
        Ok(Self(BufReader::new(File::open(path)?)))
    }

    fn table(path: &Path, columns: &str) -> Result<Self> {
        let mut rows = Self::open(path)?;
        if rows.next()? != Some(columns.replace(' ', "\t") + "\n") {
            return Err(format!("wrong header in {}", path.display()).into());
        }
        Ok(rows)
    }

    // Bound a damaged row even if it is missing the final line feed.
    fn next(&mut self) -> Result<Option<String>> {
        let mut row = String::new();
        if self.0.by_ref().take(16384).read_line(&mut row)? == 0 {
            Ok(None)
        } else if row.ends_with('\n') {
            Ok(Some(row))
        } else {
            Err("incomplete or oversized row".into())
        }
    }
}

fn fields(row: &str, count: usize) -> Result<Vec<&str>> {
    let parts: Vec<_> = row
        .strip_suffix('\n')
        .ok_or("unfinished row")?
        .split('\t')
        .collect();
    if parts.len() != count {
        return Err("wrong number of history fields".into());
    }
    Ok(parts)
}

fn finite(text: &str) -> Result<f64> {
    let value = text.parse::<f64>()?;
    value
        .is_finite()
        .then_some(value)
        .ok_or("nonfinite history field".into())
}

// The largest previous team wrote a contiguous range of shard names. A
// file can contain births from several layouts. Never stop at the current
// team size or assume an old star still belongs to the file's writer.
fn inventory(folder: &Path, resumed: bool, hole: bool, wind: bool) -> Result<usize> {
    let mut count = 0;
    let mut limit = 0;
    for entry in fs::read_dir(folder)? {
        let entry = entry?;
        let name = entry.file_name();
        let Some(name) = name.to_str() else { continue };
        let expected = match name {
            "history.tsv" | "sources.tsv" => true,
            "winds.tsv" => wind,
            "holes.tsv" => hole,
            "births.tsv" => false,
            _ => {
                let Some(rank) = name
                    .strip_prefix("births-rank-")
                    .and_then(|s| s.strip_suffix(".tsv"))
                else {
                    continue;
                };
                let n = rank.parse::<u32>()? as usize;
                if rank != format!("{n:06}") {
                    return Err("malformed birth shard name".into());
                }
                count += 1;
                limit = limit.max(n + 1);
                true
            }
        };
        if !resumed || !expected || !entry.file_type()?.is_file() {
            return Err(format!("unexpected {name}").into());
        }
    }
    if resumed && (count == 0 || count != limit) {
        return Err("missing birth shards".into());
    }
    Ok(count)
}

fn tables(folder: &Path, run: &Universe, end: [Vec<u8>; 3], field: Option<Vec<f64>>) -> Result<()> {
    let state = run.sources().ok_or("missing sources")?;
    let specs = [
        ("sources.tsv", SOURCES, true),
        ("holes.tsv", HOLES, run.k08().is_some()),
        ("winds.tsv", WINDS, state.config.wind.is_some()),
    ];
    let mut tables = Vec::new();
    for ((name, columns, enabled), last) in specs.into_iter().zip(end) {
        if enabled {
            let rows = Rows::table(&folder.join(name), columns)?;
            tables.push((name, columns.split_whitespace().count(), rows, last));
        }
    }
    let mut previous = state.start_a;
    for step in 1..=run.steps {
        let mut epoch = None;
        for (name, width, rows, last) in &mut tables {
            let row = rows
                .next()?
                .ok_or_else(|| format!("{name} ends before the checkpoint"))?;
            let values = fields(&row, *width)?;
            let a = finite(values[1])?;
            if values[0].parse::<u64>()? != step
                || !(previous < a && a <= run.a)
                || epoch.replace(a).is_some_and(|other| other != a)
                || (step == run.steps && row.as_bytes() != last.as_slice())
            {
                return Err(format!("{name} does not match checkpoint step {step}").into());
            }
            for value in &values[2..] {
                finite(value)?;
            }
        }
        previous = epoch.ok_or("no sources table")?;
    }
    for (name, _, mut rows, _) in tables {
        if rows.next()?.is_some() {
            return Err(format!("{name} extends past the checkpoint").into());
        }
    }

    // Box output is sparse and rounds a to six decimal places. A timed
    // save can occur between samples, so only bound the last one.
    let mut rows = Rows::open(&folder.join("history.tsv"))?;
    let mut prior = None;
    let first = format!("{:.6}", state.start_a);
    let last = format!("{:.6}", run.a);
    while let Some(row) = rows.next()? {
        let v = fields(&row, if field.is_some() { 26 } else { 13 })?;
        let step = v[1].parse::<u64>()?;
        let a = finite(v[0])?;
        if step > run.steps
            || prior.map_or(step != 0 || v[0] != first, |(s, t)| step <= s || a < t)
            || a > last.parse::<f64>()?
            || (step == run.steps && v[0] != last)
        {
            return Err("box history outside checkpoint".into());
        }
        for value in &v[2..13] {
            finite(value)?;
        }
        if let Some(b) = &field {
            let zero = run.carried().is_some_and(|f| f.mean == [0.; 3]);
            for (i, (&value, expected)) in v[13..].iter().zip(b).enumerate() {
                if zero && matches!(i, 4 | 5) {
                    if value != "NaN" {
                        return Err("zero-field normalized divergence must be undefined".into());
                    }
                } else {
                    let parsed = finite(value)?;
                    if zero && i < 4 && parsed != 0. {
                        return Err("unexpected field for a zero seed".into());
                    }
                }
                if step == run.steps && value != format!("{expected:.8e}") {
                    return Err("magnetic history differs from checkpoint".into());
                }
            }
        }
        prior = Some((step, a));
    }
    prior.ok_or("missing initial box row")?;
    Ok(())
}

fn birth(row: &str, run: &Universe, previous: &mut Option<usize>) -> Result<(usize, [f64; 9])> {
    let v = fields(row, 14)?;
    let id = v[3].parse::<EntityId>()?;
    let parent = v[4].parse::<EntityId>()?;
    let step = v[0].parse::<u64>()?;
    let first = run.gas.count() + run.particles();
    let ordinal = (id.counter() as usize)
        .checked_sub(first)
        .ok_or("invalid birth ID")?;
    if id.namespace() != 0
        || parent.namespace() != 0
        || ordinal >= run.sources().ok_or("missing sources")?.star_count()
        || parent.counter() >= run.gas.count() as u64
        || previous.replace(ordinal).is_some_and(|n| n >= ordinal)
        || step == 0
        || step > run.steps
    {
        return Err("invalid birth identity or step".into());
    }
    for value in &v[8..] {
        finite(value)?;
    }
    // Even the step number must survive the f64 transport exactly.
    Ok((
        ordinal,
        [
            ordinal as f64,
            parent.counter() as f64,
            (step >> 32) as f64,
            (step as u32) as f64,
            finite(v[1])?,
            finite(v[2])?,
            finite(v[5])?,
            finite(v[6])?,
            finite(v[7])?,
        ],
    ))
}

fn births(folder: &Path, run: &Universe, p: &dyn Peers, shards: usize) -> Result<()> {
    let (rank, size) = (p.rank(), p.size());
    let mut files = (rank..shards).step_by(size);
    let mut current: Option<Rows> = None;
    let mut previous = None;
    let mut batch = || -> Result<_> {
        let mut out = vec![Vec::new(); size];
        let mut sent = 0;
        while sent < 1024 {
            if let Some(rows) = &mut current
                && let Some(row) = rows.next()?
            {
                let (n, record) = birth(&row, run, &mut previous)?;
                out[n % size].extend(record);
                sent += 1;
            } else {
                let Some(slot) = files.next() else { break };
                let path = folder.join(format!("births-rank-{slot:06}.tsv"));
                current = Some(Rows::table(&path, BIRTHS)?);
                previous = None;
            }
        }
        Ok((out, sent))
    };

    let stars = run.stars();
    let mut seen = vec![0_u64; stars.len().div_ceil(64)];
    let mut found = 0;
    loop {
        let (mut out, sent) = agree(batch())?;
        if peers::agree(sent == 0) {
            break;
        }
        let own = std::mem::take(&mut out[rank]);
        let mut incoming = exchange_sized(p, out)?;
        incoming[rank] = own;
        let check = || -> Result<()> {
            for words in incoming {
                let (rows, rest) = words.as_chunks::<9>();
                if !rest.is_empty() {
                    return Err("partial birth exchange".into());
                }
                for &[n, parent, hi, lo, a, seconds, mass, metals, heat] in rows {
                    let i = n as usize / size;
                    let star = stars.get(i).ok_or("unexpected birth")?;
                    let bit = 1_u64 << (i % 64);
                    if n as usize % size != rank
                        || seen[i / 64] & bit != 0
                        || star.parent.entity().counter() != parent as u64
                        || star.step != ((hi as u64) << 32 | lo as u64)
                        || [
                            star.birth_a,
                            star.birth_seconds,
                            star.mass,
                            star.metals,
                            star.thermal,
                        ] != [a, seconds, mass, metals, heat]
                    {
                        return Err("duplicate or mismatched birth".into());
                    }
                    seen[i / 64] |= bit;
                    found += 1;
                }
            }
            Ok(())
        };
        agree(check())?;
    }
    agree(if found == stars.len() {
        Ok(())
    } else {
        Err("missing birth records".into())
    })
}

pub(super) fn check(folder: &Path, run: &Universe, resumed: bool) -> Result<()> {
    let peers = peers::current().ok_or("missing MPI peers")?;
    let hole = run.k08().is_some();
    let wind = run.sources().is_some_and(|s| s.config.wind.is_some());
    let root = peers.rank() == 0;
    let mut count = [agree(if root {
        inventory(folder, resumed, hole, wind)
    } else {
        Ok(0)
    })? as i64];
    if !resumed {
        return Ok(());
    }
    peers.sum(&mut count)?;
    let [mut sources, mut holes, mut winds] = [const { Vec::new() }; 3];
    if run.steps != 0 {
        // The gas inventory in summary uses a collective in catalogue order.
        agree(SourceHistory::summary(
            run,
            &mut sources,
            hole.then_some(&mut holes as &mut dyn std::io::Write),
            wind.then_some(&mut winds as &mut dyn std::io::Write),
        ))?;
    }
    // Field diagnostics include reductions. Compute on every rank before
    // rank zero validates the last sample, which may predate a timed save.
    let field = agree(super::Seen::row(run))?;
    agree(if root {
        tables(folder, run, [sources, holes, winds], field)
    } else {
        Ok(())
    })?;
    births(folder, run, &*peers, count[0] as usize)
}
