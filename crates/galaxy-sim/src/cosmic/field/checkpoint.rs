//! Magnetic companion for the native periodic gas file. Ranks read and write
//! disjoint row ranges. Only the writer streams the two files for the SHA-256
//! binding. That verification does not load either catalogue into memory.
use super::{Carried, GravityClock, Universe, current, peers, valid_clock};
use crate::magnetic::carried::Heat;
use sha2::{Digest, Sha256};
use std::fs::{File, OpenOptions, rename};
use std::io::{self, Error, Read, Seek, SeekFrom, Write};
use std::path::Path;

const MAGIC: &[u8; 8] = b"FMPI0001";
const BLOCK_MAGIC: &[u8; 8] = b"FMPI0002";

fn tag(clock: GravityClock) -> &'static [u8; 8] {
    if clock == GravityClock::Shared {
        MAGIC
    } else {
        BLOCK_MAGIC
    }
}

fn same_controls(seed: f64, clock: GravityClock) -> bool {
    let (mode, eta, depth) = clock.settings();
    peers::alike(&[seed, mode, eta, f64::from(depth)])
}

const META: usize = 16;
const HEAD: u64 = 8 + 32 + 32 + 8 * META as u64;
const CELL: usize = 9;
const DARK: usize = 4;

fn vote<T>(result: io::Result<T>) -> io::Result<T> {
    let success = peers::agree(result.is_ok());
    let value = result?;
    if success {
        Ok(value)
    } else {
        Err(Error::other(
            "a peer failed to transfer a magnetic checkpoint",
        ))
    }
}

fn stream(mut file: impl Read) -> io::Result<[u8; 32]> {
    let mut digest = Sha256::new();
    io::copy(&mut file, &mut digest)?;
    Ok(digest.finalize().into())
}

fn words<const N: usize>(file: &mut impl Read) -> io::Result<[f64; N]> {
    let mut row = [0.; N];
    for x in &mut row {
        let mut bytes = [0; 8];
        file.read_exact(&mut bytes)?;
        *x = f64::from_le_bytes(bytes);
    }
    Ok(row)
}

fn put(out: &mut impl Write, values: impl IntoIterator<Item = f64>) -> io::Result<()> {
    for value in values {
        out.write_all(&value.to_le_bytes())?;
    }
    Ok(())
}

impl Universe {
    fn field_config(&self, seed: f64, clock: GravityClock) -> [u8; 32] {
        let s = self.accuracy;
        let mut hash = Sha256::new();
        // Preserve the original shared-clock bytes. For a block clock
        // bind the exact schedule even if the motion label is replaced.
        if let GravityClock::Dark(eta, depth) = clock {
            hash.update(BLOCK_MAGIC);
            hash.update(eta.to_le_bytes());
            hash.update([depth]);
        }
        let controls = [
            seed,
            self.a,
            f64::from_bits(self.steps),
            self.gas.count() as f64,
            self.particles() as f64,
            self.gas.gamma,
            self.gas.motion as u8 as f64,
            self.gas.faint,
            s.mesh as f64,
            s.softening,
            s.opening,
            s.longest,
            s.fall,
            s.courant,
            f64::from(s.gas_steps),
            s.cool,
            self.background.hubble(1.0).unwrap_or(f64::NAN),
            self.background.mean_density_today(),
            self.background.gravitational_constant(),
        ];
        for x in controls
            .into_iter()
            .chain(self.gas.domain.width)
            .chain(self.gas.floor)
        {
            hash.update(x.to_le_bytes());
        }
        hash.finalize().into()
    }

    fn field_offsets(&self) -> (u64, u64, u64) {
        let peers = current().expect("divided box");
        let rank = peers.rank();
        let first = self.gas.part().unwrap().bounds()[rank];
        let first_dark = peers::range(rank, peers.size(), self.particles()).start;
        let dark = HEAD + 8 * (CELL * self.gas.count()) as u64;
        (
            HEAD + 8 * (CELL * first) as u64,
            dark + 8 * (DARK * first_dark) as u64,
            dark + 8 * (DARK * self.particles()) as u64,
        )
    }

