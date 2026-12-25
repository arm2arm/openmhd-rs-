//! Faces and cells of one stage evaluated by peers and stored by each of them.
use super::*;
use moving_mesh::parallel::peers::Words;

pub(super) type CellRate = (RawPotentialRate3, f64, Vec3, f64);

/// Entries computed by all peers. With `near` rows each one has only its own.
pub(super) fn map_shared<T: Send + Sync>(
    near: bool,
    len: usize,
    work: impl Fn(usize) -> Result<T> + Sync + Send,
    write: impl Fn(&T, &mut Vec<f64>) + Sync + Send,
    read: impl Fn(&mut Words<'_>) -> Option<T> + Sync + Send,
) -> Result<Vec<T>> {
    if !near {
        return peers::try_map_shared(len, work, write, read);
    }
    let ranges = |own: Range<usize>| {
        parallel::map_indexed(own.len(), NonZeroUsize::MIN, |k| work(own.start + k))
            .into_iter()
            .collect()
    };
    let failed = "another process had an error in this stage".into();
    peers::try_own_shared(len, ranges, write, read, failed)
}

/// A face of which another process has the rates.
pub(super) fn unknown_solution(entropy: bool) -> distributed::Solution {
    let sample = FaceRateSample {
        electromotive: [f64::NAN; 3],
        magnetic: [f64::NAN; 3],
        max_speed: f64::NAN,
    };
    let dual = entropy.then_some((f64::NAN, None));
    ([f64::NAN; 8], [f64::NAN; 3], sample, 0, dual, false)
}

/// Add the face counts of all peers and join the cells that they marked.
/// `good` is whether this process has all rates of its faces.
pub(super) fn join_faces(
    good: bool,
    counts: &mut [usize; 3],
    mut marks: [&mut [bool]; 2],
) -> Result<()> {
    let peers = peers::current().ok_or("near faces without peers")?;
    let mut message = Vec::new();
    if good {
        message.extend(counts.map(|n| n as f64));
        for marks in &marks {
            let cells = (0..marks.len()).filter(|&i| marks[i]);
            let cells: Vec<_> = cells.map(|i| i as f64).collect();
            message.push(cells.len() as f64);
            message.extend(cells);
        }
    }
    let found = peers::share(&*peers, message)?;
    if found.iter().any(Vec::is_empty) {
        return Err("another process had an error at a face".into());
    }
    *counts = [0; 3];
    for message in &found {
        let mut words = Words::new(message);
        let short = "short face counts";
        for n in &mut *counts {
            *n += words.index().ok_or(short)?;
        }
        for marks in &mut marks {
            let cells = words.index().ok_or(short)?;
            for &i in words.take(cells).ok_or(short)? {
                *marks.get_mut(i as usize).ok_or(short)? = true;
            }
        }
    }
    Ok(())
}

/// The cells beside the faces in `own`, and the place of each cell in the list.
pub(super) fn endpoints(
    mesh: &OperatorMesh3,
    own: impl Iterator<Item = usize>,
) -> (Vec<usize>, Vec<usize>) {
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
