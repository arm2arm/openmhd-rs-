//! Read the cold source catalogue without replicating the file or the
//! original particle array. Preserve both the serial sum and stable sort.
use super::{BOX, Dark, FIRST, Result, WIDTH, bounds, collectively, curve, scale, shift, sub};
use mhd_parallel::peers::{Peers, exchange_sized, range};
use std::fs::File;
use std::io::{BufRead, BufReader, Seek, SeekFrom};
use std::path::Path;

pub(crate) struct Parts {
    pub gas: Vec<Dark>,
    pub dark: Vec<Dark>,
}

type Packets = Vec<Vec<f64>>;

fn pack(dst: &mut Vec<f64>, id: usize, p: Dark) {
    dst.extend([id as f64, p.mass]);
    dst.extend(p.position);
    dst.extend(p.velocity);
}

// The only communication inside this function precedes local validation.
// Callers vote on the result before continuing to another collective.
fn exchange(team: &dyn Peers, mut out: Packets, limit: usize) -> Result<Vec<(usize, Dark)>> {
    let own = std::mem::take(&mut out[team.rank()]);
    let mut incoming = exchange_sized(team, out)?;
    incoming[team.rank()] = own;
    let mut rows = Vec::with_capacity(incoming.iter().map(|r| r.len() / 8).sum());
    for words in incoming {
        let (records, tail) = words.as_chunks::<8>();
        if !tail.is_empty() {
            return Err("incomplete catalogue message".into());
        }
        for r in records {
            let &[id, mass, x, y, z, u, v, w] = r;
            let name = id as usize;
            if name >= limit || id != name as f64 || mass <= 0. || !r.iter().all(|v| v.is_finite())
            {
                return Err("invalid catalogue record".into());
            }
            rows.push((
                name,
                Dark {
                    mass,
                    position: [x, y, z],
                    velocity: [u, v, w],
                },
            ));
        }
    }
    Ok(rows)
}

fn owner(i: usize, count: usize, size: usize) -> usize {
    ((i + 1) * size - 1) / count
}

// Own lines whose first byte lies in this interval. Look one byte back
// so a boundary exactly after a newline never skips the next particle.
fn lines(
    file: File,
    bytes: usize,
    team: &dyn Peers,
    side: usize,
    group: usize,
) -> Result<(Packets, usize)> {
    let mut input = BufReader::with_capacity(1 << 20, file);
    let slice = range(team.rank(), team.size(), bytes);
    let mut pos = slice.start.saturating_sub(1);
    input.seek(SeekFrom::Start(pos as u64))?;
    let mut line = String::new();
    pos += input.read_line(&mut line)?;
    let mut send = vec![Vec::new(); team.size()];
    let blocks = side / group;
    let mut count = 0;
    while pos < slice.end {
        line.clear();
        let n = input.read_line(&mut line)?;
        if n == 0 {
            return Err("unexpected end of catalogue".into());
        }
        pos += n;
        let mut words = line.trim_end_matches(['\r', '\n']).split(',');
        let k = words
            .next()
            .ok_or("missing particle ID")?
            .parse::<usize>()?
            .checked_sub(1)
            .filter(|&k| k < side.pow(3))
            .ok_or("unknown particle ID")?;
        let mut values = [0.0; 7];
        for v in &mut values {
            *v = words.next().ok_or("short particle row")?.parse::<f64>()?;
        }
        let [mass, x, y, z, u, v, w] = values;
        if words.next().is_some() || !values.iter().all(|v| v.is_finite()) || mass <= 0. {
            return Err("invalid particle columns".into());
        }
        let axes = [k / (side * side), k / side % side, k % side];
        let block = axes.iter().fold(0, |i, &x| i * blocks + x / group);
        let slot = axes.iter().fold(0, |i, &x| i * group + x % group);
        let to = owner(block, blocks.pow(3), team.size());
        pack(
            &mut send[to],
            block * group.pow(3) + slot,
            Dark {
                mass,
                position: [x, y, z],
                velocity: scale(FIRST, [u, v, w]),
            },
        );
        count += 1;
    }
    Ok((send, count))
}

