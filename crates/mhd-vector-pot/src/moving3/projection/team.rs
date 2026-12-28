//! One projection solve with the lattice preconditioner, shared by peers.
//!
//! Every process holds the same right-hand side, and the complete matrix or
//! at least the rows and columns of its own cells ([`divided`]). The solve
//! splits the cells into whole lattice planes, one contiguous range per
//! process, and returns the complete increment everywhere. Without peers the
//! same code owns all planes.
//!
//! Results do not depend on the number of processes or threads. Rows are
//! grouped in blocks that never cross a plane, block sums are added in block
//! order, and each Fourier line is transformed alone.
use super::*;
use one_pass::{Block, Private, block_rows};
use parallel::peers::{self, Peers};
use std::ops::Range;
use std::sync::{Mutex, OnceLock};

/// Built by the first solve and shared by all solves with these rows. `None`
/// inside means that the cells are no cube.
pub(super) type Cached = Arc<OnceLock<Option<Arc<Share>>>>;

/// Planes of one process.
pub(super) fn planes(side: usize, size: usize, rank: usize) -> Range<usize> {
    rank * side / size..(rank + 1) * side / size
}

/// Cells along one axis if `count` cells form a cube.
fn cube(count: usize) -> Option<usize> {
    let side = (count as f64).cbrt().round() as usize;
    (side > 0 && side.checked_pow(3)? == count && u32::try_from(count).is_ok()).then_some(side)
}

/// The cells of one process if the shared solve applies to `method`.
pub(super) fn own_cells(
    count: usize,
    method: InductionCorrection3,
    rank: usize,
    size: usize,
) -> Option<Range<usize>> {
    let side = cube(count).filter(|_| method == InductionCorrection3::MeshScaledResidualLattice)?;
    let own = planes(side, size, rank);
    Some(own.start * side * side..own.end * side * side)
}

/// Whether every process solves for the cells of its [`peers::range`].
pub(in super::super) fn follows_ranges(
    count: usize,
    method: InductionCorrection3,
    size: usize,
) -> bool {
    (0..size).all(|rank| {
        own_cells(count, method, rank, size)
            .is_none_or(|own| own == peers::range(rank, size, count))
    })
}

/// Rows of the blocks of all planes in ascending order.
fn block_bounds(side: usize) -> Vec<Range<usize>> {
    let plane = side * side;
    let parts = plane.div_ceil(block_rows(side.pow(3)));
    let cut = |k: usize| k / parts * plane + k % parts * plane / parts;
    (0..side * parts).map(|k| cut(k)..cut(k + 1)).collect()
}

/// Part of a sorted list with values inside `range`.
fn within(list: &[u32], range: &Range<usize>) -> Range<usize> {
    let at = |v: usize| list.partition_point(|&j| (j as usize) < v);
    at(range.start)..at(range.end)
}

#[derive(Default)]
struct Workspace {
    /// All cells. Only owned and imported entries are current.
    x: Vec<Vec3>,
    private: Vec<Private>,
}

pub(super) struct Share {
    rank: usize,
    size: usize,
    cells: Vec<Range<usize>>,
    owned: Vec<usize>,
    /// Owned blocks, and the number of blocks of each process.
    blocks: Vec<Block>,
    block_counts: Vec<usize>,
    /// Owned cells read by each peer, and foreign cells read here.
    exports: Vec<Vec<u32>>,
    imports: Vec<Vec<u32>>,
    /// Slots of each owned block that hold columns of each peer.
    foreign: Vec<Vec<(usize, Range<usize>)>>,
    /// Number of partial column sums expected from each peer.
    returned: Vec<usize>,
    /// Parts of each owned column in block order: a peer and a position in
    /// its message, or `size` plus an owned block and a slot.
    merge: Vec<(u32, u32)>,
    merge_ends: Vec<usize>,
    workspace: Mutex<Workspace>,
    lattice: Option<lattice::Lattice>,
}

