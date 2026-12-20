//! Synchronized periodic CIC driver. Read and write particle rows by byte
//! range on a shared filesystem. The rank order is the global ID order.
#[path = "../box_io/mod.rs"]
mod box_io;
use cosmology::{ComovingParticle, DistributedPm, FlatLambdaCdm};
use mhd_io::{Encoder, write_atomic};
use mhd_parallel::reduction::Reductions;
use std::{
    cell::Cell,
    error::Error,
    fs::{self, File},
    io::{BufRead, BufReader, Seek, SeekFrom, Write},
    path::Path,
};
type Result<T> = std::result::Result<T, Box<dyn Error>>;

// All ranks must finish or reject a local operation before the next collective.
fn checked<T>(l: &impl Reductions, local: Result<T>) -> Result<T> {
    if l.sum_words([i64::from(local.is_err())])[0] != 0 {
        return Err(local
            .err()
            .unwrap_or_else(|| "another rank rejected the particle data or I/O".into()));
    }
    local
}

fn root(l: &impl Reductions, write: impl FnOnce() -> Result<()>) -> Result<()> {
    checked(l, if l.rank() == 0 { write() } else { Ok(()) })
}

fn read_slice(
    input: &Path,
    a: f64,
    rank: usize,
    ranks: usize,
) -> Result<(Vec<ComovingParticle>, Vec<u8>)> {
    let mut f = BufReader::new(File::open(input)?);
    let len = f.get_ref().metadata()?.len();
    let mut line = String::new();
    let header = f.read_line(&mut line)? as u64;
    let columns = box_io::columns(line.lines().next(), a)?;
    let mut key = Encoder::new();
    key.u64(len);
    key.string(&line);
    let n = len.checked_sub(header).ok_or("truncated CSV header")?;
    let cut = |i: usize| header + ((i as u128 * n as u128) / ranks as u128) as u64;
    let (begin, end) = (cut(rank), cut(rank + 1));
    let mut local = Vec::new();
    // A row belongs to the range containing its first byte. Starting the
    // skip one byte early preserves a row starting exactly on a boundary.
    let mut pos = begin;
    if begin > header {
        f.seek(SeekFrom::Start(begin - 1))?;
        pos = begin - 1 + f.skip_until(b'\n')? as u64;
    }
    while pos < end {
        line.clear();
        let size = f.read_line(&mut line)?;
        if size == 0 {
            return Err("unexpected end of particle CSV".into());
        }
        pos += size as u64;
        local.push(box_io::parse_row(
            line.trim_end_matches(['\n', '\r']),
            columns,
            a,
        )?);
    }
    if pos > len || f.get_ref().metadata()?.len() != len {
        return Err("particle CSV size changed during load".into());
    }
    Ok((local, key.finish()))
}

fn save<L: Reductions>(l: &L, system: &DistributedPm<'_, L>, dir: &Path, i: usize) -> Result<()> {
    let mut bytes = Vec::new();
    checked(
        l,
        (|| {
            if l.rank() == 0 {
                writeln!(bytes, "{}", box_io::SNAPSHOT_COLUMNS)?;
            }
            for particle in system.particles() {
                box_io::write_row(&mut bytes, particle, system.scale_factor())?;
            }
            Ok(())
        })(),
    )?;
    // Exchange one running offset. No gather of particle states or CSV data.
    let offset = Cell::new(0);
    let path: Vec<_> = (0..l.ranks().get()).collect();
    let end = l.ordered_fold(&path, &0_u64.to_le_bytes(), &|_, row| {
        let start = u64::from_le_bytes(row.try_into().map_err(|_| "invalid offset")?);
        offset.set(start);
        let next = start
            .checked_add(bytes.len() as u64)
            .ok_or("snapshot size overflow")?;
        Ok(next.to_le_bytes().to_vec())
    })?;
    let len = u64::from_le_bytes(end.try_into().map_err(|_| "invalid snapshot length")?);
    let tmp = dir.join(format!(".particles-{i:04}.part"));
    root(l, || {
        File::create_new(&tmp)?.set_len(len)?;
        Ok(())
    })?;
    checked(
        l,
        (|| {
            let mut f = File::options().write(true).open(&tmp)?;
            f.seek(SeekFrom::Start(offset.get()))?;
            f.write_all(&bytes)?;
            f.sync_data()?;
            Ok(())
        })(),
    )?;
    root(l, || {
        if fs::metadata(&tmp)?.len() != len {
            return Err("wrong snapshot length".into());
        }
        fs::rename(tmp, dir.join(format!("particles-{i:04}.csv")))?;
        Ok(())
    })
}

pub fn run(l: &impl Reductions, args: &[String]) -> Result<()> {
    l.agree(args.join("\0").as_bytes())?;
    let [
        input,
        length,
        side,
        matter,
        hubble,
        gravity,
        initial,
        cap,
        epochs,
        output,
    ] = args
    else {
        return Err("expected INPUT BOX_LENGTH MESH_SIDE OMEGA_M H0 G INITIAL_A MAX_LOG_STEP OUTPUT_EPOCHS OUTPUT_DIRECTORY".into());
    };
    let (length, side, a, cap) = (
        length.parse::<f64>()?,
        side.parse::<usize>()?,
        initial.parse::<f64>()?,
        cap.parse::<f64>()?,
    );
    if !cap.is_finite() || cap <= 0. {
        return Err("invalid log step".into());
    }
    let bg = FlatLambdaCdm::new(hubble.parse()?, matter.parse()?, gravity.parse()?)?;
    let targets = checked(l, box_io::read_epochs(epochs, a))?;
    let mut key = Encoder::new();
    for &target in &targets {
        key.float(target);
    }
    l.agree(&key.finish())?;
    let (particles, signature) = checked(
        l,
        read_slice(Path::new(input), a, l.rank(), l.ranks().get()),
    )?;
    l.agree(&signature)?;
    let mut state = DistributedPm::new(l, bg, side, length, a, particles)?;
    let dir = Path::new(output);
    root(l, || {
        fs::create_dir(dir)?;
        let header = format!(
            "model=flat-lambda-cdm-pm-v1\nbox_length={length:.17e}\nmesh_side={side}\nparticles={}\nomega_m={matter}\nhubble_today={hubble}\ngravity={gravity}\ninitial_a={a:.17e}\nmax_log_step={cap:.17e}\nranks={}\n",
            state.global_count(),
            l.ranks()
        );
        write_atomic(&dir.join("configuration.txt"), header.as_bytes())?;
        Ok(())
    })?;
    let mut index = String::from("snapshot,scale_factor,redshift,step\n");
    let mut steps = 0usize;
    for (i, end) in std::iter::once(a).chain(targets).enumerate() {
        while state.scale_factor() < end {
            let ceiling = box_io::ceiling(state.scale_factor(), end, cap);
            state.step_to(ceiling)?;
            steps = steps.checked_add(1).ok_or("step count overflow")?;
        }
        save(l, &state, dir, i)?;
        root(l, || {
            index.push_str(&format!(
                "{i},{end:.17e},{:.17e},{steps}\n",
                end.recip() - 1.
            ));
            write_atomic(&dir.join("snapshots.csv"), index.as_bytes())?;
            Ok(())
        })?;
    }
    let work = state.last_work();
    eprintln!(
        "pm rank={} rows={} steps={steps} grid_nodes={} fft_lines={} a={:.17e}",
        l.rank(),
        work.sources,
        work.deposited_nodes,
        work.fft_lines,
        state.scale_factor()
    );
    Ok(())
}
