//! One periodic tessellation clipped jointly by peers with the same sites.
//!
//! Each process clips its share of the cells and sends the certificates of
//! [`super::super::certified`]. Every process then checks all cells and
//! publishes the complete geometry, equal to that of a build alone.
use super::super::certified;
use super::*;
use mhd_parallel::peers::{Peers, timed};

/// Consecutive cells assigned together. Neighbouring groups go to different
/// processes, since the cost of a cell varies slowly through the box.
const GROUP: usize = 64;

pub(super) struct Clips {
    epoch: [u8; 32],
    size: usize,
    /// The message of each process as words, and where each of its packets
    /// starts. An empty packet marks a cell that could not be clipped.
    messages: Vec<Vec<f64>>,
    starts: Vec<Vec<usize>>,
}

fn owner(size: usize, cell: usize) -> usize {
    cell / GROUP % size
}

/// Position of a cell among those of its process.
fn local(size: usize, cell: usize) -> usize {
    cell / (GROUP * size) * GROUP + cell % GROUP
}

fn words(bytes: &[u8]) -> impl Iterator<Item = f64> + '_ {
    bytes.chunks(8).map(|part| {
        let mut word = [0; 8];
        word[..part.len()].copy_from_slice(part);
        f64::from_bits(u64::from_le_bytes(word))
    })
}

impl Clips {
    /// Clip all cells of `work` together. Call on the communicating thread of
    /// every process with the same sites.
    pub(super) fn new(
        work: &OwnerClipping<'_>,
        domain: Domain3,
        sites: &[Generator3],
        peers: &dyn Peers,
    ) -> std::result::Result<Self, String> {
        let (rank, size) = (peers.rank(), peers.size());
        let epoch = certified::generation(domain, sites, &vec![0; sites.len()]);
        let own: Vec<_> = (0..sites.len())
            .filter(|&i| owner(size, i) == rank)
            .collect();
        let packets = timed(Some(peers), "clip", || {
            crate::parallel::map_indexed(own.len(), NonZeroUsize::MIN, |k| {
                work.certificate(own[k], &epoch).unwrap_or_default()
            })
        });
        // The byte length precedes each packet, padded to whole words.
        let mut message = Vec::with_capacity(packets.iter().map(|p| p.len() / 8 + 2).sum());
        for packet in &packets {
            message.push(packet.len() as f64);
            message.extend(words(packet));
        }
        let to_all = |values: &Vec<f64>| -> Vec<_> {
            let send = |r| {
                if r == rank {
                    Vec::new()
                } else {
                    values.clone()
                }
            };
            (0..size).map(send).collect()
        };
        let mut ones = vec![1; size];
        ones[rank] = 0;
        let lengths = peers.exchange(to_all(&vec![message.len() as f64]), &ones)?;
        let lengths: Vec<_> = lengths
            .iter()
            .map(|v| v.first().map_or(0, |&n| n as usize))
            .collect();
        let mut messages = timed(Some(peers), "clip messages", || {
            peers.exchange(to_all(&message), &lengths)
        })?;
        messages[rank] = message;
        let starts = messages.iter().map(|message| {
            let (mut starts, mut next) = (Vec::new(), 0);
            while let Some(&bytes) = message.get(next) {
                starts.push(next);
                next += 1 + (bytes as usize).div_ceil(8);
            }
            starts
        });
        Ok(Self {
            epoch,
            size,
            starts: starts.collect(),
            messages,
        })
    }

    /// Rebuild and check one cell. A cell without a certificate is clipped
    /// here, so that every process meets the error of a build alone.
    pub(super) fn piece(&self, work: &OwnerClipping<'_>, cell: usize) -> Result<OwnerAssembly> {
        let missing = GeometryError3::InvalidTopology("shared clip certificate");
        let from = owner(self.size, cell);
        let message = &self.messages[from];
        let Some(&start) = self.starts[from].get(local(self.size, cell)) else {
            return Err(missing);
        };
        let length = message[start] as usize;
        if length == 0 {
            let mut piece = OwnerAssembly::default();
            return work.append_owner(cell, &mut piece).map(|()| piece);
        }
        let body = message.get(start + 1..start + 1 + length.div_ceil(8));
        let mut bytes: Vec<_> = body
            .ok_or(missing.clone())?
            .iter()
            .flat_map(|w| w.to_bits().to_le_bytes())
            .collect();
        bytes.truncate(length);
        let checked = work.decode_certificate(cell, &self.epoch, &bytes);
        checked.map(|(piece, _)| piece).map_err(|_| missing)
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_parallel::peers;

    #[test]
    fn cells_of_all_processes_are_numbered_once() {
        for size in [2, 3, 5] {
            let mut next = vec![0; size];
            for cell in 0..1000 {
                let r = owner(size, cell);
                assert_eq!(local(size, cell), next[r]);
                next[r] += 1;
            }
        }
    }

    #[test]
    fn peers_build_the_geometry_of_one_process() {
        let (domain, sites) = super::super::tests::displaced(8);
        let contents = |s: &SupportedGeometry3| {
            let g = s.geometry();
            let faces = format!("{:?} {:?} {:?}", g.cells(), g.faces(), g.quality());
            (faces, format!("{:?}", s.support))
        };
        let alone = HalfSpaceOracle3::build_supported_indexed_periodic(domain, &sites).unwrap();
        for size in [2, 3] {
            for found in peers::local::run(size, |rank| {
                crate::parallel::with_threads(1 + rank % 2, || {
                    let peers = peers::current().unwrap();
                    HalfSpaceOracle3::build_supported_indexed_periodic_with(
                        domain,
                        &sites,
                        Some(&*peers),
                    )
                })
                .unwrap()
                .unwrap()
            }) {
                assert!(contents(&found) == contents(&alone));
            }
        }
    }
}
