//! Deposit and gather for many rank-owned particles. Each group of particles
//! sums its own patch before the exchange, and a needed field node is sent to
//! a rank once. The caller's groups and their order must not depend on the
//! rank count: then the deposited sums do not either.
use super::{
    exchange::{Route, blocks},
    *,
};
use mhd_parallel::peers::noted;
use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

const RUN: usize = 1 << 20;

/// Nodes of a z-owned slab: a start and a length, then the values.
struct Patches {
    out: Vec<Vec<u8>>,
}

/// Nodes needed by this rank, one bit each, with the number of
/// earlier set bits for every word.
struct Needed {
    words: Vec<u64>,
    before: Vec<u32>,
    count: usize,
}

impl Needed {
    fn slot(&self, j: usize) -> usize {
        let below = self.words[j / 64] & ((1u64 << (j % 64)) - 1);
        self.before[j / 64] as usize + below.count_ones() as usize
    }

    /// Runs of set bits inside a range of nodes.
    fn runs(&self, range: Range<usize>) -> Vec<(usize, usize)> {
        let mut runs: Vec<(usize, usize)> = Vec::new();
        let mut j = range.start;
        while j < range.end {
            let word = self.words[j / 64] >> (j % 64);
            if word == 0 {
                j = (j / 64 + 1) * 64;
                continue;
            }
            j += word.trailing_zeros() as usize;
            if j >= range.end {
                break;
            }
            let ones = (!(self.words[j / 64] >> (j % 64))).trailing_zeros() as usize;
            let n = ones.min(64 - j % 64).min(range.end - j);
            match runs.last_mut() {
                Some((a, m)) if *a + *m == j && *m + n < RUN => *m += n,
                _ => runs.push((j, n)),
            }
            j += n;
        }
        runs
    }
}

fn put(out: &mut Vec<u8>, word: u64) {
    out.extend_from_slice(&word.to_le_bytes());
}

fn words(bytes: &[u8]) -> impl Iterator<Item = u64> + '_ {
    bytes
        .as_chunks::<8>()
        .0
        .iter()
        .map(|w| u64::from_le_bytes(std::array::from_fn(|k| w[k])))
}

impl ParticleMesh {
    /// `distributed_mesh_forces` for particles in consecutive groups.
    /// `starts` holds the first particle of every group and the end.
    pub(crate) fn grouped_mesh_forces(
        &self,
        layout: &impl Reductions,
        local: &[ComovingParticle],
        starts: &[usize],
        gravity: f64,
    ) -> Result<(Vec<Vec3>, SlabWork)> {
        layout.agree(b"pm-slab-groups-v1")?;
        match self.assignment {
            Assignment::Cic => self.grouped(layout, local, starts, gravity, |x| self.stencil(x)),
            Assignment::Tsc => {
                self.grouped(layout, local, starts, gravity, |x| self.tsc_stencil(x))
            }
        }
    }

    fn grouped<const N: usize>(
        &self,
        l: &impl Reductions,
        local: &[ComovingParticle],
        starts: &[usize],
        gravity: f64,
        stencil: impl Fn(Vec3) -> [Entry; N] + Sync + Send,
    ) -> Result<(Vec<Vec3>, SlabWork)> {
        let sources = Sources {
            gas: &[],
            points: Vec::new(),
            transfer: interlace::Transfer::single(self.split.as_ref().map(|s| s.filter.as_slice())),
            volume: None,
        };
        let (route, scale) = self.slab_plan(l, gravity, &sources, b"pm-slab-groups-v1")?;
        let z = Cut::new(self.side, l, false);
        let y = Cut::new(self.side, l, false);
        let covered = starts.first() == Some(&0)
            && starts.last() == Some(&local.len())
            && starts.windows(2).all(|w| w[0] <= w[1]);
        joined(
            l,
            covered
                .then_some(())
                .ok_or_else(|| "PM particle groups".into()),
        )?;
        let input = noted("mesh deposit", || {
            self.deposit_groups(&route, &z, local, starts, &stencil)
        })?;
        let field = noted("mesh fields", || {
            self.real_slab_forces(&route, [&z, &y], input, sources.transfer.filter, scale)
        })?;
        let (values, sampled_nodes) = noted("mesh gather", || {
            self.gather_nodes(&route, &z, &field, local, &stencil)
        })?;
        let half = self.side / 2 + 1;
        let columns = self.side * half;
        let work = SlabWork {
            sources: values.len(),
            deposited_nodes: z.len(),
            spectral_nodes: y.local().len() * columns,
            inverse_nodes: z.len(),
            sampled_nodes,
            fft_lines: 4 * (z.len() / self.side + (z.local().len() + y.local().len()) * half),
        };
        Ok((values, work))
    }

