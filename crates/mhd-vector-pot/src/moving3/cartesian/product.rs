//! Face averages on periodic rectangular products with variable normal spacing.
use super::{Line, Lines, OperatorMesh3, Result};

pub(super) type Pair = [[f64; 5]; 2];

/// Normalized boundaries of five cells. Boundary 3 is the common face.
/// The derivative of the integral interpolant is exact for degree-four means.
fn weights(h: [f64; 5]) -> [f64; 5] {
    let h = h.map(|width| width / h[2]);
    let mut x = [0.; 6];
    for i in (0..3).rev() {
        x[i] = x[i + 1] - h[i];
    }
    for i in 3..5 {
        x[i + 1] = x[i] + h[i];
    }
    // w_i is the barycentric weight of boundary i. Only off-diagonal
    // derivatives are needed as the primitive at the face is set to zero.
    let w: [f64; 6] = std::array::from_fn(|i| {
        (0..6)
            .filter(|&j| i != j)
            .map(|j| x[i] - x[j])
            .product::<f64>()
            .recip()
    });
    let derivative = |j: usize| w[j] / (w[3] * (x[3] - x[j]));
    std::array::from_fn(|i| {
        if i < 3 {
            -h[i] * (0..=i).map(derivative).sum::<f64>()
        } else {
            h[i] * (i + 1..6).map(derivative).sum::<f64>()
        }
    })
}

fn pair(widths: [f64; 6]) -> Result<Pair> {
    let low = widths.into_iter().fold(f64::INFINITY, f64::min);
    if !widths
        .iter()
        .all(|&h| h.is_finite() && h > 0. && h / low <= 2.)
    {
        return Err("unsupported product line width".into());
    }
    Ok([
        weights(std::array::from_fn(|i| widths[i])),
        weights(std::array::from_fn(|i| widths[5 - i])),
    ])
}

pub(super) fn build(mesh: &OperatorMesh3) -> Result<Lines> {
    let error = "product HLLD requires periodic rectangular cells";
    let cells = mesh.cells();
    let mut next = vec![[usize::MAX; 6]; cells.len()];
    let mut widths = vec![[0.; 3]; cells.len()];
    let mut directions = Vec::with_capacity(mesh.faces().len());
    for face in mesh.faces() {
        let l = face.left;
        let r = face.right.ok_or(error)?;
        let axis = face
            .normal
            .iter()
            .position(|v| v.abs() == 1.)
            .ok_or(error)?;
        let d = 2 * axis + usize::from(face.normal[axis] < 0.);
        if l == r
            || next[l][d] != usize::MAX
            || next[r][d ^ 1] != usize::MAX
            || !face.area.is_finite()
            || face.area <= 0.
            || (0..3).any(|k| k != axis && face.normal[k] != 0.)
        {
            return Err(error.into());
        }
        let sides = [
            (l, cells[l].centroid, 1.),
            (r, mesh.lifted(r, face.right_image), -1.),
        ];
        for (i, center, sign) in sides {
            let width = cells[i].volume / face.area;
            let old = widths[i][axis];
            if !(width.is_finite() && width > 0.)
                || (old != 0. && (old / width - 1.).abs() > 1e-12)
                || (0..3).any(|k| {
                    let dx = face.centroid[k] - center[k];
                    (dx - 0.5 * sign * width * face.normal[k]).abs() > 1e-12 * width
                })
            {
                return Err(error.into());
            }
            widths[i][axis] = width;
        }
        next[l][d] = r;
        next[r][d ^ 1] = l;
        directions.push(d);
    }
    if next.iter().flatten().any(|&j| j == usize::MAX)
        || cells
            .iter()
            .zip(&widths)
            .any(|(c, h)| (h.iter().product::<f64>() / c.volume - 1.).abs() > 1e-12)
    {
        return Err(error.into());
    }
    let mut lines = Vec::with_capacity(directions.len());
    let mut coeff = Vec::with_capacity(directions.len());
    for (f, d) in mesh.faces().iter().zip(directions) {
        let mut owners = [f.left; 16];
        for i in (5..7).rev() {
            owners[i] = next[owners[i + 1]][d ^ 1];
        }
        for i in 8..11 {
            owners[i] = next[owners[i - 1]][d];
        }
        let ids = &owners[5..11];
        if ids.iter().enumerate().any(|(i, v)| ids[..i].contains(v)) {
            return Err("product HLLD needs six distinct owners per direction".into());
        }
        coeff.push(pair(std::array::from_fn(|i| widths[ids[i]][d / 2]))?);
        lines.push(Line { owners, width: 6 });
    }
    Ok(Lines(lines, Some(coeff)))
}

