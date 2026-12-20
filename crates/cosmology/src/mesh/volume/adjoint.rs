//! Cross forces conjugate to a central, laboratory-frame mass flux.
//! The momentum on the right of that identity is an arbitrary test field.
//! Neither interpolant assumes it is the full moving-face Riemann flux.
use super::{ComovingParticle, Error, ValidatedGeometry3, Vec3, VolumeCic, VolumeForces, positive};
use crate::mesh::{
    Complex64, allocate,
    interlace::{self, Transfer},
    transform,
};
use moving_mesh::three_d::{
    fit::FitOrder3,
    operator_mesh::{MeshFit3, OperatorMesh3},
};
use std::f64::consts::PI;

/// Reconstruction of momentum per volume before taking the face mean.
#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum FaceMomentum {
    Constant,
    /// Unlimited, one-ring, centroid least squares. For smooth controls only.
    Linear,
}

// Apply the transpose of a single owner-side extrapolation. Match the
// sample-minus-baseline convention of PointFit3, including repeated owners.
fn scatter(owner: usize, fit: Option<&MeshFit3>, offset: Vec3, mut add: impl FnMut(usize, f64)) {
    add(owner, 1.);
    if let Some(fit) = fit {
        let c = fit.fit.coefficients();
        for (j, &i) in fit.owners.iter().enumerate().skip(1) {
            let w = (0..3).map(|k| offset[k] * c[k + 1][j]).sum::<f64>();
            add(i, w);
            add(fit.owners[0], -w);
        }
    }
}

fn face_pair(
    mesh: &OperatorMesh3,
    masses: &[f64],
    phi: &[f64],
    rule: FaceMomentum,
) -> Result<(Vec<Vec3>, Vec<Vec3>), Error> {
    let n = masses.len();
    let fits = if rule == FaceMomentum::Linear {
        Some(
            mhd_parallel::map(n, |i| mesh.fit(i, FitOrder3::Linear))
                .into_iter()
                .collect::<Result<Vec<_>, _>>()
                .map_err(|_| Error::Invalid("cross-force linear fit"))?,
        )
    } else {
        None
    };
    let mut gas = allocate(n, [0.; 3])?;
    let mut reaction = allocate(n, [0.; 3])?;
    for face in mesh.faces() {
        let [l, r] = [
            face.left,
            face.right
                .ok_or(Error::Invalid("nonperiodic cross force"))?,
        ];
        // Periodic self-images have zero potential difference and their
        // equal-and-opposite reaction sources cancel identically.
        if l == r {
            continue;
        }
        let jump = phi[r] - phi[l];
        let half_area = face.normal.map(|x| 0.5 * face.area * x);
        let mut density_sum = 0.;
        let right = mesh.lifted(r, face.right_image);
        for (i, center) in [(l, mesh.cells()[l].centroid), (r, right)] {
            let dx = std::array::from_fn(|k| face.centroid[k] - center[k]);
            scatter(i, fits.as_ref().map(|f| &f[i]), dx, |j, w| {
                let b = w / mesh.cells()[j].volume;
                density_sum += b * masses[j];
                for (a, s) in gas[j].iter_mut().zip(half_area) {
                    *a -= b * s * jump;
                }
            });
        }
        // The adjoint acts on the density field too. The reaction is
        // evaluated by the transpose of the particle-to-cell Poisson map.
        for (k, s) in half_area.into_iter().enumerate() {
            let q = s * density_sum;
            reaction[l][k] -= q;
            reaction[r][k] += q;
        }
    }
    if gas
        .iter()
        .chain(&reaction)
        .flatten()
        .any(|a| !a.is_finite())
    {
        return Err(Error::Nonrepresentable("face cross force"));
    }
    Ok((gas, reaction))
}