impl Share {
    fn new(screen: &ScreenedCurl, peers: Option<&dyn Peers>) -> Option<Self> {
        let (rank, size) = peers.map_or((0, 1), |p| (p.rank(), p.size()));
        let count = screen.rows.len();
        let side = cube(count)?;
        let plane = side * side;
        let cells: Vec<_> = (0..size)
            .map(|r| planes(side, size, r))
            .map(|p| p.start * plane..p.end * plane)
            .collect();
        let own = cells[rank].clone();
        let bounds = block_bounds(side);
        let mut lists = parallel::map_indexed(bounds.len(), NonZeroUsize::MIN, |b| {
            one_pass::columns(&screen.rows[bounds[b].clone()])
        });
        let per_plane = bounds.len() / side;
        let owner_blocks = |r: usize| {
            let p = planes(side, size, r);
            p.start * per_plane..p.end * per_plane
        };
        if screen.divided.is_some() {
            // Foreign rows are empty here. Their owners send the columns that
            // lie in the own cells, the only ones used below.
            let send = |r: usize| -> Vec<f64> {
                let blocks = owner_blocks(rank).filter(|_| r != rank);
                let part = |b: usize| &lists[b][within(&lists[b], &cells[r])];
                blocks
                    .flat_map(|b| {
                        let part = part(b);
                        let length = std::iter::once(part.len() as f64);
                        length.chain(part.iter().map(|&j| f64::from(j)))
                    })
                    .collect()
            };
            let sent = parallel::map_indexed(size, NonZeroUsize::MIN, send);
            let found = peers::exchange_sized(peers?, sent).ok()?;
            for (r, message) in found.iter().enumerate().filter(|&(r, _)| r != rank) {
                let mut rest = message.as_slice();
                for b in owner_blocks(r) {
                    let (length, tail) = rest.split_first()?;
                    let (part, tail) = tail.split_at_checked(*length as usize)?;
                    lists[b] = part.iter().map(|&j| j as u32).collect();
                    rest = tail;
                }
            }
        }
        let union = |blocks: Range<usize>, wanted: &Range<usize>| -> Vec<u32> {
            let mut seen = vec![false; wanted.len()];
            for list in &lists[blocks] {
                for &j in &list[within(list, wanted)] {
                    seen[j as usize - wanted.start] = true;
                }
            }
            let hit = |(k, s): (usize, bool)| s.then_some((wanted.start + k) as u32);
            seen.into_iter().enumerate().filter_map(hit).collect()
        };
        let mine = owner_blocks(rank);
        let peer = |r: usize| r != rank;
        let exports = (0..size).map(|r| match peer(r) {
            true => union(owner_blocks(r), &own),
            false => Vec::new(),
        });
        let imports = (0..size).map(|r| match peer(r) {
            true => union(mine.clone(), &cells[r]),
            false => Vec::new(),
        });
        let foreign = (0..size).map(|r| {
            let owned = mine.clone().enumerate().filter(|_| peer(r));
            let slots = owned.map(|(k, b)| (k, within(&lists[b], &cells[r])));
            slots.filter(|(_, s)| !s.is_empty()).collect()
        });
        let (exports, imports, foreign) = (exports.collect(), imports.collect(), foreign.collect());
        let mut parts = vec![Vec::new(); own.len()];
        let mut returned = vec![0; size];
        for (r, returned) in returned.iter_mut().enumerate() {
            for b in owner_blocks(r) {
                for slot in within(&lists[b], &own) {
                    let place = if peer(r) {
                        *returned += 1;
                        (r, *returned - 1)
                    } else {
                        (size + b - mine.start, slot)
                    };
                    let column = lists[b][slot] as usize - own.start;
                    parts[column].push((place.0 as u32, place.1 as u32));
                }
            }
        }
        let mut merge = Vec::with_capacity(parts.iter().map(Vec::len).sum());
        let mut merge_ends = Vec::with_capacity(own.len());
        for list in parts {
            merge.extend(list);
            merge_ends.push(merge.len());
        }
        let blocks = parallel::map_indexed(mine.len(), NonZeroUsize::MIN, |k| {
            let b = mine.start + k;
            Block::new(&screen.rows, bounds[b].clone(), lists[b].clone())
        });
        Some(Self {
            rank,
            size,
            owned: own.collect(),
            workspace: Mutex::new(Workspace {
                x: vec![[0.; 3]; count],
                private: blocks.iter().map(Block::private).collect(),
            }),
            blocks,
            block_counts: (0..size).map(|r| owner_blocks(r).len()).collect(),
            exports,
            imports,
            foreign,
            returned,
            merge,
            merge_ends,
            cells,
            lattice: lattice::Lattice::new(screen, peers),
        })
    }

