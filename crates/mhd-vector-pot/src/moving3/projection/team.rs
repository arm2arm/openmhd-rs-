//! One projection solve with the lattice preconditioner, shared by peers.
//!
//! Each process holds at least the rows and columns of its own cells
//! ([`divided`]). The solve splits the cells into whole lattice planes.
//! The default path accepts and returns complete fields. [`owned`] accepts
//! and returns only the local plane cut. Without peers one rank owns all planes.
//!
//! Results do not depend on the number of processes or threads. Rows are
//! grouped in blocks that never cross a plane, block sums are added in block
//! order, and each Fourier line is transformed alone.
//!
//! The directions use the product in single precision ([`light`]). The
//! accepted residual comes from the complete product.
use super::*;
use light::{Light, Single, Triple};
use one_pass::{Block, Private, block_rows};
use parallel::peers::{self, Peers};
use parallel::profile::{active, capacity, metric, stage};
use std::ops::Range;
use std::sync::{Mutex, OnceLock};

mod owned;
mod split;
use owned::Compact;
pub(in crate::moving3) use owned::OwnedStage;

#[derive(Clone, Copy, PartialEq, Eq)]
enum Schedule {
    Reference,
    Split,
    Overlap,
    Owned,
}

impl Schedule {
    fn selected() -> Self {
        // One executable per comparison. Never switch collective protocols
        // from a process-local runtime environment variable.
        match option_env!("OPENMHD_PROJECTION_ROWS") {
            None | Some("reference") => Self::Reference,
            Some("split") => Self::Split,
            Some("overlap") => Self::Overlap,
            Some(_) => panic!("unknown OPENMHD_PROJECTION_ROWS build setting"),
        }
    }

    fn split(self) -> bool {
        matches!(self, Self::Split | Self::Overlap)
    }
}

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

/// Validate the complete, increasing subscription list of every remote
/// block before it can determine a receive length or a merge slot.
fn subscriptions(mut message: &[f64], blocks: &mut [Vec<u32>], own: &Range<usize>) -> Option<()> {
    for block in blocks {
        let (&length, tail) = message.split_first()?;
        let n = length as usize;
        if length != n as f64 || n > own.len() {
            return None;
        }
        let (part, tail) = tail.split_at_checked(n)?;
        if !part.is_sorted_by(|a, b| a < b)
            || !part
                .iter()
                .all(|&x| x == f64::from(x as u32) && own.contains(&(x as usize)))
        {
            return None;
        }
        *block = part.iter().map(|&x| x as u32).collect();
        message = tail;
    }
    message.is_empty().then_some(())
}

struct Workspace<T> {
    /// Global ordinal layout in the reference, owned plus ghosts in the owner solve.
    x: Vec<T>,
    private: Vec<Private<T>>,
    curls: Vec<Vec<T>>,
}

impl<T: Triple> Workspace<T> {
    fn new(cells: usize, blocks: &[Block], schedule: Schedule) -> Mutex<Self> {
        Mutex::new(Self {
            x: vec![T::default(); cells],
            private: blocks
                .iter()
                .map(|b| {
                    if schedule.split() {
                        b.sums_only()
                    } else {
                        b.private()
                    }
                })
                .collect(),
            curls: if schedule.split() {
                blocks
                    .iter()
                    .map(|b| vec![T::default(); b.rows().len()])
                    .collect()
            } else {
                Vec::new()
            },
        })
    }
}

/// The owned blocks in single precision.
struct LightBlocks {
    unit: f64,
    blocks: Vec<Light>,
    workspace: Mutex<Workspace<Single>>,
}

impl LightBlocks {
    /// `None` if the diagonal is out of range, for every process alike.
    fn new(
        screen: &ScreenedCurl,
        blocks: &[Block],
        length: usize,
        schedule: Schedule,
    ) -> Option<Self> {
        let unit = Light::unit(screen)?;
        Some(Self {
            unit,
            blocks: parallel::map_indexed(blocks.len(), NonZeroUsize::MIN, |k| {
                Light::new(&blocks[k], &screen.volumes, unit)
            }),
            workspace: Workspace::new(length, blocks, schedule),
        })
    }
}

