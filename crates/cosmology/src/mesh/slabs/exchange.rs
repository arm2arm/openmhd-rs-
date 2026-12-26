//! Direct, size-checked exchanges. Route identity covers the mesh and law,
//! phase, sender and recipient. Never enter the next MPI operation on just
//! the ranks that accepted a packet.
use super::*;
use mhd_parallel::peers::noted;
use rayon::prelude::*;

const SEAL_BLOCK: usize = 1 << 18;

pub(super) struct Route<'a, L> {
    pub layout: &'a L,
    key: [u8; 32],
}

/// Call inside the local team. Large packets hash independent blocks first.
fn seal(key: &[u8; 32], phase: u8, from: usize, to: usize, data: &[u8]) -> [u8; 32] {
    let blocks = mhd_parallel::map_indexed(
        data.len().div_ceil(SEAL_BLOCK),
        std::num::NonZeroUsize::MIN,
        |i| digest(&[&data[i * SEAL_BLOCK..((i + 1) * SEAL_BLOCK).min(data.len())]]),
    )
    .concat();
    digest(&[
        key,
        &[phase],
        &(from as u64).to_le_bytes(),
        &(to as u64).to_le_bytes(),
        &(data.len() as u64).to_le_bytes(),
        &blocks,
    ])
}

impl<'a, L: Reductions> Route<'a, L> {
    pub fn new(layout: &'a L, key: [u8; 32]) -> Self {
        Self { layout, key }
    }

    pub fn writers(&self) -> Vec<Encoder> {
        (0..self.layout.ranks().get())
            .map(|_| Encoder::new())
            .collect()
    }

    /// Keep the local block in its original rank slot. This also preserves
    /// the order of sums when an assignment straddles the partition.
    pub fn send(&self, phase: u8, writers: Vec<Encoder>) -> Result<Vec<Vec<u8>>> {
        self.send_bytes(phase, writers.into_iter().map(Encoder::finish).collect())
    }

    /// `send` for payloads without an encoder.
    pub fn send_bytes(&self, phase: u8, mut out: Vec<Vec<u8>>) -> Result<Vec<Vec<u8>>> {
        let rank = self.layout.rank();
        let size = self.layout.ranks().get();
        let local = std::mem::take(&mut out[rank]);
        let key = self.key;
        let packets = |rows: &[Vec<u8>]| rows.iter().filter(|row| !row.is_empty()).count();
        // Empty packets are not sent, so their number replaces their seals.
        let sent = packets(&out);
        let out = self.layout.with_local_team(|| {
            let seals = mhd_parallel::map_indexed(size, std::num::NonZeroUsize::MIN, |r| {
                (!out[r].is_empty()).then(|| seal(&key, phase, rank, r, &out[r]))
            });
            for (buf, seal) in out.iter_mut().zip(seals) {
                buf.extend(seal.into_iter().flatten());
            }
            out
        })?;
        let incoming = noted("mesh messages", || self.layout.peer_messages(&out));
        drop(out);
        let found = incoming.as_deref().map_or(0, packets);
        let [lost] = self.layout.sum_words([sent as i64 - found as i64]);
        joined(
            self.layout,
            (|| {
                let mut rows = incoming?;
                if lost != 0 {
                    return Err("PM packets were lost".into());
                }
                if rows.len() != size || !rows[rank].is_empty() {
                    return Err("PM peer table".into());
                }
                rows = self.layout.with_local_team(|| {
                    let valid = mhd_parallel::map_indexed(size, std::num::NonZeroUsize::MIN, |r| {
                        let Some(n) = rows[r].len().checked_sub(32) else {
                            return rows[r].is_empty();
                        };
                        r != rank && rows[r][n..] == seal(&key, phase, r, rank, &rows[r][..n])
                    });
                    if valid.contains(&false) {
                        return Err("PM route or payload changed".to_string());
                    }
                    Ok(rows)
                })??;
                for (r, bytes) in rows.iter_mut().enumerate() {
                    if r != rank {
                        bytes.truncate(bytes.len().saturating_sub(32));
                    }
                }
                rows[rank] = local;
                Ok(rows)
            })(),
        )
    }
}