impl VolumeCic<'_> {
    /// Only the two gas–particle terms. Add gas self-gravity and the
    /// particle pair force separately, exactly once. Returns accelerations.
    /// Both sides use this assignment, epoch, grid origin and periodic kernel.
    pub fn face_cross_forces(
        &self,
        geometry: &ValidatedGeometry3,
        masses: &[f64],
        particles: &[ComovingParticle],
        gravity: f64,
        rule: FaceMomentum,
    ) -> Result<VolumeForces, Error> {
        self.validate(geometry, masses)?;
        let mesh = OperatorMesh3::from_validated(geometry)
            .map_err(|_| Error::Invalid("cross-force geometry"))?;
        let points = mhd_parallel::map(particles.len(), |i| {
            self.point_stencil(particles[i].position())
        });
        let transfer = self.transfer(particles);
        let phi = self.convolve(
            &points,
            |i| particles[i].mass(),
            &self.rows,
            gravity,
            &transfer,
            true,
        )?;
        let (gas, charge) = face_pair(&mesh, masses, &phi, rule)?;
        // Reuse a single transform at a time to keep memory independent
        // of the number of workers. FFT lines and target gathers use Rayon.
        let mut particles = allocate(points.len(), [0.; 3])?;
        for k in 0..3 {
            let field = self.convolve(
                &self.rows,
                |i| charge[i][k],
                &points,
                gravity,
                &transfer,
                false,
            )?;
            for (p, x) in particles.iter_mut().zip(field) {
                p[k] = x;
            }
        }
        Ok(VolumeForces { gas, particles })
    }

    // Unscreened periodic potential, with signed sources and no self term
    // subtraction between distinct species. Avoid the diagonal/kernel FFT.
    fn convolve<S: AsRef<[(usize, f64)]>, T: AsRef<[(usize, f64)]> + Sync>(
        &self,
        source: &[S],
        weight: impl Fn(usize) -> f64,
        target: &[T],
        gravity: f64,
        transfer: &Transfer<'_>,
        from_particles: bool,
    ) -> Result<Vec<f64>, Error> {
        let pm = self.mesh;
        let n = pm.side;
        let scale = positive(
            4. * PI * gravity / pm.box_length.powi(3),
            "mesh potential scale",
        )?;
        let zero = Complex64::new(0., 0.);
        let mut grid = allocate(pm.cells, zero)?;
        let extra = |i: usize| transfer.pair.as_ref().map(|p| &p.points[i]);
        for (i, row) in source.iter().enumerate() {
            let shifted = if from_particles { extra(i) } else { None };
            interlace::deposit(&mut grid, weight(i), row.as_ref(), shifted);
        }
        let mut scratch = allocate(
            pm.forward
                .get_inplace_scratch_len()
                .max(pm.inverse.get_inplace_scratch_len()),
            zero,
        )?;
        let mut line = allocate(n, zero)?;
        let mut tile = pm.fft_tile()?;
        transform(
            n,
            pm.forward.as_ref(),
            &mut grid,
            &mut line,
            &mut scratch,
            &mut tile,
        );
        grid[0] = zero;
        if from_particles {
            if let Some(pair) = &transfer.pair {
                pair.shift.combine(&mut grid);
            }
        }
        if let Some(filter) = transfer.filter {
            crate::mesh::apply_filter(n, filter, &mut grid);
        }
        for (i, z) in grid.iter_mut().enumerate().skip(1) {
            let k2 = [i % n, i / n % n, i / n / n]
                .into_iter()
                .map(|k| pm.wave_numbers[k].powi(2))
                .sum::<f64>();
            *z *= -scale / k2;
        }
        if !from_particles {
            if let Some(pair) = &transfer.pair {
                pair.shift.pack(&mut grid);
            }
        }
        transform(
            n,
            pm.inverse.as_ref(),
            &mut grid,
            &mut line,
            &mut scratch,
            &mut tile,
        );
        let values = mhd_parallel::map(target.len(), |i| {
            let shifted = if from_particles { None } else { extra(i) };
            interlace::gather(&grid, target[i].as_ref(), shifted)
        });
        if values.iter().any(|v| !v.is_finite()) {
            return Err(Error::Nonrepresentable("cross potential"));
        }
        Ok(values)
    }
}
