//! Start an MPI source history from an evolved, source-free box.
//! C2 snapshots contain neither the mesh motion nor a source ledger.
//! Keep the parent integral as provenance. The source clock starts here.
use super::{
    BOX, CELL, Conserved, Dark, FAINT, FIRST, File, GAMMA, Gas, HEAD, Motion, PARTICLE, Path,
    Result, SIDE, WIDTH, collectively, fs, gas_range, own_particles, peers, read_at, writes,
};
use sha2::{Digest, Sha256};
use std::io::{BufReader, Seek};

pub(super) struct Parent {
    file: File,
    head: [f64; HEAD],
    pub(super) side: usize,
    pub(super) motion: Motion,
}

impl Parent {
    pub(super) fn open(flag: &str, path: &str) -> Result<Option<Self>> {
        let motion = match flag {
            "--c2-flow" => Motion::Flow,
            "--c2-collapsing" => Motion::Collapsing,
            "--c2-angled" => Motion::Angled,
            _ => return Ok(None),
        };
        if peers::current().is_none() {
            return Err("C2 source starts require the MPI driver".into());
        }
        let parent = collectively(Self::read(Path::new(path), motion))?;
        if !peers::alike(&parent.head) {
            return Err("different parent headers across MPI ranks".into());
        }
        Ok(Some(parent))
    }

    fn read(path: &Path, motion: Motion) -> Result<Self> {
        if super::magnetic(path).try_exists()? {
            return Err("stellar sources cannot import a magnetic C2 snapshot".into());
        }
        let file = File::open(path)?;
        let head: [f64; HEAD] = read_at(&file, 0, HEAD)?
            .try_into()
            .map_err(|_| "short C2 header")?;
        let [a, steps, retries, _, gas, dark] = head;
        let side = (4..=SIDE)
            .find(|&n| SIDE.is_multiple_of(n) && n.pow(3) as f64 == gas)
            .ok_or("C2 must be a fixed-count gas box")?;
        let bytes = 8 * (HEAD + (CELL + PARTICLE) * side.pow(3));
        if !head.iter().all(|v| v.is_finite())
            || !(FIRST..1.0).contains(&a)
            || [steps, retries]
                .iter()
                .any(|&v| v < 0.0 || v.fract() != 0.0 || v > (1_u64 << 53) as f64)
            || (steps == 0.0) != (a == FIRST)
            || gas != dark
            || file.metadata()?.len() != bytes as u64
        {
            return Err("invalid C2 box header or size".into());
        }
        Ok(Self {
            file,
            head,
            side,
            motion,
        })
    }

    pub(super) fn a(&self) -> f64 {
        self.head[0]
    }

    // Only the writer streams the digest. Every process reads its own
    // ranges for the mesh. The input file must be immutable and shared.
    fn provenance(&self) -> Result<String> {
        let mut file = &self.file;
        file.rewind()?;
        let mut hash = Sha256::new();
        std::io::copy(&mut BufReader::new(file), &mut hash)?;
        Ok(format!(
            "sha256 {:x}\nmotion {:?}\na {}\nsteps {}\nrepeated {}\nreleased {}\n",
            hash.finalize(),
            self.motion,
            self.a(),
            self.head[1],
            self.head[2],
            self.head[3]
        ))
    }

    pub(super) fn start(&self) -> Result<(Gas, Vec<Dark>)> {
        // Read and validate *all* owner rows before entering Gas::divided.
        let (sites, cells, volumes, centers, dark) = collectively((|| {
            let count = self.side.pow(3);
            let own = gas_range(count, true);
            let rows = read_at(&self.file, HEAD + CELL * own.start, CELL * own.len())?;
            let mut sites = Vec::with_capacity(own.len());
            let mut cells = Vec::with_capacity(own.len());
            let mut volumes = Vec::with_capacity(own.len());
            let mut centers = Vec::with_capacity(own.len());
            for row in rows.as_chunks::<CELL>().0 {
                let (x, q, center, volume) = gas_row(row)?;
                sites.push(x);
                cells.push(q);
                centers.push(center);
                volumes.push(volume);
            }
            let own = own_particles(count);
            let offset = HEAD + CELL * count + PARTICLE * own.start;
            let rows = read_at(&self.file, offset, PARTICLE * own.len())?;
            let dark = rows
                .as_chunks::<PARTICLE>()
                .0
                .iter()
                .map(dark_row)
                .collect::<Result<Vec<_>>>()?;
            Ok((sites, cells, volumes, centers, dark))
        })())?;
        let mut gas = Gas::divided(
            BOX,
            GAMMA,
            self.motion,
            self.side.pow(3),
            (sites, cells),
            &volumes,
        )?;
        let matches = gas.own().zip(volumes).zip(centers).all(|((i, v), center)| {
            let offset = BOX.nearest_image(super::sub(gas.home(i), center));
            (gas.mesh.shapes[i].volume / v - 1.0).abs() <= 1.0e-8
                && offset.iter().all(|d| d.abs() <= 1.0e-8 * v.cbrt())
        });
        if !peers::agree(matches) {
            return Err("C2 Voronoi centers or volumes changed on import".into());
        }
        // Keep both the entropy and the energy debt of the original cell.
        gas.faint = FAINT;
        Ok((gas, dark))
    }
}

type GasRow = ([f64; 3], Conserved, [f64; 3], f64);

fn inside(p: [f64; 3]) -> bool {
    p.into_iter().all(|x| (0.0..WIDTH).contains(&x))
}

fn gas_row(r: &[f64; CELL]) -> Result<GasRow> {
    let site = [r[0], r[1], r[2]];
    let q = Conserved {
        mass: r[3],
        momentum: [r[4], r[5], r[6]],
        energy: r[7],
        tracers: [r[8], r[9], r[10], r[11]],
    };
    if !r.iter().all(|v| v.is_finite())
        || !inside(site)
        || q.mass <= 0.0
        || !q.thermal().is_finite()
        || q.thermal() <= 0.0
        || r[8] != 0.0
        || r[9] != 0.0
        || r[11] <= 0.0
        || r[15] <= 0.0
    {
        return Err("invalid C2 gas state or existing stellar tracers".into());
    }
    Ok((site, q, [r[12], r[13], r[14]], r[15]))
}

fn dark_row(r: &[f64; PARTICLE]) -> Result<Dark> {
    let position = [r[1], r[2], r[3]];
    if !r.iter().all(|v| v.is_finite()) || !inside(position) || r[0] <= 0.0 {
        return Err("invalid C2 dark particle".into());
    }
    Ok(Dark {
        mass: r[0],
        position,
        velocity: [r[4], r[5], r[6]],
    })
}

/// Reject a different parent or a switch to an ordinary source start.
/// Call before opening any output tables. A relocated identical file is fine.
pub(super) fn bind(folder: &Path, parent: Option<&Parent>, resumed: bool) -> Result<()> {
    collectively(if writes() {
        record(folder, parent, resumed)
    } else {
        Ok(())
    })
}

fn record(folder: &Path, parent: Option<&Parent>, resumed: bool) -> Result<()> {
    let path = folder.join("c2-origin.txt");
    let Some(parent) = parent else {
        return if path.try_exists()? {
            Err("C2 origin requires the original source start".into())
        } else {
            Ok(())
        };
    };
    let expected = parent.provenance()?;
    if resumed || path.try_exists()? {
        if fs::read_to_string(path)? != expected {
            return Err("C2 origin changed on resume".into());
        }
    } else {
        fs::write(path, expected)?;
    }
    Ok(())
}