/// ZYX -> YZX after the forward x,y transforms. YZX -> XZY after
/// inverse x. A packet contains a rectangular block in source order.
/// Remote indexes are implicit in the two agreed plane directories.
pub(super) fn transpose<L: Reductions>(
    route: &Route<'_, L>,
    from: &Cut,
    to: &Cut,
    field: Vec<Complex64>,
    inverse: Option<usize>,
) -> Result<Vec<Complex64>> {
    let phase = inverse.map_or(3, |i| 4 + i as u8);
    transpose_block(route, from, to, field, from.n, inverse.is_some(), phase)
}

/// A second forward-order transpose restores ZYX ordering for energy.
/// Keep a distinct phase from the initial FFT transpose, even on equal cuts.
/// The third axis, which both slabs hold whole, has `depth` entries.
pub(super) fn transpose_block<L: Reductions>(
    route: &Route<'_, L>,
    from: &Cut,
    to: &Cut,
    field: Vec<Complex64>,
    depth: usize,
    inverse: bool,
    phase: u8,
) -> Result<Vec<Complex64>> {
    let n = from.n;
    let at = |local, other, k| {
        if inverse {
            (local * n + k) * n + other
        } else {
            (local * n + other) * depth + k
        }
    };
    const WIDTH: usize = 16;
    let row = depth * WIDTH;
    let out = route.layout.with_local_team(|| {
        to.planes
            .iter()
            .map(|planes| {
                let mut bytes = vec![0u8; from.local().len() * planes.len() * row];
                let pack = |a: usize, part: &mut [u8]| {
                    for (&b, line) in planes.iter().zip(part.chunks_exact_mut(row)) {
                        for (k, slot) in line.as_chunks_mut::<WIDTH>().0.iter_mut().enumerate() {
                            let x = field[at(a, b, k)];
                            slot[..8].copy_from_slice(&x.re.to_bits().to_le_bytes());
                            slot[8..].copy_from_slice(&x.im.to_bits().to_le_bytes());
                        }
                    }
                };
                blocks(&mut bytes, planes.len() * row, pack);
                bytes
            })
            .collect::<Vec<_>>()
    })?;
    drop(field);
    let incoming = route.send_bytes(phase, out)?;
    joined(
        route.layout,
        (|| {
            let mut result = allocate(to.local().len() * n * depth, Complex64::default())
                .map_err(|e| e.to_string())?;
            let width = to.local().len() * row;
            for (packet, planes) in incoming.iter().zip(&from.planes) {
                if packet.len() != planes.len() * width {
                    return Err("invalid PM transpose width".into());
                }
            }
            route.layout.with_local_team(|| {
                blocks(&mut result, n * depth, |b, plane| {
                    for (packet, planes) in incoming.iter().zip(&from.planes) {
                        for (i, &a) in planes.iter().enumerate() {
                            let line = &packet[i * width + b * row..][..row];
                            for (k, x) in line.as_chunks::<WIDTH>().0.iter().enumerate() {
                                let word = |j: usize| {
                                    f64::from_le_bytes(std::array::from_fn(|m| x[j + m]))
                                };
                                plane[at(0, a, k)] = Complex64::new(word(0), word(8));
                            }
                        }
                    }
                });
                result
            })
        })(),
    )
}

/// Fill equal blocks independently of the size of the local team.
pub(super) fn blocks<T: Send>(
    data: &mut [T],
    width: usize,
    work: impl Fn(usize, &mut [T]) + Sync + Send,
) {
    if width == 0 {
        return;
    }
    if mhd_parallel::team_size() > 1 {
        data.par_chunks_exact_mut(width)
            .enumerate()
            .for_each(|(i, part)| work(i, part));
    } else {
        for (i, part) in data.chunks_exact_mut(width).enumerate() {
            work(i, part);
        }
    }
}