    /// Save a companion next to an already closed, collectively written
    /// gas snapshot. Bind the input seed and both files. The temporary file
    /// is published only after all ranks have synced their assigned ranges.
    pub fn write_divided_field(&self, path: &Path, seed: f64) -> io::Result<()> {
        let valid = self.field_ids.is_some()
            && self.sources.is_none()
            && self.divided.is_some()
            && self.gas.part().is_some()
            && self.pull.len() == self.gas.own().len() + self.dark.len()
            && self.loads.len() == self.pull.len()
            && valid_clock(self.field_clock, self.particles())
            && seed.is_finite()
            && current().is_some();
        if !peers::agree(valid) || !same_controls(seed, self.field_clock) {
            return Err(Error::other("not a divided magnetic snapshot"));
        }
        let primary = current().unwrap().rank() == 0;
        let tmp = path.with_extension("field.part");
        let (start, dark, end) = self.field_offsets();
        let field = self.carried.as_ref().unwrap();
        let heat = field.heat.as_ref().unwrap();
        vote((|| {
            if primary {
                let mut file = File::create(&tmp)?;
                file.set_len(end + 32)?;
                file.write_all(tag(self.field_clock))?;
                file.write_all(&stream(File::open(path)?)?)?;
                file.write_all(&self.field_config(seed, self.field_clock))?;
                let [x, y, z] = field.mean;
                let meta: [f64; META] = [
                    f64::from_bits(field.linear),
                    x,
                    y,
                    z,
                    field.work,
                    field.grown,
                    field.growth,
                    heat.given,
                    heat.taken,
                    self.pace,
                    self.weighed,
                    self.potential,
                    self.released,
                    self.gas.added,
                    self.gas.cool,
                    f64::from_bits(self.repeated),
                ];
                put(&mut file, meta)?;
                file.sync_all()?;
            }
            Ok(())
        })())?;
        vote((|| {
            let file = OpenOptions::new().write(true).open(&tmp)?;
            let mut out = io::BufWriter::new(file);
            out.seek(SeekFrom::Start(start))?;
            let own = self.gas.own();
            for (j, i) in own.clone().enumerate() {
                let [x, y, z] = field.potential[i];
                let [u, v, w] = self.pull[j];
                let row: [f64; CELL] = [
                    f64::from(self.field_ids.as_ref().unwrap()[j]),
                    x,
                    y,
                    z,
                    heat.energy[i],
                    u,
                    v,
                    w,
                    self.loads[j].1,
                ];
                put(&mut out, row)?;
            }
            out.seek(SeekFrom::Start(dark))?;
            for j in own.len()..self.pull.len() {
                let [u, v, w] = self.pull[j];
                put(&mut out, [u, v, w, self.loads[j].1])?;
            }
            out.flush()?;
            out.get_ref().sync_all()
        })())?;
        vote((|| {
            if primary {
                let digest = stream(File::open(&tmp)?.take(end))?;
                let mut file = OpenOptions::new().write(true).open(&tmp)?;
                file.seek(SeekFrom::Start(end))?;
                file.write_all(&digest)?;
                file.sync_all()?;
                rename(&tmp, path.with_extension("field"))?;
            }
            Ok(())
        })())
    }

    /// Resume on any supported rank count. The caller first restores the
    /// corresponding native gas, dark particles and clock. Each rank reads
    /// only its assigned range of potential and previous gravity data.
    pub fn read_divided_field(&mut self, path: &Path, seed: f64) -> io::Result<()> {
        self.read_divided_field_with_clock(path, seed, GravityClock::Shared)
    }