    fn deposit_groups<L: Reductions, const N: usize>(
        &self,
        route: &Route<'_, L>,
        cut: &Cut,
        local: &[ComovingParticle],
        starts: &[usize],
        stencil: &(impl Fn(Vec3) -> [Entry; N] + Sync + Send),
    ) -> Result<Vec<f64>> {
        let l = route.layout;
        let n = self.side;
        let groups = starts.len() - 1;
        // Several groups per job limit the number of small buffers.
        let jobs = groups.div_ceil(16);
        let packed = l.with_local_team(|| {
            mhd_parallel::map_indexed(jobs, std::num::NonZeroUsize::MIN, |job| {
                let mut patches = Patches {
                    out: vec![Vec::new(); cut.planes.len()],
                };
                let (mut entries, mut patch) = (Vec::new(), Vec::new());
                for g in 16 * job..(16 * job + 16).min(groups) {
                    entries.clear();
                    for p in &local[starts[g]..starts[g + 1]] {
                        entries.extend(stencil(p.position()).map(|(j, w)| (j, p.mass() * w)));
                    }
                    if !collect(n, &mut entries, &mut patch) {
                        // A stable sort keeps the particle order within a node.
                        entries.sort_by_key(|&(j, _)| j);
                    }
                    patches.add(cut, n, &entries);
                }
                patches.out
            })
        })?;
        let out = (0..cut.planes.len())
            .map(|r| {
                let mut row = Vec::with_capacity(packed.iter().map(|job| job[r].len()).sum());
                for job in &packed {
                    row.extend_from_slice(&job[r]);
                }
                row
            })
            .collect();
        drop(packed);
        let packets = route.send_bytes(0, out)?;
        let mut mass = joined(l, allocate(cut.len(), 0.).map_err(|e| e.to_string()))?;
        joined(
            l,
            (move || {
                // Order the runs of each plane by rank, then add the planes
                // independently. This keeps the order of every node sum.
                let area = n * n;
                let mut runs = vec![Vec::new(); cut.local().len()];
                for (r, packet) in packets.iter().enumerate() {
                    let mut at = 0;
                    while at < packet.len() {
                        let head = packet.get(at..at + 8).and_then(|w| words(w).next());
                        let head = head.ok_or("short PM deposit")? as usize;
                        let (first, count) = (head / RUN, head % RUN);
                        at += 8;
                        if at + 8 * count > packet.len() || first % area + count > area {
                            return Err("short PM deposit".into());
                        }
                        runs.get_mut(first / area)
                            .ok_or("nonlocal PM contribution")?
                            .push((r, at, first % area, count));
                        at += 8 * count;
                    }
                }
                mass = l.with_local_team(|| {
                    blocks(&mut mass, area, |z, plane| {
                        for &(r, at, first, count) in &runs[z] {
                            let values = words(&packets[r][at..at + 8 * count]);
                            for (m, x) in plane[first..first + count].iter_mut().zip(values) {
                                *m += f64::from_bits(x);
                            }
                        }
                    });
                    mass
                })?;
                if mass.iter().any(|m| !m.is_finite()) {
                    return Err("nonfinite deposited PM mass".into());
                }
                Ok(mass)
            })(),
        )
    }

