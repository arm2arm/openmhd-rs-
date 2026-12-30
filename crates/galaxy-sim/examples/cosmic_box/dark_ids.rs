//! Dark particle labels for future matched unrefined gas boxes.
//! The companion binds the native file, the run's initial bytes and
//! the ordered AREPO ID vector. See arepo/history/ids/PROTOCOL.md.

use super::{
    CELL, FIRST, HEAD, PARTICLE, Result, SIDE, Universe, in_step, own_particles, peers, read_at,
    writes,
};
use sha2::{Digest, Sha256};
use std::fs::{self, File};
use std::io::{self, ErrorKind, Seek, Write};
use std::path::Path;

const MAGIC: &[u8; 8] = b"DXID0001";
const HEADER: usize = 8 + 8 + 32 + 32;

fn invalid(message: &'static str) -> io::Error {
    io::Error::new(ErrorKind::InvalidData, message)
}

fn native(path: &Path, n: usize, first: bool) -> io::Result<[u8; 32]> {
    let mut file = File::open(path)?;
    let head = read_at(&file, 0, HEAD)?;
    if head[4] != n as f64
        || head[5] != n as f64
        || file.metadata()?.len() != (8 * (HEAD + (CELL + PARTICLE) * n)) as u64
        || (first && (head[0] != FIRST || head[1] != 0.0))
    {
        return Err(invalid("unexpected native gas box for dark IDs"));
    }
    let mut hash = Sha256::new();
    file.rewind()?;
    io::copy(&mut file, &mut hash)?;
    Ok(hash.finalize().into())
}

fn validate(ids: &[u32], count: usize) -> io::Result<()> {
    if ids.len() != count {
        return Err(invalid("wrong global dark ID count"));
    }
    let mut seen = vec![false; count];
    for &id in ids {
        let i = (id as usize).wrapping_sub(count + 1);
        if i >= count || seen[i] {
            return Err(invalid("dark IDs must be a permutation of N+1 through 2N"));
        }
        seen[i] = true;
    }
    Ok(())
}

pub(crate) struct DarkIds {
    own: Vec<u32>,
    // Only the writer needs the initial hash during a fresh run.
    origin: Option<[u8; 32]>,
}

impl DarkIds {
    pub(crate) fn begin(
        path: &Path,
        count: usize,
        resumed: bool,
        enabled: bool,
    ) -> Result<Option<Self>> {
        if count == 0 || count > SIDE.pow(3) {
            return Err("unsupported dark ID count".into());
        }
        if !enabled {
            if resumed {
                let absent = matches!(path.with_extension("bin.ids").try_exists(), Ok(false));
                if !peers::agree(absent) {
                    return Err("check the dark ID companion and resume with --dark-ids".into());
                }
            }
            return Ok(None);
        }
        if resumed {
            let loaded = Self::read(path, count);
            let good = peers::agree(loaded.is_ok());
            let labels = loaded?;
            if !good {
                return Err("another rank rejected the dark IDs".into());
            }
            return Ok(Some(labels));
        }
        let own = own_particles(count)
            .map(|i| (count + 1 + i) as u32)
            .collect();
        Ok(Some(Self { own, origin: None }))
    }

    fn read(path: &Path, count: usize) -> io::Result<Self> {
        let sidecar = path.with_extension("bin.ids");
        let size = HEADER + count * 4;
        if fs::metadata(&sidecar)?.len() != (size + 32) as u64 {
            return Err(invalid("wrong dark ID file size"));
        }
        let bytes = fs::read(sidecar)?;
        if bytes.len() != size + 32
            || &bytes[..8] != MAGIC
            || bytes[8..16] != (count as u64).to_le_bytes()
            || bytes[size..] != Sha256::digest(&bytes[..size])[..]
        {
            return Err(invalid("invalid dark ID header or checksum"));
        }
        let origin = native(&path.with_file_name("a-0.0156.bin"), count, true)?;
        if bytes[16..48] != origin || bytes[48..80] != native(path, count, false)? {
            return Err(invalid(
                "dark IDs belong to another native snapshot or initial state",
            ));
        }
        let ids: Vec<_> = bytes[HEADER..size]
            .as_chunks::<4>()
            .0
            .iter()
            .map(|&word| u32::from_le_bytes(word))
            .collect();
        validate(&ids, count)?;
        Ok(Self {
            own: ids[own_particles(count)].to_vec(),
            origin: Some(origin),
        })
    }

    pub(crate) fn sort(&mut self, run: &mut Universe) -> Result<()> {
        run.sort_with_dark_ids(&mut self.own)?;
        Ok(())
    }

    pub(super) fn write(&mut self, run: &Universe, path: &Path) -> Result<()> {
        let n = run.particles();
        if !peers::agree(
            self.own.len() == run.dark.len() && self.own.len() == own_particles(n).len(),
        ) {
            return Err("dark ID ownership mismatch".into());
        }
        let gathered;
        let ids = if let Some(team) = peers::current().filter(|team| team.size() > 1) {
            let words = self.own.iter().copied().map(f64::from).collect();
            let global = peers::share_joined(team.as_ref(), words)?;
            gathered = global.into_iter().map(|x| x as u32).collect::<Vec<_>>();
            &gathered
        } else {
            &self.own
        };
        in_step(if writes() {
            (|| {
                validate(ids, n)?;
                let digest = native(path, n, self.origin.is_none())?;
                let origin = *self.origin.get_or_insert(digest);
                let mut bytes = Vec::with_capacity(HEADER + 4 * n + 32);
                bytes.extend_from_slice(MAGIC);
                bytes.extend_from_slice(&(n as u64).to_le_bytes());
                bytes.extend_from_slice(&origin);
                bytes.extend_from_slice(&digest);
                for id in ids {
                    bytes.extend_from_slice(&id.to_le_bytes());
                }
                let hash = Sha256::digest(&bytes);
                bytes.extend_from_slice(&hash);
                let tmp = path.with_extension("bin.ids.part");
                let mut f = File::create(&tmp)?;
                f.write_all(&bytes)?;
                f.sync_all()?;
                fs::rename(tmp, path.with_extension("bin.ids"))
            })()
        } else {
            Ok(())
        })
    }
}
