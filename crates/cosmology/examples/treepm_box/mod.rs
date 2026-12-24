//! Rank-owned TreePM box. Particles are read by byte range, evolve on the
//! rank owning their part of the Peano–Hilbert curve and are written in curve
//! order. A snapshot holds the same bytes for any number of ranks, and is
//! also the restart file.
#[allow(dead_code, reason = "CSV output is used by the PM driver only")]
#[path = "../box_io/mod.rs"]
mod box_io;
use cosmology::{
    ComovingParticle, DistributedTreePm, EntityId, FlatLambdaCdm, Multipole, ParticleId,
    ParticleMesh,
};
use mhd_io::write_atomic;
use mhd_parallel::reduction::Reductions;
use std::{
    error::Error,
    fs::{self, File},
    io::{BufRead, BufReader, Read, Seek, SeekFrom, Write},
    path::Path,
    time::Instant,
};
type Result<T> = std::result::Result<T, Box<dyn Error>>;

const MAGIC: &[u8; 16] = b"openmhd-treepm-1";
const HEADER: usize = 128;
const ROW: usize = 72;

// All ranks finish or reject a local operation before the next collective.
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

struct Model {
    length: f64,
    side: usize,
    matter: f64,
    hubble: f64,
    gravity: f64,
    softening: f64,
    cutoff: f64,
    theta: f64,
}

impl Model {
    fn words(&self, a: f64, count: u64) -> [u64; 10] {
        [
            count,
            a.to_bits(),
            self.length.to_bits(),
            self.side as u64,
            self.matter.to_bits(),
            self.hubble.to_bits(),
            self.gravity.to_bits(),
            self.softening.to_bits(),
            self.cutoff.to_bits(),
            self.theta.to_bits(),
        ]
    }

    fn header(&self, a: f64, count: u64) -> Vec<u8> {
        let mut h = MAGIC.to_vec();
        for w in self.words(a, count) {
            h.extend_from_slice(&w.to_le_bytes());
        }
        h.resize(HEADER, 0);
        h
    }
}

fn word(bytes: &[u8], i: usize) -> u64 {
    u64::from_le_bytes(std::array::from_fn(|k| bytes[8 * i + k]))
}

fn share(n: u64, i: usize, ranks: usize) -> u64 {
    (i as u128 * u128::from(n) / ranks as u128) as u64
}

fn read_binary(
    mut f: File,
    model: &Model,
    a: f64,
    rank: usize,
    ranks: usize,
) -> Result<Vec<ComovingParticle>> {
    let mut header = [0; HEADER];
    f.read_exact(&mut header)?;
    let count = word(&header, 2);
    if header[..] != model.header(a, count)[..] {
        return Err("snapshot belongs to another epoch or configuration".into());
    }
    if f.metadata()?.len() != HEADER as u64 + ROW as u64 * count {
        return Err("truncated snapshot".into());
    }
    let (first, last) = (share(count, rank, ranks), share(count, rank + 1, ranks));
    f.seek(SeekFrom::Start(HEADER as u64 + ROW as u64 * first))?;
    let mut bytes = vec![0; ROW * (last - first) as usize];
    f.read_exact(&mut bytes)?;
    bytes
        .as_chunks::<ROW>()
        .0
        .iter()
        .map(|r| {
            let x = |i| f64::from_bits(word(r, i));
            Ok(ComovingParticle::from_canonical_momentum(
                ParticleId::new(EntityId::new(word(r, 0), word(r, 1))),
                x(2),
                [x(3), x(4), x(5)],
                [x(6), x(7), x(8)],
            )?)
        })
        .collect()
}