    /// Restore a divided field with the gravity schedule used by its writer.
    /// Rank counts can change, but the selected clock and seed must match.
    pub fn read_divided_field_with_clock(
        &mut self,
        path: &Path,
        seed: f64,
        clock: GravityClock,
    ) -> io::Result<()> {
        let valid = self.divided.is_some()
            && valid_clock(clock, self.particles())
            && self.carried.is_none()
            && self.sources.is_none()
            && self.gas.part().is_some()
            && current().is_some()
            && seed.is_finite();
        if !peers::agree(valid) || !same_controls(seed, clock) {
            return Err(Error::other("not a divided gas restart"));
        }
        let rank = current().unwrap().rank();
        let (start, dark, end) = self.field_offsets();
        let mut file = vote(File::open(path.with_extension("field")))?;
        let metadata = vote((|| {
            let mut magic = [0; 8];
            let mut native = [0; 32];
            let mut config = [0; 32];
            file.read_exact(&mut magic)?;
            file.read_exact(&mut native)?;
            file.read_exact(&mut config)?;
            if &magic != tag(clock)
                || file.metadata()?.len() != end + 32
                || config != self.field_config(seed, clock)
            {
                return Err(Error::other("incompatible magnetic companion"));
            }
            let meta = words::<META>(&mut file)?;
            if rank == 0 {
                file.rewind()?;
                let actual = stream((&mut file).take(end))?;
                let mut digest = [0; 32];
                file.read_exact(&mut digest)?;
                if actual != digest || native != stream(File::open(path)?)? {
                    return Err(Error::other("damaged or stale magnetic checkpoint"));
                }
            }
            Ok(meta)
        })())?;
        let [
            linear,
            x,
            y,
            z,
            work,
            grown,
            growth,
            given,
            taken,
            pace,
            weighed,
            potential,
            released,
            added,
            cool,
            repeated,
        ] = metadata;
        if !peers::alike(&metadata)
            || !peers::agree(
                metadata[1..15].iter().all(|v| v.is_finite())
                    && pace > 0.
                    && weighed > 0.
                    && weighed <= self.a
                    && repeated.to_bits() == self.repeated,
            )
        {
            return Err(Error::other("inconsistent magnetic clock"));
        }
        let own = self.gas.own();
        let mut labels = Vec::with_capacity(own.len());
        let mut values = Vec::with_capacity(own.len());
        let mut pull = Vec::with_capacity(own.len() + self.dark.len());
        let mut loads = Vec::with_capacity(pull.capacity());
        vote((|| {
            let mut input = io::BufReader::new(file);
            input.seek(SeekFrom::Start(start))?;
            for _ in own.clone() {
                let [id, x, y, z, e, u, v, w, cost] = words::<CELL>(&mut input)?;
                if id != f64::from(id as u32) {
                    return Err(Error::other("invalid magnetic label"));
                }
                labels.push(id as u32);
                values.push([x, y, z, e]);
                pull.push([u, v, w]);
                loads.push((rank, cost));
            }
            input.seek(SeekFrom::Start(dark))?;
            for _ in &self.dark {
                let [u, v, w, cost] = words::<DARK>(&mut input)?;
                pull.push([u, v, w]);
                loads.push((rank, cost));
            }
            if pull.as_flattened().iter().any(|v| !v.is_finite())
                || loads.iter().any(|(_, v)| !v.is_finite() || *v < 0.)
            {
                return Err(Error::other("invalid gravity checkpoint row"));
            }
            Ok(())
        })())?;
        let rows = self.gas.rows(|i| values[i - own.start]);
        let field = Carried {
            potential: rows.iter().map(|r| [r[0], r[1], r[2]]).collect(),
            heat: Some(Heat {
                energy: rows.iter().map(|r| r[3]).collect(),
                given,
                taken,
            }),
            mean: [x, y, z],
            linear: linear.to_bits(),
            force: true,
            damped: true,
            careful: true,
            work,
            grown,
            growth,
        };
        self.attach_field(field, labels, clock)
            .map_err(|e| Error::other(e.to_string()))?;
        (self.pace, self.weighed, self.potential, self.released) =
            (pace, weighed, potential, released);
        (self.gas.added, self.gas.cool) = (added, cool);
        self.pull = pull;
        self.loads = loads;
        Ok(())
    }
}
