//! Direct, size-checked exchanges. Route identity covers the mesh and law,
//! phase, sender and recipient. Never enter the next MPI operation on just
//! the ranks that accepted a packet.
use super::*;

pub(super) struct Route<'a, L> {
    pub layout: &'a L,
    key: [u8; 32],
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

    fn seal(&self, phase: u8, from: usize, to: usize, data: &[u8]) -> [u8; 32] {
        digest(&[
            &self.key,
            &[phase],
            &(from as u64).to_le_bytes(),
            &(to as u64).to_le_bytes(),
            data,
        ])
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
        for (r, buf) in out.iter_mut().enumerate() {
            if r != rank {
                buf.extend(self.seal(phase, rank, r, buf));
            }
        }
        let incoming = self.layout.peer_messages(&out);
        drop(out);
        joined(
            self.layout,
            (|| {
                let mut rows = incoming?;
                if rows.len() != size || !rows[rank].is_empty() {
                    return Err("PM peer table".into());
                }
                for (r, bytes) in rows.iter_mut().enumerate() {
                    if r == rank {
                        continue;
                    }
                    let n = bytes.len().checked_sub(32).ok_or("short PM packet")?;
                    if bytes[n..] != self.seal(phase, r, rank, &bytes[..n]) {
                        return Err("PM route or payload changed".into());
                    }
                    bytes.truncate(n);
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
    transpose_block(route, from, to, field, inverse.is_some(), phase)
}

/// A second forward-order transpose restores ZYX ordering for energy.
/// Keep a distinct phase from the initial FFT transpose, even on equal cuts.
pub(super) fn transpose_block<L: Reductions>(
    route: &Route<'_, L>,
    from: &Cut,
    to: &Cut,
    field: Vec<Complex64>,
    inverse: bool,
    phase: u8,
) -> Result<Vec<Complex64>> {
    let n = from.n;
    let at = |local, other, k| {
        if inverse {
            (local * n + k) * n + other
        } else {
            (local * n + other) * n + k
        }
    };
    let mut out = route.writers();
    for (writer, planes) in out.iter_mut().zip(&to.planes) {
        for a in 0..from.local().len() {
            for &b in planes {
                for k in 0..n {
                    let x = field[at(a, b, k)];
                    writer.floats(&[x.re, x.im]);
                }
            }
        }
    }
    drop(field);
    let incoming = route.send(phase, out)?;
    joined(
        route.layout,
        (|| {
            let mut result = allocate(to.len(), Complex64::default()).map_err(|e| e.to_string())?;
            for (packet, planes) in incoming.iter().zip(&from.planes) {
                let mut reader = Decoder::new(packet);
                for &a in planes {
                    for b in 0..to.local().len() {
                        for k in 0..n {
                            let [re, im] = reader.floats()?;
                            result[at(b, a, k)] = Complex64::new(re, im);
                        }
                    }
                }
                reader.finish()?;
            }
            Ok(result)
        })(),
    )
}