pub(super) struct Share {
    schedule: Schedule,
    plans: Vec<divided::Rows>,
    compact: Option<Compact>,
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
    workspace: Mutex<Workspace<Vec3>>,
    light: Option<LightBlocks>,
    lattice: Option<lattice::Lattice>,
}

impl Share {
    fn new(screen: &ScreenedCurl, peers: Option<&dyn Peers>, schedule: Schedule) -> Option<Self> {
        let _setup = stage("projection_setup");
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
            let valid = peers::exchange_sized(peers?, sent).is_ok_and(|found| {
                found.len() == size
                    && found.iter().enumerate().all(|(r, message)| {
                        if r == rank {
                            return message.is_empty();
                        }
                        subscriptions(message, &mut lists[owner_blocks(r)], &own).is_some()
                    })
            });
            // No rank starts the lattice exchange after a rejected plan.
            let accepted = match schedule {
                Schedule::Reference => valid,
                _ => peers::agree(valid),
            };
            if !accepted {
                return None;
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
        let (exports, imports, foreign) = (
            exports.collect::<Vec<_>>(),
            imports.collect::<Vec<_>>(),
            foreign.collect(),
        );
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
        let compact = (schedule == Schedule::Owned)
            .then(|| Compact::new(screen, own.clone(), &cells, &imports));
        let length = compact.as_ref().map_or(count, |c| c.forward.len());
        let blocks = parallel::map_indexed(mine.len(), NonZeroUsize::MIN, |k| {
            let b = mine.start + k;
            let mut block = Block::new(&screen.rows, bounds[b].clone(), lists[b].clone());
            if let Some(c) = &compact {
                block.remap(|i| c.forward.slot(i));
            }
            block
        });
        let plans = if schedule.split() {
            parallel::map_indexed(blocks.len(), NonZeroUsize::MIN, |b| {
                screen.row_plan(blocks[b].rows(), &own)
            })
        } else {
            Vec::new()
        };
        if active() {
            let _inventory = stage("inventory");
            metric("projection_owned", own.len());
            metric("local.imports", imports.iter().map(capacity).sum());
            metric("local.exports", exports.iter().map(capacity).sum());
            if schedule.split() {
                metric(
                    "projection_interior",
                    plans.iter().map(|plan| plan.interior.len()).sum(),
                );
                metric(
                    "projection_boundary",
                    plans.iter().map(|plan| plan.boundary.len()).sum(),
                );
                metric(
                    "local.row_plans",
                    plans
                        .iter()
                        .map(|plan| capacity(&plan.interior) + capacity(&plan.boundary))
                        .sum(),
                );
            }
            metric("projection_ghosts", imports.iter().map(Vec::len).sum());
            metric(
                "nonzeros",
                screen.rows[own.clone()].iter().map(Vec::len).sum(),
            );
            metric("full.row_headers", size_of_val(&*screen.rows));
            metric("full.column_headers", size_of_val(&*screen.transpose));
            metric("matrix.rows", screen.rows.iter().map(capacity).sum());
            metric(
                "matrix.columns",
                screen.transpose.iter().map(capacity).sum(),
            );
            metric("full.diagonal", capacity(&screen.diagonal));
            metric("full.volumes", capacity(&screen.volumes));
            metric(
                "full.scales",
                screen.screen_scales.as_ref().map_or(0, capacity),
            );
            metric("local.merge", capacity(&merge));
            metric("local.merge_ends", capacity(&merge_ends));
            metric(
                "local.block_entries",
                blocks
                    .iter()
                    .map(|b| b.slots().len() * (size_of::<u32>() + size_of::<Vec3>()))
                    .sum(),
            );
        }
        Some(Self {
            schedule,
            plans,
            rank,
            size,
            owned: own.collect(),
            compact,
            workspace: Workspace::new(length, &blocks, schedule),
            light: LightBlocks::new(screen, &blocks, length, schedule),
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
        Self::with_schedule(screen, Schedule::selected())
    }

    fn with_schedule(screen: &'a ScreenedCurl, schedule: Schedule) -> Option<Self> {
        if screen.restricted.is_some() || screen.pending.is_some() || screen.periodic.is_some() {
            return None;
        }
        let peers = peers::current().filter(|p| p.size() > 1);
        let (rank, size) = peers.as_ref().map_or((0, 1), |p| (p.rank(), p.size()));
        let own = || own_cells(screen.rows.len(), screen.method, rank, size);
        if screen.divided.is_some() && screen.divided != own() {
            return None; // Another team divided this matrix.
        }
        let build = || Share::new(screen, peers.as_deref(), schedule).map(Arc::new);
        // A new trial can reuse the same screen. Do not retain experimental
        // subscriptions across calls, even if the plane cut still matches.
        let share = if schedule != Schedule::Reference {
            build()?
        } else {
            let kept = Arc::clone(screen.team.get_or_init(build).as_ref()?);
            if (kept.rank, kept.size) == (rank, size) {
                kept
            } else {
                build()?
            }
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
            Ok((self.gather(&part, true)?, report))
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
            Ok((
                [self.gather(&parts[0], true)?, self.gather(&parts[1], true)?],
                report,
            ))
        })
    }

    /// Add the screen to the column sums of the own cell `k`.
    fn screened(&self, p: &[Vec3], k: usize, sum: Vec3) -> Vec3 {
        let cell = self.share.cells[self.share.rank].start + k;
        self.screen.screened_value(p[k], cell, sum)
    }

    /// Cᵀ V C for the own cells. `start` gives the input of an own cell, `run`
    /// the part of one block, and `finish` the output from the column sums.
    fn normal<T: split::Product>(
        &self,
        workspace: &Mutex<Workspace<T>>,
        kernel: &'static str,
        start: impl Fn(usize) -> T + Sync + Send,
        run: impl Fn(usize, &[T], &mut Private<T>) + Sync + Send,
        finish: impl Fn(usize, Vec3) -> Vec3 + Sync + Send,
        out: &mut [Vec3],
    ) -> Result<()> {
        let _product = stage("operator_product");
        let share = &*self.share;
        let own = share.cells[share.rank].clone();
        // Every product overwrites the current values, also after a panic.
        let mut guard = workspace.lock().unwrap_or_else(|e| e.into_inner());
        let Workspace { x, private, curls } = &mut *guard;
        let base = if share.compact.is_some() {
            0
        } else {
            own.start
        };
        parallel::fill_indexed(&mut x[base..base + own.len()], VECTOR_GRAIN, start);
        metric(
            if share.compact.is_some() {
                if kernel == "halo" {
                    "local.product_double"
                } else {
                    "local.product_single"
                }
            } else if kernel == "halo" {
                "full.product_double"
            } else {
                "full.product_single"
            },
            capacity(x),
        );
        if active() && share.schedule.split() {
            metric(
                if kernel == "halo" {
                    "local.curls_double"
                } else {
                    "local.curls_single"
                },
                curls.iter().map(capacity).sum(),
            );
        }
        if share.size > 1 {
            let _packing = stage("halo_pack");
            let sent = parallel::map_indexed(share.size, NonZeroUsize::MIN, |r| {
                T::write(
                    share.exports[r]
                        .iter()
                        .map(|&j| x[base + (j as usize - own.start)]),
                )
            });
            let counts: Vec<_> = share.imports.iter().map(|l| T::words(l.len())).collect();
            // Both split builds pay the same posting handoff. Only the
            // location of the independent pass changes.
            let found = if share.schedule.split() {
                let peers = self.peers.as_deref().expect("multi-rank team");
                peers::timed(Some(peers), kernel, || {
                    peers.exchange_during(sent, &counts, &mut || {
                        if share.schedule == Schedule::Overlap {
                            self.curls(x, curls, true);
                        }
                    })
                })?
            } else {
                self.swap(kernel, sent, &counts)?
            };
            let _unpack = stage("halo_unpack");
            if let Some(c) = &share.compact {
                c.forward.unpack(&mut x[own.len()..], &found);
            } else {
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
                    for (at, &j) in share.imports[*r].iter().enumerate() {
                        part[j as usize - share.cells[*r].start] = T::read(&found[*r], at);
                    }
                });
            }
        }
        let x: &[T] = x;
        if share.schedule.split() {
            if share.schedule == Schedule::Split || share.size == 1 {
                let _local = stage("interior_curl");
                self.curls(x, curls, true);
            }
            {
                let _remote = stage("boundary_curl");
                self.curls(x, curls, false);
            }
            let _scatter = stage("block_transpose");
            self.transpose(curls, private);
        } else {
            parallel::update_indexed(private, NonZeroUsize::MIN, |k, part| run(k, x, part));
        }
        let private: &[Private<T>] = private;
        let returned = if share.size > 1 {
            let _packing = stage("partial_pack");
            let sent = parallel::map_indexed(share.size, NonZeroUsize::MIN, |r| {
                let list = &share.foreign[r];
                let mut sums = Vec::with_capacity(list.iter().map(|(_, s)| s.len()).sum());
                for (k, slots) in list {
                    sums.extend_from_slice(private[*k].sums(slots.clone()));
                }
                T::write(sums.into_iter())
            });
            let counts: Vec<_> = share.returned.iter().map(|&n| T::words(n)).collect();
            let label = match (active(), kernel) {
                (false, _) => kernel,
                (true, "halo") => "partial_columns",
                _ => "light_partial_columns",
            };
            self.swap(label, sent, &counts)?
        } else {
            Vec::new()
        };
        let _merge = stage("partial_merge");
        parallel::fill_indexed(out, CELL_GRAIN, |k| {
            let begin = k.checked_sub(1).map_or(0, |i| share.merge_ends[i]);
            let parts = &share.merge[begin..share.merge_ends[k]];
            let sum = parts.iter().fold([0.; 3], |sum, &(source, place)| {
                let (source, place) = (source as usize, place as usize);
                let value = match source.checked_sub(share.size) {
                    Some(block) => private[block].sum(place),
                    None => T::read(&returned[source], place),
                };
                add(sum, value.wide())
            });
            finish(k, sum)
        });
        Ok(())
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
    fn collect(&self, own: Vec<f64>, counts: &[usize], label: &'static str) -> Result<Vec<f64>> {
        let Some(peers) = &self.peers else {
            return Ok(own);
        };
        let mut expected = counts.to_vec();
        expected[self.share.rank] = 0;
        Ok(peers::timed(Some(&**peers), "sums", || {
            let _context = (label != "sums").then(|| stage(label));
            peers.gather(own, &expected)
        })?)
    }

    fn gather(&self, part: &[Vec3], correction: bool) -> Result<Vec<Vec3>> {
        let counts: Vec<_> = self.share.cells.iter().map(|c| 3 * c.len()).collect();
        let _gather = stage(if correction {
            "correction_copy"
        } else {
            "factor_copy"
        });
        let all = self.collect(
            part.as_flattened().to_vec(),
            &counts,
            if correction {
                "correction_gather"
            } else {
                "vector_gather"
            },
        )?;
        metric("tmp.full.gather_vector", capacity(&all));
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
    fn strict_residual(&self) -> bool {
        self.share.schedule != Schedule::Reference || self.screen.require_true_residual
    }
    fn owners(&self) -> Option<&[usize]> {
        Some(&self.share.owned)
    }
    fn product(&self, a: &[Vec3], b: &[Vec3]) -> Result<f64> {
        Ok(self.products([(a, b)])?[0])
    }
    fn products<const N: usize>(&self, pairs: [(&[Vec3], &[Vec3]); N]) -> Result<[f64; N]> {
        let _reduction = stage("scalar_products");
        let blocks = &self.share.blocks;
        let base = self.share.cells[self.share.rank].start;
        let own = parallel::map_indexed(blocks.len(), PRODUCT_GRAIN, |k| {
            let rows = blocks[k].rows();
            let rows = rows.start - base..rows.end - base;
            pairs.map(|(a, b)| inner(&a[rows.clone()], &b[rows.clone()]))
        });
        let counts: Vec<_> = self.share.block_counts.iter().map(|n| N * n).collect();
        let sums = self.collect(own.into_flattened(), &counts, "sums")?;
        let totals = std::array::from_fn(|k| sums.iter().skip(k).step_by(N).sum());
        #[cfg(test)]
        parity::observe(&totals);
        Ok(totals)
    }
    fn direct(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        let _direct = stage("operator_direct");
        if let Some(c) = &self.share.compact {
            return self.sparse_action(x, &c.forward, &self.share.exports, false);
        }
        let (all, ids) = (self.gather(x, false)?, &self.share.owned);
        Ok(parallel::map_indexed(ids.len(), CELL_GRAIN, |k| {
            self.screen.curl_row(&all, ids[k])
        }))
    }
    fn adjoint(&self, x: &[Vec3]) -> Result<Vec<Vec3>> {
        let _adjoint = stage("operator_adjoint");
        let ids = &self.share.owned;
        let weighted = parallel::map_indexed(ids.len(), CELL_GRAIN, |k| {
            x[k].map(|b| self.screen.volumes[ids[k]] * b)
        });
        if let Some(c) = &self.share.compact {
            return self.sparse_action(&weighted, &c.adjoint, &c.adjoint_exports, true);
        }
        let all = self.gather(&weighted, false)?;
        Ok(parallel::map_indexed(ids.len(), CELL_GRAIN, |k| {
            self.screen.dual_column(&all, ids[k])
        }))
    }
    fn apply_normal(&self, p: &[Vec3], _: &mut [Vec3], out: &mut [Vec3]) -> Result<()> {
        let (share, volumes) = (&*self.share, &self.screen.volumes);
        let run = |k: usize, x: &[Vec3], private: &mut _| {
            share.blocks[k].apply(x, volumes, private);
        };
        self.normal(
            &share.workspace,
            "halo",
            |k| p[k],
            run,
            |k, sum| self.screened(p, k, sum),
            out,
        )
    }
    fn apply_light(&self, p: &[Vec3], size: f64, out: &mut [Vec3]) -> Result<bool> {
        let share = &*self.share;
        let Some(light) = &share.light else {
            return Ok(false);
        };
        let Some((scale, back)) = light::scales(size, light.unit) else {
            return Ok(false);
        };
        let run = |k: usize, x: &[Single], private: &mut _| {
            light.blocks[k].apply(&share.blocks[k], x, private);
        };
        let start = |k: usize| light::narrow(p[k], scale);
        self.normal(
            &light.workspace,
            "light halo",
            start,
            run,
            |k, sum| self.screened(p, k, sum.map(|v| back * v)),
            out,
        )?;
        Ok(true)
    }
    fn check(&self, valid: bool) -> Result<bool> {
        let all = self.collect(
            vec![f64::from(u8::from(valid))],
            &vec![1; self.share.size],
            "projection_check",
        )?;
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
mod parity;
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
    fn single_precision_rounds_the_product_and_not_the_result() {
        let op = lattice::tests::displaced(6);
        let method = InductionCorrection3::MeshScaledResidualLattice;
        let screen = ScreenedCurl::new(&op, method).unwrap();
        let n = screen.rows.len();
        let x: Vec<Vec3> = (0..n)
            .map(|i| std::array::from_fn(|k| 1e-30 * ((3 * i + k) as f64).cos()))
            .collect();
        let size = inner(&x, &x).sqrt();
        let (mut light, mut exact) = (vec![[0.; 3]; n], vec![[0.; 3]; n]);
        let team = Team::new(&screen).unwrap();
        assert!(team.apply_light(&x, size, &mut light).unwrap());
        team.apply_normal(&x, &mut [], &mut exact).unwrap();
        let norm = inner(&exact, &exact).sqrt();
        for v in light.iter_mut().zip(&exact) {
            *v.0 = sub(*v.0, *v.1);
        }
        let error = inner(&light, &light).sqrt() / norm;
        assert!(error > 1e-9 && error < 1e-6, "{error}");
        assert!(!team.apply_light(&x, 0., &mut light).unwrap());

        let defect: Vec<Vec3> = (0..n)
            .map(|i| std::array::from_fn(|k| ((5 * i + 2 * k) as f64).sin()))
            .collect();
        let (_, report) = screen.correction(&defect, 1.).unwrap();
        assert!(report.true_residual <= SOLVE_TOLERANCE, "{report:?}");
    }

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