    fn gather_nodes<L: Reductions, const N: usize>(
        &self,
        route: &Route<'_, L>,
        cut: &Cut,
        grid: &[Vec<f64>; 3],
        local: &[ComovingParticle],
        stencil: &(impl Fn(Vec3) -> [Entry; N] + Sync + Send),
    ) -> Result<(Vec<Vec3>, usize)> {
        let l = route.layout;
        let n = self.side;
        let chunk = local
            .len()
            .div_ceil(4 * mhd_parallel::MAX_CLI_THREADS)
            .max(4096);
        let marks = l.with_local_team(|| {
            // The nodes of all particles overlap, so each thread sets bits at once.
            let words: Vec<_> = (0..(n * n * n).div_ceil(64))
                .map(|_| AtomicU64::new(0))
                .collect();
            mhd_parallel::map_indexed(
                local.len().div_ceil(chunk),
                std::num::NonZeroUsize::MIN,
                |c| {
                    for p in &local[c * chunk..((c + 1) * chunk).min(local.len())] {
                        for (j, _) in stencil(p.position()) {
                            let (word, bit) = (&words[j / 64], 1 << (j % 64));
                            if word.load(Relaxed) & bit == 0 {
                                word.fetch_or(bit, Relaxed);
                            }
                        }
                    }
                },
            );
            let words: Vec<_> = words.into_iter().map(AtomicU64::into_inner).collect();
            let mut count = 0usize;
            let before = words
                .iter()
                .map(|w| {
                    let first = count as u32;
                    count += w.count_ones() as usize;
                    first
                })
                .collect();
            Needed {
                words,
                before,
                count,
            }
        })?;
        joined(
            l,
            (marks.count < u32::MAX as usize)
                .then_some(())
                .ok_or_else(|| "too many PM nodes on one rank".into()),
        )?;
        let mut out = vec![Vec::new(); cut.planes.len()];
        let area = n * n;
        for (planes, writer) in cut.planes.iter().zip(&mut out) {
            let (Some(&first), Some(&last)) = (planes.first(), planes.last()) else {
                continue;
            };
            for (j, m) in marks.runs(first * area..(last + 1) * area) {
                put(writer, ((j - first * area) * RUN + m) as u64);
            }
        }
        let requests = route.send_bytes(7, out)?;
        let reply = joined(
            l,
            (|| {
                let run = |head: u64| (head as usize / RUN, head as usize % RUN);
                if requests
                    .iter()
                    .any(|p| words(p).map(run).any(|(first, m)| first + m > cut.len()))
                {
                    return Err("invalid PM field request".into());
                }
                l.with_local_team(|| {
                    requests
                        .iter()
                        .map(|packet| {
                            let parts: Vec<_> = packet.chunks(8 * 1024).collect();
                            mhd_parallel::map_indexed(
                                parts.len(),
                                std::num::NonZeroUsize::MIN,
                                |i| {
                                    let mut out = Vec::new();
                                    for (first, m) in words(parts[i]).map(run) {
                                        for j in first..first + m {
                                            for axis in grid {
                                                put(&mut out, axis[j].to_bits());
                                            }
                                        }
                                    }
                                    out
                                },
                            )
                            .concat()
                        })
                        .collect::<Vec<_>>()
                })
            })(),
        )?;
        drop(requests);
        // Owners hold ascending planes, so the packets follow the slots.
        let packets = route.send_bytes(8, reply)?;
        let bytes: usize = packets.iter().map(Vec::len).sum();
        joined(
            l,
            (bytes == 24 * marks.count)
                .then_some(())
                .ok_or_else(|| "missing PM field nodes".into()),
        )?;
        let field = l.with_local_team(|| {
            packets
                .iter()
                .flat_map(|packet| {
                    mhd_parallel::map(packet.len() / 24, |i| {
                        let row = &packet[24 * i..24 * i + 24];
                        std::array::from_fn::<f64, 3, _>(|k| {
                            f64::from_le_bytes(std::array::from_fn(|m| row[8 * k + m]))
                        })
                    })
                })
                .collect::<Vec<_>>()
        })?;
        drop(packets);
        let values = l.with_local_team(|| {
            mhd_parallel::try_map(local.len(), |i| {
                let row = stencil(local[i].position()).map(|(j, w)| (marks.slot(j), w));
                let g: Vec3 =
                    std::array::from_fn(|d| row.iter().map(|&(s, w)| w * field[s][d]).sum());
                if g.iter().all(|x| x.is_finite()) {
                    Ok(g)
                } else {
                    Err("nonfinite distributed PM force".into())
                }
            })
        });
        Ok((joined(l, values.and_then(|v| v))?, marks.count))
    }
}

