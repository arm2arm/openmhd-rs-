//! Faces and cells of one stage evaluated by peers and stored by each of them.
use super::*;
use moving_mesh::parallel::peers::Words;

pub(super) type CellRate = (RawPotentialRate3, f64, Vec3, f64);

/// The cells beside the faces in `own`, and the place of each cell in the list.
pub(super) fn endpoints(mesh: &OperatorMesh3, own: Range<usize>) -> (Vec<usize>, Vec<usize>) {
    let mut slots = vec![usize::MAX; mesh.cell_count()];
    let mut ids = Vec::new();
    for j in own {
        let ends = mesh.endpoints_at(j);
        for i in [Some(ends.left), ends.right].into_iter().flatten() {
            if slots[i] == usize::MAX {
                slots[i] = ids.len();
                ids.push(i);
            }
        }
    }
    (ids, slots)
}

pub(super) fn write_solution(row: &distributed::Solution, out: &mut Vec<f64>) {
    let (entry, target, sample, fallback, dual, donor) = row;
    out.extend(entry);
    out.extend(target);
    out.extend(sample.electromotive);
    out.extend(sample.magnetic);
    out.extend([
        sample.max_speed,
        *fallback as f64,
        f64::from(u8::from(*donor)),
    ]);
    let (flux, side) = match dual {
        None => (0., 0),
        Some((flux, None)) => (*flux, 1),
        Some((flux, Some(right))) => (*flux, 2 + u8::from(*right)),
    };
    out.extend([flux, f64::from(side)]);
}

pub(super) fn read_solution(words: &mut Words<'_>) -> Option<distributed::Solution> {
    let (entry, target) = (words.floats()?, words.floats()?);
    let sample = FaceRateSample {
        electromotive: words.floats()?,
        magnetic: words.floats()?,
        max_speed: words.float()?,
    };
    let (fallback, donor) = (words.index()?, words.index()? != 0);
    let (flux, side) = (words.float()?, words.index()?);
    let dual = match side {
        0 => None,
        1 => Some((flux, None)),
        _ => Some((flux, Some(side == 3))),
    };
    Some((entry, target, sample, fallback, dual, donor))
}

pub(super) fn write_rate((rate, chi, physical, bound): &CellRate, out: &mut Vec<f64>) {
    for v in [
        rate.guide_cleaning,
        rate.electromotive,
        rate.distortion,
        rate.relative_velocity,
        rate.transport,
        *physical,
    ] {
        out.extend(v);
    }
    out.extend([*chi, *bound]);
}

pub(super) fn read_rate(words: &mut Words<'_>) -> Option<CellRate> {
    let rate = RawPotentialRate3 {
        guide_cleaning: words.floats()?,
        electromotive: words.floats()?,
        distortion: words.floats()?,
        relative_velocity: words.floats()?,
        transport: words.floats()?,
    };
    let physical = words.floats()?;
    Some((rate, words.float()?, physical, words.float()?))
}