#[cfg(test)]
mod tests {
    use super::super::{face_average, stencil};
    use super::*;

    #[test]
    fn polynomial_means_at_an_uneven_face() {
        let h = [0.8, 1.1, 0.9, 1.2, 1., 1.3];
        let w = pair(h).unwrap();
        let x: [f64; 7] = [-2.8, -2., -0.9, 0., 1.2, 2.2, 3.5];
        for degree in 0..=4 {
            let p = degree + 1;
            let mean = |i: usize| (x[i + 1].powi(p) - x[i].powi(p)) / (f64::from(p) * h[i]);
            for (s, side) in w.iter().enumerate() {
                let found = face_average(side, 1., |i| mean(if s == 0 { i } else { 5 - i }));
                let exact = if degree == 0 { 1. } else { 0. };
                assert!((found - exact).abs() < 5e-14);
                assert!((side.iter().sum::<f64>() - 1.).abs() < 1e-14);
            }
        }
    }

    #[test]
    fn uniform_and_reversed_weights_preserve_constants() {
        let (w, denominator) = stencil(6);
        for side in pair([1.; 6]).unwrap() {
            assert!(
                side.iter()
                    .zip(w)
                    .all(|(a, b)| (a - b / denominator).abs() < 1e-15)
            );
        }
        let mut h = [0.8, 1.1, 0.9, 1.2, 1., 1.3];
        let [l, r] = pair(h).unwrap();
        h.reverse();
        assert_eq!(pair(h).unwrap(), [r, l]);
        assert_eq!(face_average(&l, 1., |_| 7.3), 7.3);
    }

    #[test]
    fn reject_invalid_or_steep_widths() {
        for h in [0., -1., f64::NAN, f64::INFINITY, 2.01] {
            for i in 0..6 {
                let mut widths = [1.; 6];
                widths[i] = h;
                assert!(pair(widths).is_err());
            }
        }
    }

    #[test]
    fn periodic_owners_and_transverse_centers() {
        use moving_mesh::parallel::partition::EntityId;
        use moving_mesh::three_d::{
            Boundary3, Domain3, Generator3, HalfSpaceOracle3, Image3, operator_mesh::CellId,
        };
        let cube = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        let mesh = |n: u64, tilted: bool| {
            let sites: Vec<_> = (0..n.pow(3))
                .map(|i| {
                    let mut position =
                        [i % n, i / n % n, i / (n * n)].map(|k| (k as f64 + 0.5) / n as f64);
                    if i % n == 0 && (!tilted || i == 0) {
                        position[0] += 0.01;
                    }
                    Generator3 {
                        id: CellId::new(EntityId::new(1, i + 1)),
                        position,
                        winding: Image3::ZERO,
                    }
                })
                .collect();
            let g = HalfSpaceOracle3::build_supported_periodic(cube, &sites).unwrap();
            OperatorMesh3::from_validated(g.geometry()).unwrap()
        };
        let valid = mesh(6, false);
        let lines = build(&valid).unwrap();
        assert!(Lines::build(&valid, true).is_err());
        for (i, f) in valid.faces().iter().enumerate() {
            let ids = lines.stencil(i);
            assert_eq!(ids.len(), 6);
            assert_eq!(ids[2], f.left);
            assert_eq!(Some(ids[3]), f.right);
        }
        assert!(build(&mesh(4, false)).is_err());
        assert!(build(&mesh(4, true)).is_err());
    }
}
