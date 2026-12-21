//! Validate the same signed sides as a global face pass, in cell order.
//! Unselected fans use a single scratch row, including on idle ranks.
use super::*;

#[derive(Debug, Clone)]
pub(super) enum Adjacency {
    Dense(Rows),
    Packed {
        // Sorted (global cell ordinal, first side in the contiguous list).
        index: Box<[(usize, usize)]>,
        sides: Box<[(usize, bool)]>,
    },
}

impl Adjacency {
    pub(super) fn packed(
        faces: &Surfaces,
        keep: &[bool],
        degrees: &[u32],
        read: &RingReader<'_>,
    ) -> Result<Self, FitError3> {
        let rows = keep.iter().filter(|&&k| k).count();
        let entries = degrees
            .iter()
            .zip(keep)
            .filter_map(|(&n, &k)| k.then_some(n as usize))
            .sum();
        let mut index = Vec::with_capacity(rows);
        let mut sides = Vec::with_capacity(entries);
        let mut ring = Vec::with_capacity(degrees.iter().max().copied().unwrap_or(0) as usize);
        let streamed = matches!(faces, Surfaces::Shared { support, .. } if support.geometry().verified_surface_closure());
        for (i, &selected) in keep.iter().enumerate() {
            ring.clear();
            read(i, &mut ring)?;
            // Count independently from the current surfaces, including
            // both signs of a self-image. Ordering preserves the exact
            // addition sequence of the dense reference for this cell.
            check_ring(faces, degrees[i], i, &ring)?;
            // A complete, strictly sorted ring with matching signed
            // endpoints is the unique sequence certified before packing.
            if streamed && !selected {
                continue;
            }
            let mut closure = [0.; 3];
            let mut area = 0.;
            for &(j, forward) in &ring {
                let f = if selected {
                    faces.local(j).ok_or(FitError3::MissingNeighbour)?
                } else {
                    faces.metric(j)
                };
                if forward {
                    check_surface(&f, keep.len(), Boundary3::Periodic)?;
                }
                add_side(&f, forward, &mut closure, &mut area);
            }
            check_closure(closure, area)?;
            if selected {
                index.push((i, sides.len()));
                sides.extend_from_slice(&ring);
            }
        }
        Ok(Self::Packed {
            index: index.into_boxed_slice(),
            sides: sides.into_boxed_slice(),
        })
    }

    pub(super) fn row(&self, i: usize) -> &[(usize, bool)] {
        match self {
            Self::Dense(rows) => &rows[i],
            Self::Packed { index, sides } => {
                let Ok(k) = index.binary_search_by_key(&i, |&(id, _)| id) else {
                    return &[];
                };
                let end = index.get(k + 1).map_or(sides.len(), |&(_, at)| at);
                &sides[index[k].1..end]
            }
        }
    }

    pub(super) fn storage(&self) -> [usize; 3] {
        match self {
            Self::Dense(rows) => [
                rows.iter().filter(|r| !r.is_empty()).count(),
                rows.iter().map(Vec::len).sum(),
                rows.iter().map(Vec::capacity).sum(),
            ],
            Self::Packed { index, sides } => [index.len(), sides.len(), sides.len()],
        }
    }
}

pub(super) fn check_closure(closure: Vec3, area: f64) -> Result<(), FitError3> {
    if closure.iter().any(|x| x.abs() > 1e-9 * area) {
        return Err(FitError3::InvalidSample);
    }
    Ok(())
}

pub(super) fn check_ring(
    faces: &Surfaces,
    degree: u32,
    i: usize,
    rows: &[(usize, bool)],
) -> Result<(), FitError3> {
    if rows.len() != degree as usize {
        return Err(FitError3::MissingNeighbour);
    }
    let mut last = None;
    for &(j, forward) in rows {
        if j >= faces.len() {
            return Err(FitError3::InvalidSample);
        }
        let f = faces.endpoints(j);
        let key = (j, !forward);
        let incident = if forward { Some(f.left) } else { f.right };
        if last.is_some_and(|p| p >= key) || incident != Some(i) {
            return Err(FitError3::InvalidSample);
        }
        last = Some(key);
    }
    Ok(())
}

pub(super) fn check_surface(
    f: &OperatorFace3,
    n: usize,
    boundary: Boundary3,
) -> Result<(), FitError3> {
    let good = |v: Vec3| v.into_iter().all(f64::is_finite);
    let n2: f64 = f.normal.iter().map(|x| x * x).sum();
    if f.left >= n
        || f.right.is_some_and(|r| r >= n)
        || !good(f.normal)
        || !good(f.centroid)
        || !f.area.is_finite()
        || f.area <= 0.
        || (n2 - 1.).abs() > 2e-10
        || f.right == Some(f.left) && f.right_image == Image3::ZERO
        || f.right.is_none() && boundary == Boundary3::Periodic
        || boundary == Boundary3::Bounded && f.right_image != Image3::ZERO
    {
        return Err(FitError3::InvalidSample);
    }
    Ok(())
}

pub(super) fn add_side(f: &OperatorFace3, forward: bool, closure: &mut Vec3, area: &mut f64) {
    *area += f.area;
    for (v, &normal) in closure.iter_mut().zip(&f.normal) {
        *v += if forward {
            f.area * normal
        } else {
            -f.area * normal
        };
    }
}