    #[cfg(test)]
    pub(super) fn has_lattice(&self) -> bool {
        self.lattice.is_some()
    }
}

/// One process of the team that solves with `screen`.
pub(super) struct Team<'a> {
    screen: &'a ScreenedCurl,
    share: Arc<Share>,
    peers: Option<Arc<dyn Peers>>,
}

impl<'a> Team<'a> {
    /// `None` if this operator has no cubic lattice of cells, holds only a
    /// part of the matrix or has the direct Fourier solve.
    pub(super) fn new(screen: &'a ScreenedCurl) -> Option<Self> {
        if screen.restricted.is_some() || screen.pending.is_some() || screen.periodic.is_some() {
            return None;
        }
        let peers = peers::current().filter(|p| p.size() > 1);
        let (rank, size) = peers.as_ref().map_or((0, 1), |p| (p.rank(), p.size()));
        let own = || own_cells(screen.rows.len(), screen.method, rank, size);
        if screen.divided.is_some() && screen.divided != own() {
            return None; // Another team divided this matrix.
        }
        let build = || Share::new(screen, peers.as_deref()).map(Arc::new);
        let kept = Arc::clone(screen.team.get_or_init(build).as_ref()?);
        let share = if (kept.rank, kept.size) == (rank, size) {
            kept
        } else {
            build()?
        };
        Some(Self {
            screen,
            share,
            peers,
        })
    }

    #[cfg(test)]
    pub(super) fn share(&self) -> &Share {
        &self.share
    }

    /// Solve for the complete defect and return the complete increment.
    pub(super) fn complete_correction(
        &self,
        defect: &[Vec3],
        interval: f64,
    ) -> Result<(Vec<Vec3>, SolveReport)> {
        let own = self.share.cells[self.share.rank].clone();
        peers::timed(self.peers.as_deref(), "solve", || {
            let (part, report) = self.correction(&defect[own], interval)?;
            Ok((self.gather(&part)?, report))
        })
    }

    /// As [`Self::complete_correction`] for the two parts, from earlier ones.
    pub(super) fn complete_parts(
        &self,
        defect: &[Vec3],
        interval: f64,
        earlier: &Earlier,
    ) -> Result<(Parts, SolveReport)> {
        let own = self.share.cells[self.share.rank].clone();
        peers::timed(self.peers.as_deref(), "solve", || {
            let (parts, report) =
                self.parts(&defect[own.clone()], interval, Some((earlier, own)))?;
            Ok(([self.gather(&parts[0])?, self.gather(&parts[1])?], report))
        })
    }

    fn swap(
        &self,
        kernel: &'static str,
        out: Vec<Vec<f64>>,
        counts: &[usize],
    ) -> Result<Vec<Vec<f64>>> {
        match &self.peers {
            Some(peers) => Ok(peers::timed(Some(&**peers), kernel, || {
                peers.exchange(out, counts)
            })?),
            None => Ok(out),
        }
    }

    /// Values of all processes in the order of their ranks.
    fn collect(&self, own: Vec<f64>, counts: &[usize]) -> Result<Vec<f64>> {
        let Some(peers) = &self.peers else {
            return Ok(own);
        };
        let mut expected = counts.to_vec();
        expected[self.share.rank] = 0;
        Ok(peers::timed(Some(&**peers), "sums", || {
            peers.gather(own, &expected)
        })?)
    }

    fn gather(&self, part: &[Vec3]) -> Result<Vec<Vec3>> {
        let counts: Vec<_> = self.share.cells.iter().map(|c| 3 * c.len()).collect();
        let all = self.collect(part.as_flattened().to_vec(), &counts)?;
        Ok(all
            .as_chunks::<3>()
            .0
            .iter()
            .map(|v| [v[0], v[1], v[2]])
            .collect())
    }
}

