//! Replicated metric at a single time. Partition only the face Riemann problems.
//! MPI runs on the invoking thread, after each rank's local Rayon work.
use super::{FaceRateSample, OperatorMesh3, Result, Vec3};
use mhd_io::{Decoder, Encoder};
use moving_mesh::parallel::{
    layout::Exchange,
    partition::{Partition, Site},
};

pub(super) type Solution = (
    [f64; 8],
    Vec3,
    FaceRateSample,
    usize,
    Option<(f64, Option<bool>)>,
    bool,
);

fn owners(mesh: &OperatorMesh3, layout: &dyn Exchange) -> Result<Vec<usize>> {
    let domain = mesh.domain();
    let mut sites: Vec<_> = mesh
        .cells()
        .iter()
        .map(|c| Site {
            id: c.id.entity(),
            // The centroid is represented in its generator's chart and
            // can lie across a periodic seam after a drift.
            position: std::array::from_fn(|k| {
                let x = c.centroid[k];
                let lo = domain.anchor[k];
                let w = domain.width[k];
                if (lo..lo + w).contains(&x) {
                    x
                } else {
                    lo + (x - lo).rem_euclid(w)
                }
            }),
            weight: 0,
        })
        .collect();
    // Use the canonical low ID also across the periodic seam. Charge the
    // producer once per represented face, with a floor for isolated owners.
    let mut producers = Vec::with_capacity(mesh.faces().len());
    for face in mesh.faces() {
        let left = face.left;
        let right = face
            .right
            .ok_or("distributed MHD requires a periodic mesh")?;
        let i = if sites[left].id <= sites[right].id {
            left
        } else {
            right
        };
        sites[i].weight += 1;
        producers.push(sites[i].id);
    }
    for site in &mut sites {
        site.weight = site.weight.max(1);
    }
    let part = Partition::with_curve(
        &sites,
        domain.anchor,
        domain.width,
        layout.rank_count(),
        layout.rank_curve(),
    )?;
    Ok(producers
        .into_iter()
        .map(|id| part.owner(id))
        .collect::<std::result::Result<_, _>>()?)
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