/// Adds entries of the same node in a small box around all of them, and puts the sums
/// in the order of the nodes. Leaves entries alone that need a large box.
fn collect(n: usize, entries: &mut Vec<Entry>, patch: &mut Vec<f64>) -> bool {
    let split = |j: usize| [j / (n * n), j / n % n, j % n];
    let (mut low, mut high) = ([usize::MAX; 3], [0; 3]);
    for &(j, _) in entries.iter() {
        for ((low, high), x) in low.iter_mut().zip(&mut high).zip(split(j)) {
            *low = x.min(*low);
            *high = x.max(*high);
        }
    }
    if entries.is_empty() {
        return true;
    }
    let size: [usize; 3] = std::array::from_fn(|k| high[k] - low[k] + 1);
    let whole = size.iter().product::<usize>();
    if whole > 4 * entries.len() {
        return false;
    }
    patch.clear();
    patch.resize(whole, 0.);
    for &(j, m) in entries.iter() {
        let [z, y, x] = split(j);
        patch[((z - low[0]) * size[1] + y - low[1]) * size[2] + x - low[2]] += m;
    }
    entries.clear();
    for (row, line) in patch.chunks_exact(size[2]).enumerate() {
        let (z, y) = (low[0] + row / size[1], low[1] + row % size[1]);
        let first = (z * n + y) * n + low[2];
        let nodes = line.iter().enumerate().filter(|(_, m)| **m != 0.);
        entries.extend(nodes.map(|(x, &m)| (first + x, m)));
    }
    true
}

impl Patches {
    /// Merge equal nodes and write runs within one mesh row.
    fn add(&mut self, cut: &Cut, n: usize, entries: &[Entry]) {
        let mut row: Vec<f64> = Vec::with_capacity(n);
        let (mut first, mut last) = (usize::MAX, usize::MAX);
        let mut write = |first: usize, row: &mut Vec<f64>| {
            if row.is_empty() {
                return;
            }
            let area = n * n;
            let (owner, plane) = cut.address[first / area];
            let out = &mut self.out[owner];
            put(
                out,
                ((plane * area + first % area) * RUN + row.len()) as u64,
            );
            for &m in row.iter() {
                put(out, m.to_bits());
            }
            row.clear();
        };
        for &(j, m) in entries {
            if j == last {
                if let Some(x) = row.last_mut() {
                    *x += m;
                }
                continue;
            }
            if last == usize::MAX || j != last + 1 || j % n == 0 {
                write(first, &mut row);
                first = j;
            }
            row.push(m);
            last = j;
        }
        write(first, &mut row);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn collected_entries_equal_sorted_ones() {
        let n = 16;
        let entries: Vec<Entry> = (0..200)
            .map(|i| {
                let [z, y, x] = [3 + i % 4, 7 + i * i % 3, 9 + i * 7 % 6];
                ((z * n + y) * n + x, 0.1 + (i as f64).sin().abs())
            })
            .collect();
        let mut found = entries.clone();
        assert!(collect(n, &mut found, &mut Vec::new()));
        let mut sorted = entries;
        sorted.sort_by_key(|&(j, _)| j);
        let mut sums: Vec<Entry> = Vec::new();
        for (j, m) in sorted {
            match sums.last_mut() {
                Some((last, sum)) if *last == j => *sum += m,
                _ => sums.push((j, m)),
            }
        }
        assert_eq!(found, sums);
        assert!(!collect(n, &mut vec![(0, 1.), (4095, 1.)], &mut Vec::new()));
    }

    #[test]
    fn needed_nodes_have_consecutive_slots_and_exact_runs() {
        let set = [0usize, 1, 2, 63, 64, 65, 190, 191, 192, 255];
        let mut words = vec![0u64; 4];
        for j in set {
            words[j / 64] |= 1 << (j % 64);
        }
        let before = (0..4)
            .map(|i| words[..i].iter().map(|w: &u64| w.count_ones()).sum())
            .collect();
        let needed = Needed {
            words,
            before,
            count: set.len(),
        };
        for (i, j) in set.into_iter().enumerate() {
            assert_eq!(needed.slot(j), i);
        }
        assert_eq!(needed.runs(0..256), [(0, 3), (63, 3), (190, 3), (255, 1)]);
        assert_eq!(needed.runs(1..64), [(1, 2), (63, 1)]);
        assert!(needed.runs(66..190).is_empty());
    }
}
