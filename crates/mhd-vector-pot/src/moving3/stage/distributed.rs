//! Replicated metric at a single time. Partition only the face Riemann problems.
//! MPI runs on the invoking thread, after each rank's local Rayon work.
use super::{FaceRateSample, OperatorMesh3, Result, Vec3};
use mhd_io::{Decoder, Encoder};
use moving_mesh::parallel::{
    layout::Exchange,
    partition::{Partition, Site},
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
    face_owners(mesh, layout.rank_count(), layout.rank_curve())
}

pub(in super::super) fn face_owners(
    mesh: &OperatorMesh3,
    ranks: NonZeroUsize,
    curve: moving_mesh::parallel::partition::Curve,
) -> Result<Vec<usize>> {
    assign(
        mesh.domain(),
        mesh.cells().iter().map(|c| (c.id.entity(), c.centroid)),
        mesh.face_endpoints().map(|f| (f.left, f.right)),
        ranks,
        curve,
    )
}

/// Plan the same ordered flux jobs before assembling the reconstruction mesh.
/// Read first moments only. The senders still own the surface tensors.
pub(in super::super) fn moment_owners(
    g: &moving_mesh::three_d::ValidatedGeometry3,
    ranks: NonZeroUsize,
    curve: moving_mesh::parallel::partition::Curve,
) -> Result<Vec<usize>> {
    assign(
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
    )
}

fn assign(
    domain: moving_mesh::three_d::Domain3,
    centers: impl Iterator<Item = (moving_mesh::parallel::partition::EntityId, Vec3)>,
    faces: impl ExactSizeIterator<Item = (usize, Option<usize>)>,
    ranks: NonZeroUsize,
    curve: moving_mesh::parallel::partition::Curve,
) -> Result<Vec<usize>> {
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
    let mut producers = Vec::with_capacity(faces.len());
    for (left, right) in faces {
        let right = right.ok_or("distributed MHD requires a periodic mesh")?;
        let i = if sites[left].id <= sites[right].id {
            left
        } else {
            right
        };
        producers.push(i);
    }
    // A unit-weight partition with one slot per site gives the exact
    // curve ordinal (with ID tie-break) independently of the MPI size.
    let count = NonZeroUsize::new(sites.len()).ok_or("missing MHD producers")?;
    let order = Partition::with_curve(&sites, domain.anchor, domain.width, count, curve)?;
    let positions = sites
        .iter()
        .map(|s| order.owner(s.id))
        .collect::<std::result::Result<Vec<_>, _>>()?;
    Ok(face_ranks(&positions, &producers, ranks))
}

/// Expand the curve-ordered cells into unit face jobs. A rank boundary
/// may bisect a large cell's face list. The jobs still return in the
/// original global face order so scatter never depends on partitioning.
fn face_ranks(positions: &[usize], producers: &[usize], ranks: NonZeroUsize) -> Vec<usize> {
    let mut offsets = vec![0usize; positions.len()];
    for &i in producers {
        offsets[positions[i]] += 1;
    }
    let mut prefix = 0;
    for offset in &mut offsets {
        let n = *offset;
        *offset = prefix;
        prefix += n;
    }
    producers
        .iter()
        .map(|&i| {
            let slot = &mut offsets[positions[i]];
            // Both factors fit usize on all supported (<=64-bit) platforms.
            let rank = (*slot as u128 * ranks.get() as u128 / producers.len() as u128) as usize;
            *slot += 1;
            rank
        })
        .collect()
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
