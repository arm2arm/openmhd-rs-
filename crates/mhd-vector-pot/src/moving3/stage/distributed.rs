//! Replicated metric at a single time. Partition only the face Riemann problems.
//! MPI runs on the invoking thread, after each rank's local Rayon work.
use super::{FaceRateSample, OperatorMesh3, Result, Vec3};
use mhd_io::{Decoder, Encoder};
use moving_mesh::parallel::{
    layout::Exchange,
    partition::{EntityId, Partition, Site},
};
use std::num::NonZeroUsize;

pub(super) type Solution = (
    [f64; 8],
    Vec3,
    FaceRateSample,
    usize,
    Option<(f64, Option<bool>)>,
    bool,
);

pub(super) fn owners(
    mesh: &OperatorMesh3,
    layout: &(impl Exchange + ?Sized),
) -> Result<Vec<usize>> {
    Ok(face_owners(mesh, layout.rank_count(), layout.rank_curve())?.collect())
}

pub(in super::super) fn face_owners(
    mesh: &OperatorMesh3,
    ranks: NonZeroUsize,
    curve: moving_mesh::parallel::partition::Curve,
) -> Result<impl ExactSizeIterator<Item = usize> + Clone + '_> {
    let mut cut = assign(
        mesh.domain(),
        mesh.cell_metrics().map(|c| (c.id.entity(), c.centroid)),
        mesh.face_endpoints().map(|f| (f.left, f.right)),
        ranks,
        curve,
    )?;
    // A replay of this iterator copies only the per-cell ordinal cursors.
    // The operator owns the immutable IDs, seam charts and face order.
    Ok((0..mesh.face_count()).map(move |j| {
        let f = mesh.endpoints_at(j);
        let right = f.right.expect("validated periodic face");
        cut.take(producer(f.left, right, |i| mesh.cell_at(i).id.entity()))
    }))
}

/// Plan the same ordered flux jobs before assembling the reconstruction mesh.
/// Read first moments only. The senders still own the surface tensors.
pub(in super::super) fn moment_owners(
    g: &moving_mesh::three_d::ValidatedGeometry3,
    ranks: NonZeroUsize,
    curve: moving_mesh::parallel::partition::Curve,
) -> Result<Vec<usize>> {
    Ok(moment_assignments(g, ranks, curve)?.collect())
}

/// Stream the verified periodic face order. Local consumers need only
/// their own ordinals, even when a curve boundary splits a cell's faces.
pub(in super::super) fn moment_assignments(
    g: &moving_mesh::three_d::ValidatedGeometry3,
    ranks: NonZeroUsize,
    curve: moving_mesh::parallel::partition::Curve,
) -> Result<impl ExactSizeIterator<Item = usize> + '_> {
    let mut cut = assign(
        g.domain(),
        g.cells().iter().map(|c| {
            (
                c.generator.id.entity(),
                std::array::from_fn(|k| c.generator.position[k] + c.centroid_offset[k]),
            )
        }),
        g.faces()
            .iter()
            .map(|f| (f.left as usize, f.right.map(|r| r as usize))),
        ranks,
        curve,
    )?;
    Ok(g.faces().iter().map(move |f| {
        cut.take(producer(
            f.left as usize,
            f.right.expect("validated periodic face") as usize,
            |i| g.cells()[i].generator.id.entity(),
        ))
    }))
}

fn producer(l: usize, r: usize, id: impl Fn(usize) -> EntityId) -> usize {
    if id(l) <= id(r) { l } else { r }
}

// Discard the temporary site catalogue once the cell offsets are known.
fn assign(
    domain: moving_mesh::three_d::Domain3,
    centers: impl Iterator<Item = (EntityId, Vec3)>,
    faces: impl ExactSizeIterator<Item = (usize, Option<usize>)>,
    ranks: NonZeroUsize,
    curve: moving_mesh::parallel::partition::Curve,
) -> Result<FaceSlots> {
    let sites: Vec<_> = centers
        .map(|(id, centroid)| Site {
            id,
            // The centroid is represented in its generator's chart and
            // can lie across a periodic seam after a drift.
            position: std::array::from_fn(|k| {
                let x = centroid[k];
                let lo = domain.anchor[k];
                let w = domain.width[k];
                if (lo..lo + w).contains(&x) {
                    x
                } else {
                    lo + (x - lo).rem_euclid(w)
                }
            }),
            weight: 1,
        })
        .collect();
    // Use the low ID also across the periodic seam. This fixes ordering,
    // not the rank on which the Riemann problem has to be solved.
    let mut counts = vec![0; sites.len()];
    for (left, right) in faces {
        let right = right.ok_or("distributed MHD requires a periodic mesh")?;
        if left >= sites.len() || right >= sites.len() {
            return Err("invalid moving face endpoints".into());
        }
        counts[producer(left, right, |i| sites[i].id)] += 1;
    }
    // A unit-weight partition with one slot per site gives the exact
    // curve ordinal (with ID tie-break) independently of the MPI size.
    let count = NonZeroUsize::new(sites.len()).ok_or("missing MHD producers")?;
    let order = Partition::with_curve(&sites, domain.anchor, domain.width, count, curve)?;
    let positions = sites
        .iter()
        .map(|s| order.owner(s.id))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    Ok(FaceSlots::new(&positions, &counts, ranks))
}

