//! One cubic fit per centroid and one integrated value per shared face.
use super::{cross, dot, scatter, sub};
use moving_mesh::{
    parallel,
    three_d::{
        Boundary3, Vec3,
        fit::{CUBIC_TERMS, FitError3, cubic_basis, cubic_weights},
        operator_mesh::OperatorMesh3,
    },
};

pub const CUBIC_SAMPLES: usize = 48;

struct Stencil {
    owners: [usize; CUBIC_SAMPLES],
    fit: Vec<Vec<f64>>,
}

pub struct CubicFaceCurl3 {
    mesh: OperatorMesh3,
    stencils: Vec<Stencil>,
    moments: Vec<[[f64; CUBIC_TERMS]; 2]>,
}

fn triangle_mean(origin: Vec3, d: Vec3, e: Vec3) -> [f64; CUBIC_TERMS] {
    let node =
        |i: f64, j: f64| cubic_basis(std::array::from_fn(|k| origin[k] + i * d[k] + j * e[k]));
    let middle = node(1. / 3., 1. / 3.);
    let a = node(1. / 5., 1. / 5.);
    let b = node(3. / 5., 1. / 5.);
    let c = node(1. / 5., 3. / 5.);
    std::array::from_fn(|i| (-27. * middle[i] + 25. * (a[i] + b[i] + c[i])) / 48.)
}

impl CubicFaceCurl3 {
    /// Validate donor rows and integrate the actual face fan in each owner chart.
    /// Fan vertices are displacements from the shared face centroid in its left chart.
    pub fn from_unit_box(
        mesh: OperatorMesh3,
        n: usize,
        donors: Vec<[usize; CUBIC_SAMPLES]>,
        fans: Vec<Vec<Vec3>>,
    ) -> Result<Self, FitError3> {
        let domain = mesh.domain();
        if domain.boundary != Boundary3::Periodic
            || domain.anchor != [0.; 3]
            || domain.width != [1.; 3]
        {
            return Err(FitError3::UnsupportedBoundary);
        }
        let cells = mesh.cells();
        if !(4..=32).contains(&n)
            || cells.len() != n.pow(3)
            || donors.len() != cells.len()
            || fans.len() != mesh.faces().len()
        {
            return Err(FitError3::InvalidSample);
        }
        let scale = n as f64;
        let stencils = parallel::map(cells.len(), |i| {
            let owners = donors[i];
            if owners[CUBIC_SAMPLES - 1] >= cells.len()
                || owners.windows(2).any(|p| p[0] >= p[1])
                || owners.binary_search(&i).is_err()
            {
                return Err(FitError3::InvalidSample);
            }
            let mut offsets = [[0.; 3]; CUBIC_SAMPLES];
            for (offset, j) in offsets.iter_mut().zip(owners) {
                let d = sub(cells[j].centroid, cells[i].centroid).map(|d| d - d.round_ties_even());
                if dot(d, d) >= 0.25 {
                    return Err(FitError3::InvalidSample);
                }
                *offset = d.map(|x| scale * x);
            }
            Ok(Stencil {
                owners,
                fit: cubic_weights(&offsets)?,
            })
        })
        .into_iter()
        .collect::<Result<Vec<_>, _>>()?;
        let moments = parallel::map(fans.len(), |i| {
            let face = mesh.faces()[i];
            let right = face.right.ok_or(FitError3::UnsupportedBoundary)?;
            let centers = [
                cells[face.left].centroid,
                mesh.lifted(right, face.right_image),
            ];
            let origins = centers.map(|center| sub(face.centroid, center).map(|x| scale * x));
            let vertices = &fans[i];
            if vertices.len() < 3
                || vertices
                    .iter()
                    .any(|&v| v.iter().any(|x| !x.is_finite()) || dot(v, face.normal).abs() > 2e-12)
            {
                return Err(FitError3::InvalidSample);
            }
            let mut total = 0.;
            let mut sum = [[0.; CUBIC_TERMS]; 2];
            for (&d, &e) in vertices.iter().zip(vertices.iter().cycle().skip(1)) {
                let area = 0.5 * dot(cross(d, e), face.normal);
                if !area.is_finite() || area <= 0. {
                    return Err(FitError3::InvalidSample);
                }
                total += area;
                let d = d.map(|x| scale * x);
                let e = e.map(|x| scale * x);
                for (s, origin) in sum.iter_mut().zip(origins) {
                    for (value, term) in s.iter_mut().zip(triangle_mean(origin, d, e)) {
                        *value += area * term;
                    }
                }
            }
            if (total / face.area - 1.).abs() > 2e-9 {
                return Err(FitError3::InvalidSample);
            }
            let result = sum.map(|row| row.map(|v| v / total));
            if result.iter().flatten().any(|v| !v.is_finite()) {
                return Err(FitError3::NonFinite);
            }
            Ok(result)
        })
        .into_iter()
        .collect::<Result<Vec<_>, _>>()?;
        Ok(Self {
            mesh,
            stencils,
            moments,
        })
    }

    pub fn mesh(&self) -> &OperatorMesh3 {
        &self.mesh
    }

    pub fn apply(&self, potential: &[Vec3]) -> Result<Vec<Vec3>, FitError3> {
        if potential.len() != self.stencils.len()
            || potential.iter().flatten().any(|x| !x.is_finite())
        {
            return Err(FitError3::InvalidSample);
        }
        let jets: Vec<[Vec3; CUBIC_TERMS]> = parallel::map(self.stencils.len(), |i| {
            let stencil = &self.stencils[i];
            let values = stencil.owners.map(|j| sub(potential[j], potential[i]));
            std::array::from_fn(|term| {
                let coefficients = &stencil.fit[term];
                std::array::from_fn(|k| {
                    coefficients.iter().zip(values).map(|(w, a)| w * a[k]).sum()
                })
            })
        });
        let mut field = scatter::local(self.stencils.len(), self.mesh.faces().len(), |i| {
            let face = &self.mesh.faces()[i];
            let r = face.right.ok_or(FitError3::UnsupportedBoundary)?;
            if face.left == r {
                return Ok(Vec::new());
            }
            let [l, r] = [face.left, r];
            let integrate = |owner: usize, m: &[f64; CUBIC_TERMS]| -> Vec3 {
                std::array::from_fn(|k| {
                    potential[owner][k]
                        + m.iter()
                            .zip(jets[owner])
                            .map(|(m, a)| m * a[k])
                            .sum::<f64>()
                })
            };
            let pl = integrate(l, &self.moments[i][0]);
            let pr = integrate(r, &self.moments[i][1]);
            let mean = std::array::from_fn(|k| 0.5 * (pl[k] + pr[k]));
            let flux = cross(face.normal.map(|n| n * face.area), mean);
            Ok(vec![(l, flux), (r, flux.map(|x| -x))])
        })?;
        for (value, cell) in field.iter_mut().zip(self.mesh.cells()) {
            *value = value.map(|v| v / cell.volume);
        }
        if field.iter().flatten().any(|v| !v.is_finite()) {
            return Err(FitError3::NonFinite);
        }
        Ok(field)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn translated_cubic_triangle_has_literal_moments() {
        let m = triangle_mean([1., 2., 3.], [1., 0., 0.], [0., 1., 0.]);
        assert!((m[19] - 13. / 5.).abs() < 2e-14);
        assert!((m[15] - 37. / 4.).abs() < 2e-14);
    }
}