impl Normal for Team<'_> {
    fn screen(&self) -> &ScreenedCurl {
        self.screen
    }
    fn owners(&self) -> Option<&[usize]> {
        Some(&self.share.owned)
    }
    fn product(&self, a: &[Vec3], b: &[Vec3]) -> Result<f64> {
        Ok(self.products([(a, b)])?[0])
    }
    fn products<const N: usize>(&self, pairs: [(&[Vec3], &[Vec3]); N]) -> Result<[f64; N]> {
        let blocks = &self.share.blocks;
        let base = self.share.cells[self.share.rank].start;
        let own = parallel::map_indexed(blocks.len(), PRODUCT_GRAIN, |k| {
            let rows = blocks[k].rows();
            let rows = rows.start - base..rows.end - base;
            pairs.map(|(a, b)| inner(&a[rows.clone()], &b[rows.clone()]))
        });
        let counts: Vec<_> = self.share.block_counts.iter().map(|n| N * n).collect();
        let sums = self.collect(own.into_flattened(), &counts)?;
        Ok(std::array::from_fn(|k| {
            sums.iter().skip(k).step_by(N).sum()
        }))
    }
    fn direct(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        let (all, ids) = (self.gather(x)?, &self.share.owned);
        Ok(parallel::map_indexed(ids.len(), CELL_GRAIN, |k| {
            self.screen.curl_row(&all, ids[k])
        }))
    }
    fn adjoint(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        let ids = &self.share.owned;
        let weighted = parallel::map_indexed(ids.len(), CELL_GRAIN, |k| {
            x[k].map(|b| self.screen.volumes[ids[k]] * b)
        });
        let all = self.gather(&weighted)?;
        Ok(parallel::map_indexed(ids.len(), CELL_GRAIN, |k| {
            self.screen.dual_column(&all, ids[k])
        }))
    }
    fn apply_normal(&self, p: &[Vec3], _: &mut [Vec3], out: &mut [Vec3]) -> Result<()> {
        let share = &*self.share;
        let own = share.cells[share.rank].clone();
        // Every product overwrites the current values, also after a panic.
        let mut guard = share.workspace.lock().unwrap_or_else(|e| e.into_inner());
        let Workspace { x, private } = &mut *guard;
        parallel::fill_indexed(&mut x[own.clone()], VECTOR_GRAIN, |k| p[k]);
        if share.size > 1 {
            let sent = parallel::map_indexed(share.size, NonZeroUsize::MIN, |r| {
                let mut message = Vec::with_capacity(3 * share.exports[r].len());
                for &j in &share.exports[r] {
                    message.extend_from_slice(&x[j as usize]);
                }
                message
            });
            let counts: Vec<_> = share.imports.iter().map(|l| 3 * l.len()).collect();
            let found = self.swap("halo", sent, &counts)?;
            // The cells of the processes follow each other.
            let (mut rest, mut parts) = (&mut x[..], Vec::with_capacity(share.size));
            for (r, cells) in share.cells.iter().enumerate() {
                let (part, more) = rest.split_at_mut(cells.len());
                rest = more;
                if !share.imports[r].is_empty() {
                    parts.push((r, part));
                }
            }
            parallel::update_indexed(&mut parts, NonZeroUsize::MIN, |_, (r, part)| {
                let values = found[*r].as_chunks::<3>().0;
                for (&j, v) in share.imports[*r].iter().zip(values) {
                    part[j as usize - share.cells[*r].start] = *v;
                }
            });
        }
        let x: &[Vec3] = x;
        parallel::update_indexed(private, NonZeroUsize::MIN, |k, part| {
            share.blocks[k].apply(x, &self.screen.volumes, part);
        });
        let private: &[Private] = private;
        let returned = if share.size > 1 {
            let sent = parallel::map_indexed(share.size, NonZeroUsize::MIN, |r| {
                let list = &share.foreign[r];
                let length: usize = list.iter().map(|(_, slots)| slots.len()).sum();
                let mut message = Vec::with_capacity(3 * length);
                for (k, slots) in list {
                    message.extend_from_slice(private[*k].sums(slots.clone()).as_flattened());
                }
                message
            });
            let counts: Vec<_> = share.returned.iter().map(|n| 3 * n).collect();
            self.swap("halo", sent, &counts)?
        } else {
            Vec::new()
        };
        parallel::fill_indexed(out, CELL_GRAIN, |k| {
            let begin = k.checked_sub(1).map_or(0, |i| share.merge_ends[i]);
            let parts = &share.merge[begin..share.merge_ends[k]];
            let sum = parts.iter().fold([0.; 3], |sum, &(source, place)| {
                let (source, place) = (source as usize, place as usize);
                let value = match source.checked_sub(share.size) {
                    Some(block) => private[block].sum(place),
                    None => std::array::from_fn(|c| returned[source][3 * place + c]),
                };
                add(sum, value)
            });
            self.screen.screened(x, own.start + k, sum)
        });
        Ok(())
    }
    fn check(&self, valid: bool) -> Result<bool> {
        let all = self.collect(vec![f64::from(u8::from(valid))], &vec![1; self.share.size])?;
        Ok(all.into_iter().all(|v| v == 1.))
    }
    fn precondition_into(&self, x: &[Vec3], size: f64, output: &mut [Vec3]) -> Result<()> {
        match &self.share.lattice {
            Some(lattice) => {
                let peers = self.peers.as_deref();
                peers::timed(peers, "fourier", || lattice.apply(peers, x, size, output))
            }
            None => {
                self.scale_into(x, output);
                Ok(())
            }
        }
    }
}