fn read_csv(f: File, a: f64, rank: usize, ranks: usize) -> Result<Vec<ComovingParticle>> {
    let len = f.metadata()?.len();
    let mut f = BufReader::with_capacity(1 << 20, f);
    let mut line = String::new();
    let header = f.read_line(&mut line)? as u64;
    let columns = box_io::columns(line.lines().next(), a)?;
    let n = len.checked_sub(header).ok_or("truncated CSV header")?;
    let (begin, end) = (
        header + share(n, rank, ranks),
        header + share(n, rank + 1, ranks),
    );
    // A row belongs to the range containing its first byte.
    let mut pos = begin;
    if begin > header {
        f.seek(SeekFrom::Start(begin - 1))?;
        pos = begin - 1 + f.skip_until(b'\n')? as u64;
    }
    let mut local = Vec::new();
    while pos < end {
        line.clear();
        let size = f.read_line(&mut line)?;
        if size == 0 {
            return Err("unexpected end of particle CSV".into());
        }
        pos += size as u64;
        let row = line.trim_end_matches(['\n', '\r']);
        local.push(box_io::parse_row(row, columns, a)?);
    }
    Ok(local)
}

fn save<L: Reductions>(
    l: &L,
    state: &DistributedTreePm<'_, L>,
    model: &Model,
    dir: &Path,
    index: usize,
) -> Result<()> {
    let ranks = l.ranks().get();
    let mut counts = vec![0i64; ranks];
    counts[l.rank()] = state.particles().len() as i64;
    l.sum_slice(&mut counts);
    let first: i64 = counts[..l.rank()].iter().sum();
    let tmp = dir.join(format!(".state-{index:04}.part"));
    let len = HEADER as u64 + ROW as u64 * state.global_count();
    root(l, || {
        let mut f = File::create_new(&tmp)?;
        f.set_len(len)?;
        f.write_all(&model.header(state.scale_factor(), state.global_count()))?;
        f.sync_data()?;
        Ok(())
    })?;
    checked(
        l,
        (|| {
            let mut bytes = Vec::with_capacity(ROW * state.particles().len());
            for p in state.particles() {
                let id = p.id().entity();
                for w in [id.namespace(), id.counter()] {
                    bytes.extend_from_slice(&w.to_le_bytes());
                }
                for x in [p.mass()]
                    .into_iter()
                    .chain(p.position())
                    .chain(p.canonical_momentum())
                {
                    bytes.extend_from_slice(&x.to_bits().to_le_bytes());
                }
            }
            let mut f = File::options().write(true).open(&tmp)?;
            f.seek(SeekFrom::Start(HEADER as u64 + ROW as u64 * first as u64))?;
            f.write_all(&bytes)?;
            f.sync_data()?;
            Ok(())
        })(),
    )?;
    root(l, || {
        if fs::metadata(&tmp)?.len() != len {
            return Err("wrong snapshot length".into());
        }
        fs::rename(&tmp, dir.join(format!("state-{index:04}.bin")))?;
        Ok(())
    })
}

/// Largest and mean value over the ranks.
fn spread(l: &impl Reductions, x: f64) -> (f64, f64) {
    let scale = 1e6;
    let [sum] = l.sum_words([(x * scale) as i64]);
    let [largest] = l.maxima([x]);
    (largest, sum as f64 / scale / l.ranks().get() as f64)
}

fn resident() -> f64 {
    let status = fs::read_to_string("/proc/self/status").unwrap_or_default();
    let line = status.lines().find(|r| r.starts_with("VmHWM:"));
    line.and_then(|r| r.split_whitespace().nth(1)?.parse::<f64>().ok())
        .map_or(0., |kib| kib / 1024.)
}

fn report<L: Reductions>(l: &L, s: &DistributedTreePm<'_, L>, wall: f64) -> Result<String> {
    let (load, time) = (s.load()?, s.seconds());
    let mut line = format!("wall_s={wall:.3} cells={}", load.all_cells);
    for (name, x) in [
        ("particles", load.particles as f64),
        ("imported", load.imported as f64),
        ("moved", load.moved as f64),
        ("cost", load.cost as f64 * 1e-6),
        ("decompose_s", time.decompose),
        ("build_s", time.build),
        ("walk_s", time.walk),
        ("wait_s", time.wait),
        ("mesh_s", time.mesh),
        ("peak_mib", resident()),
    ] {
        let (largest, mean) = spread(l, x);
        line.push_str(&format!(" {name}={largest:.3}/{mean:.3}"));
    }
    Ok(line)
}