fn grouped(team: &dyn Peers, out: Packets, side: usize, group: usize) -> Result<Packets> {
    let n = side / group;
    let mine = range(team.rank(), team.size(), n.pow(3));
    let members = group.pow(3);
    let mut rows = exchange(team, out, side.pow(3))?;
    rows.sort_unstable_by_key(|r| r.0);
    if rows.len() != mine.len() * members
        || rows
            .iter()
            .enumerate()
            .any(|(i, r)| r.0 != mine.start * members + i)
    {
        return Err("missing or repeated particle ID".into());
    }
    let mut send = vec![Vec::new(); team.size()];
    for (i, chunk) in mine.zip(rows.chunks_exact(members)) {
        let lattice =
            [i / (n * n), i / n % n, i % n].map(|x| (x * group) as f64 * WIDTH / side as f64);
        let (mut mass, mut place, mut velocity) = (0., [0.; 3], [0.; 3]);
        for (_, p) in chunk {
            let d = sub(p.position, lattice).map(|d| d - WIDTH * (d / WIDTH).round());
            if d.iter().any(|v| v.abs() > 0.1 * WIDTH) {
                return Err("particle far from its place in the lattice".into());
            }
            mass += p.mass;
            place = shift(place, p.mass, d);
            velocity = shift(velocity, p.mass, p.velocity);
        }
        let p = Dark {
            mass,
            position: BOX.wrap(shift(lattice, 1. / mass, place)),
            velocity: scale(1. / mass, velocity),
        };
        pack(&mut send[bucket(p, team.size())], i, p);
    }
    Ok(send)
}

// curve() interleaves twelve bits on each of three axes.
fn bucket(p: Dark, size: usize) -> usize {
    ((u128::from(curve(p.position)) * size as u128) >> 36) as usize
}

fn ordered(team: &dyn Peers, out: Packets, count: usize) -> Result<Vec<(usize, Dark)>> {
    let mut rows = exchange(team, out, count)?;
    // The global lattice index before sorting is the stable tie breaker.
    rows.sort_by_cached_key(|&(i, p)| (curve(p.position), i));
    if rows
        .iter()
        .any(|&(_, p)| bucket(p, team.size()) != team.rank())
    {
        return Err("wrong spatial partition".into());
    }
    Ok(rows)
}

fn split(team: &dyn Peers, out: Packets, count: usize, gas: &[usize]) -> Result<Parts> {
    let r = team.rank();
    let cells = gas[r]..gas[r + 1];
    let particles = range(r, team.size(), count);
    let mut rows = exchange(team, out, count)?;
    rows.sort_unstable_by_key(|p| p.0);
    let mut parts = Parts {
        gas: Vec::with_capacity(cells.len()),
        dark: Vec::with_capacity(particles.len()),
    };
    for (i, p) in rows {
        if cells.contains(&i) {
            if i != cells.start + parts.gas.len() {
                return Err("invalid gas order".into());
            }
            parts.gas.push(p);
        } else if !particles.contains(&i) {
            return Err("misrouted catalogue row".into());
        }
        if particles.contains(&i) {
            if i != particles.start + parts.dark.len() {
                return Err("invalid dark order".into());
            }
            parts.dark.push(p);
        }
    }
    if parts.gas.len() != cells.len() || parts.dark.len() != particles.len() {
        return Err("incomplete split catalogue".into());
    }
    Ok(parts)
}

pub(crate) fn read(path: &Path, side: usize, group: usize, team: &dyn Peers) -> Result<Parts> {
    let (rank, size) = (team.rank(), team.size());
    let count = (side / group).pow(3);
    let file = collectively(File::open(path).map_err(Into::into))?;
    let bytes = collectively(
        file.metadata()
            .map(|m| m.len() as usize)
            .map_err(Into::into),
    )?;
    if !mhd_parallel::peers::alike(&[bytes as f64]) || bytes.checked_mul(size).is_none() {
        return Err("inconsistent catalogue size".into());
    }
    let (out, raw) = collectively(lines(file, bytes, team, side, group))?;
    let out = collectively(grouped(team, out, side, group))?;
    let sorted = collectively(ordered(team, out, count))?;
    let mut sizes = vec![0i64; size];
    sizes[rank] = sorted.len() as i64;
    team.sum(&mut sizes)?;
    if sizes.iter().sum::<i64>() != count as i64 {
        return Err("wrong catalogue size".into());
    }
    let first = sizes[..rank].iter().sum::<i64>() as usize;
    let gas = bounds(count, size);
    let mut out = vec![Vec::new(); size];
    let spatial = sorted.len();
    for (j, (_, p)) in sorted.into_iter().enumerate() {
        let i = first + j;
        let dark = owner(i, count, size);
        let cell = gas.partition_point(|&b| b <= i) - 1;
        pack(&mut out[dark], i, p);
        if cell != dark {
            pack(&mut out[cell], i, p);
        }
    }
    let parts = collectively(split(team, out, count, &gas))?;
    println!(
        "CATALOGUE rank={rank} bytes={} raw={raw} joined={} spatial={spatial} gas={} dark={}",
        range(rank, size, bytes).len(),
        range(rank, size, count).len(),
        parts.gas.len(),
        parts.dark.len()
    );
    Ok(parts)
}