/// Expand curve-ordered cells into unit face jobs. A rank boundary can
/// bisect a large cell's face list. The local cursor is indexed by cell.
#[derive(Clone)]
struct FaceSlots {
    next: Vec<usize>,
    ranks: NonZeroUsize,
    faces: usize,
}

impl FaceSlots {
    fn new(positions: &[usize], counts: &[usize], ranks: NonZeroUsize) -> Self {
        let mut offsets = vec![0; positions.len()];
        for (&p, &n) in positions.iter().zip(counts) {
            offsets[p] = n;
        }
        let mut faces = 0;
        for offset in &mut offsets {
            let n = *offset;
            *offset = faces;
            faces += n;
        }
        Self {
            next: positions.iter().map(|&p| offsets[p]).collect(),
            ranks,
            faces,
        }
    }

    fn take(&mut self, cell: usize) -> usize {
        let slot = &mut self.next[cell];
        // Both factors fit usize on all supported (<=64-bit) platforms.
        let rank = (*slot as u128 * self.ranks.get() as u128 / self.faces as u128) as usize;
        *slot += 1;
        rank
    }
}

fn encode(j: usize, row: Solution) -> std::result::Result<Vec<u8>, String> {
    let (entry, target, sample, fallback, dual, donor) = row;
    if dual.is_some() || entry[5..] != target {
        return Err("unsupported distributed MHD face state".into());
    }
    let mut w = Encoder::new();
    w.usize(j);
    w.floats(&entry);
    w.floats(&sample.electromotive);
    w.floats(&sample.magnetic);
    w.float(sample.max_speed);
    w.usize(fallback);
    w.boolean(donor);
    Ok(w.finish())
}

fn decode(j: usize, row: &[u8]) -> Result<Solution> {
    let mut r = Decoder::new(row);
    if r.usize()? != j {
        return Err("distributed MHD face index mismatch".into());
    }
    let entry: [f64; 8] = r.floats()?;
    let target = [entry[5], entry[6], entry[7]];
    let sample = FaceRateSample {
        electromotive: r.floats()?,
        magnetic: r.floats()?,
        max_speed: r.float()?,
    };
    let fallback = r.usize()?;
    let donor = r.boolean()?;
    r.finish()?;
    if fallback > 1
        || !sample.max_speed.is_finite()
        || sample.max_speed < 0.
        || !entry
            .iter()
            .chain(&sample.electromotive)
            .chain(&sample.magnetic)
            .all(|x| x.is_finite())
    {
        return Err("invalid distributed MHD face row".into());
    }
    Ok((entry, target, sample, fallback, None, donor))
}

pub(super) fn visit(
    mesh: &OperatorMesh3,
    layout: &dyn Exchange,
    solve: impl Fn(usize) -> Result<Solution> + Sync + Send,
    mut scatter: impl FnMut(usize, Result<Solution>) -> Result<()>,
) -> Result<()> {
    let plan = owners(mesh, layout)?;
    let rows = layout.exchange(&plan, &|j| {
        let row = solve(j).map_err(|e| e.to_string())?;
        encode(j, row)
    })?;
    if rows.len() != plan.len() {
        return Err("incomplete distributed MHD face inventory".into());
    }
    for (j, row) in rows.iter().enumerate() {
        scatter(j, decode(j, row))?;
    }
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;
    fn face_ranks(positions: &[usize], jobs: &[usize], ranks: NonZeroUsize) -> Vec<usize> {
        let mut counts = vec![0; positions.len()];
        for &i in jobs {
            counts[i] += 1;
        }
        let mut slots = FaceSlots::new(positions, &counts, ranks);
        jobs.iter().map(|&i| slots.take(i)).collect()
    }
    #[test]
    fn split_heavy_producers_and_skip_empty_cells_in_curve_order() {
        let positions = [2, 0, 3, 1];
        let jobs = [0, 1, 1, 3, 1, 1, 1, 0];
        let ranks = NonZeroUsize::new(4).unwrap();
        assert_eq!(
            face_ranks(&positions, &jobs, ranks),
            [3, 0, 0, 2, 1, 1, 2, 3]
        );
        assert!(face_ranks(&positions, &[], ranks).is_empty());
    }
    #[test]
    fn every_representable_rank_gets_work_even_for_a_single_producer() {
        for n in [1, 2, 14, 48, 64, 96, 545] {
            for size in [1, 2, 4, 48, 96] {
                let jobs = vec![0; n];
                let plan = face_ranks(&[0], &jobs, NonZeroUsize::new(size).unwrap());
                let mut counts = vec![0; size];
                for rank in plan {
                    counts[rank] += 1;
                }
                assert_eq!(counts.iter().sum::<usize>(), n);
                assert_eq!(counts.iter().filter(|&&c| c > 0).count(), n.min(size));
                assert!(
                    counts
                        .into_iter()
                        .all(|c| c == n / size || c == n.div_ceil(size))
                );
            }
        }
    }
}