/// Blocks of one scalar product per task.
const PRODUCT_GRAIN: NonZeroUsize = NonZeroUsize::new(8).unwrap();

#[cfg(test)]
mod tests {
    use super::*;
    use moving_mesh::parallel::with_threads;

    #[test]
    fn blocks_cover_every_plane_without_crossing_it() {
        for side in [1, 4, 6, 7, 16, 33, 64] {
            let bounds = block_bounds(side);
            let mut next = 0;
            for rows in &bounds {
                assert_eq!(rows.start, next);
                assert!(rows.start / (side * side) == (rows.end - 1) / (side * side));
                assert!(rows.len() <= block_rows(side.pow(3)));
                next = rows.end;
            }
            assert_eq!(next, side.pow(3));
            for size in [1, 3, 5, 80] {
                let mut next = 0;
                for r in 0..size {
                    let p = planes(side, size, r);
                    assert_eq!(p.start, next);
                    next = p.end;
                }
                assert_eq!(next, side);
            }
        }
    }

    #[test]
    fn increments_do_not_depend_on_the_number_of_peers() {
        for (n, sizes) in [(6, vec![2, 5, 6, 8]), (8, vec![2, 3])] {
            let op = lattice::tests::displaced(n);
            let method = InductionCorrection3::MeshScaledResidualLattice;
            let screen = ScreenedCurl::new(&op, method).unwrap();
            let defect = screen.curl(&lattice::tests::values(n.pow(3)));
            let (alone, report) = screen.correction(&defect, 0.25).unwrap();
            assert!(report.iterations > 10 && report.true_residual <= 1e-9);
            let bits = |v: &[Vec3]| -> Vec<_> { v.iter().flatten().map(|a| a.to_bits()).collect() };
            for size in sizes {
                for (x, r) in peers::local::run(size, |rank| {
                    let work = || {
                        let own = ScreenedCurl::new(&op, method).unwrap();
                        own.correction(&defect, 0.25).unwrap()
                    };
                    // The peers of one team may have unequal thread counts.
                    with_threads(1 + rank % 2, work).unwrap()
                }) {
                    assert_eq!(r.iterations, report.iterations);
                    assert_eq!(r.true_residual.to_bits(), report.true_residual.to_bits());
                    assert!(bits(&x) == bits(&alone), "{n} {size}");
                }
            }
        }
    }

    /// One rejected defect stops every peer.
    #[test]
    fn a_nonfinite_defect_is_rejected_by_all_peers() {
        let op = lattice::tests::displaced(6);
        let method = InductionCorrection3::MeshScaledResidualLattice;
        let screen = ScreenedCurl::new(&op, method).unwrap();
        let mut defect = vec![[0.; 3]; 216];
        defect[200][1] = f64::NAN;
        for failed in peers::local::run(3, |_| screen.correction(&defect, 1.).is_err()) {
            assert!(failed);
        }
    }
}