pub fn run<L: Reductions>(l: &L, args: &[String]) -> Result<()> {
    let start = Instant::now();
    l.agree(args.join("\0").as_bytes())?;
    let [
        input,
        length,
        side,
        matter,
        hubble,
        gravity,
        softening,
        cutoff,
        theta,
        initial,
        cap,
        eta,
        depth,
        epochs,
        output,
    ] = args
    else {
        return Err("expected INPUT BOX_LENGTH MESH_SIDE OMEGA_M H0 G SOFTENING CUTOFF_WIDTHS THETA INITIAL_A MAX_LOG_STEP ETA MAX_BIN OUTPUT_EPOCHS OUTPUT_DIRECTORY".into());
    };
    let model = Model {
        length: length.parse()?,
        side: side.parse()?,
        matter: matter.parse()?,
        hubble: hubble.parse()?,
        gravity: gravity.parse()?,
        softening: softening.parse()?,
        cutoff: cutoff.parse()?,
        theta: theta.parse()?,
    };
    let (a, cap, eta, depth) = (
        initial.parse::<f64>()?,
        cap.parse::<f64>()?,
        eta.parse::<f64>()?,
        depth.parse::<u8>()?,
    );
    if !(cap.is_finite() && cap > 0.) {
        return Err("invalid log step".into());
    }
    let background = FlatLambdaCdm::new(model.hubble, model.matter, model.gravity)?;
    let targets = checked(l, box_io::read_epochs(epochs, a))?;
    for &t in &targets {
        l.agree(&t.to_le_bytes())?;
    }
    let particles = checked(
        l,
        (|| {
            let f = File::open(input)?;
            let (rank, ranks) = (l.rank(), l.ranks().get());
            if input.ends_with(".bin") {
                read_binary(f, &model, a, rank, ranks)
            } else {
                read_csv(f, a, rank, ranks)
            }
        })(),
    )?;
    let say = |line: String| {
        if l.rank() == 0 {
            println!("{line}");
        }
    };
    let mesh = ParticleMesh::gaussian_split_tsc(model.side, model.length, model.softening)?
        .with_short_cutoff(model.cutoff)?
        .with_octree(model.theta, Multipole::Quadrupole)?;
    let read = start.elapsed().as_secs_f64();
    let mut state = DistributedTreePm::new(l, background, mesh, a, particles)?;
    say(format!(
        "START particles={} ranks={} read_s={read:.3} {}",
        state.global_count(),
        l.ranks(),
        report(l, &state, start.elapsed().as_secs_f64())?
    ));
    let dir = Path::new(output);
    root(l, || Ok(fs::create_dir(dir)?))?;
    let mut index = String::from("snapshot,scale_factor,redshift,step\n");
    let mut steps = 0usize;
    for (i, end) in targets.into_iter().enumerate() {
        while state.scale_factor() < end {
            let clock = Instant::now();
            let ceiling = box_io::ceiling(state.scale_factor(), end, cap);
            let bins = state.block_step_to(ceiling, eta, depth)?;
            steps += 1;
            let line = report(l, &state, clock.elapsed().as_secs_f64())?;
            say(format!(
                "STEP {steps} a={ceiling:.17e} bins={:?} pairs={:?} {line}",
                bins.particles_per_bin, bins.pair_kicks_per_bin
            ));
        }
        save(l, &state, &model, dir, i + 1)?;
        root(l, || {
            index.push_str(&format!(
                "{},{end:.17e},{:.17e},{steps}\n",
                i + 1,
                end.recip() - 1.
            ));
            write_atomic(&dir.join("snapshots.csv"), index.as_bytes())?;
            Ok(())
        })?;
    }
    say(format!(
        "END steps={steps} wall_s={:.3}",
        start.elapsed().as_secs_f64()
    ));
    Ok(())
}
