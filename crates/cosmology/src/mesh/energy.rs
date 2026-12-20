//! Independent periodic potential diagnostic for the 3D mesh force.
//! Spectral differentiation followed by gather is momentum conserving.
//! It need not equal the position derivative of this assignment energy.
use super::{
    Assignment, ComovingParticle, Complex64, Error, PI, ParticleMesh, Vec3, allocate, apply_filter,
    interlace::{self, Transfer},
    positive, transform,
};

#[derive(Clone, Debug)]
pub struct MeshEnergy {
    /// Half the full deposited mass times its potential, with the zero mode removed.
    pub deposited: f64,
    /// Diagonal of the same quadratic form with the exact particle stencils.
    pub diagonal: f64,
    /// Mass derivative of the distinct-pair energy in input order.
    /// The self potential of each carrier is subtracted before use.
    pub potential: Vec<f64>,
}

impl MeshEnergy {
    /// Pair energy of distinct mass carriers, including periodic background.
    pub fn pairs(&self) -> f64 {
        self.deposited - self.diagonal
    }
}

impl ParticleMesh {
    /// Potential energy of the mesh component alone, in the coordinates and
    /// G convention of `forces`. Add the screened tree energy exactly once.
    pub fn mesh_energy(
        &self,
        points: &[ComovingParticle],
        gravity: f64,
    ) -> Result<MeshEnergy, Error> {
        if self.planar {
            return Err(Error::Invalid("3D potential energy requires a 3D mesh"));
        }
        let filter = Transfer::single(self.split.as_ref().map(|s| s.filter.as_slice()));
        let (energy, _) = match self.assignment {
            Assignment::Cic => {
                self.energy_with(points, gravity, |x| self.stencil(x), &[], &[], filter)
            }
            Assignment::Tsc => {
                self.energy_with(points, gravity, |x| self.tsc_stencil(x), &[], &[], filter)
            }
        }?;
        Ok(energy)
    }

    pub(super) fn energy_with<const N: usize>(
        &self,
        points: &[ComovingParticle],
        gravity: f64,
        stencil: impl Fn(Vec3) -> [(usize, f64); N] + Sync + Send,
        gas: &[Vec<(usize, f64)>],
        masses: &[f64],
        transfer: Transfer<'_>,
    ) -> Result<(MeshEnergy, Vec<f64>), Error> {
        let n = self.side;
        let scale = positive(
            4. * PI * gravity / self.box_length.powi(3),
            "mesh energy scale",
        )?;
        let zero = Complex64::new(0., 0.);
        let mut spectrum = allocate(self.cells, zero)?;
        let mut kernel = allocate(self.cells, zero)?;
        let coords = |i: usize| [i % n, i / n % n, i / n / n];
        for (row, m) in gas.iter().zip(masses) {
            for &(j, w) in row {
                spectrum[j].re += m * w;
            }
        }
        let extra = |i: usize| transfer.pair.as_ref().map(|pair| &pair.points[i]);
        for (i, p) in points.iter().enumerate() {
            interlace::deposit(&mut spectrum, p.mass(), &stencil(p.position()), extra(i));
        }
        for (i, k) in kernel.iter_mut().enumerate().skip(1) {
            let square = coords(i)
                .iter()
                .map(|&j| self.wave_numbers[j].powi(2))
                .sum::<f64>();
            k.re = -scale / square;
        }
        if let Some(weights) = transfer.filter {
            apply_filter(n, weights, &mut kernel);
        }
        let mut scratch = allocate(
            self.forward
                .get_inplace_scratch_len()
                .max(self.inverse.get_inplace_scratch_len()),
            zero,
        )?;
        let mut line = allocate(n, zero)?;
        let mut tile = self.fft_tile()?;
        // Both directions use the unnormalized FFT. G already contains 1/L³.
        transform(
            n,
            self.forward.as_ref(),
            &mut spectrum,
            &mut line,
            &mut scratch,
            &mut tile,
        );
        if let Some(pair) = &transfer.pair {
            pair.shift.combine(&mut spectrum);
        }
        let deposited = 0.5
            * spectrum
                .iter()
                .zip(&kernel)
                .map(|(m, k)| m.norm_sqr() * k.re)
                .sum::<f64>();
        for (m, k) in spectrum.iter_mut().zip(&kernel) {
            *m *= k.re;
        }
        if let Some(pair) = &transfer.pair {
            pair.shift.pack(&mut spectrum);
            pair.shift.pack(&mut kernel);
        }
        transform(
            n,
            self.inverse.as_ref(),
            &mut spectrum,
            &mut line,
            &mut scratch,
            &mut tile,
        );
        transform(
            n,
            self.inverse.as_ref(),
            &mut kernel,
            &mut line,
            &mut scratch,
            &mut tile,
        );
        // Remove the position- and mass-dependent self term, including all
        // cross products of a particle's own CIC or TSC weights.
        let terms = mhd_parallel::map(points.len(), |i| {
            let p = &points[i];
            let weights = stencil(p.position());
            let full = interlace::gather(&spectrum, &weights, extra(i));
            let nodes = weights.map(|(j, w)| (coords(j), w));
            let product =
                |target: &[([usize; 3], f64)], source: &[([usize; 3], f64)], shifted: bool| {
                    let mut u = 0.;
                    for &(a, x) in target {
                        for &(b, y) in source {
                            let [j, k, l] = std::array::from_fn(|q| (a[q] + n - b[q]) % n);
                            let z = kernel[j + n * (k + n * l)];
                            u += x * y * if shifted { z.im } else { z.re };
                        }
                    }
                    u
                };
            let mut u = product(&nodes, &nodes, false);
            if let Some(row) = extra(i) {
                // Both same-grid products use the real kernel. The cross
                // terms are transposes, evaluated once at lag a - b + d.
                let other = row.map(|(j, w)| (coords(j), w));
                u = 0.25
                    * (u + product(&other, &other, false) + 2. * product(&other, &nodes, true));
            }
            let own = p.mass() * u;
            (0.5 * p.mass() * own, full - own)
        });
        let diagonal = terms.iter().map(|v| v.0).sum::<f64>();
        let potential: Vec<_> = terms.into_iter().map(|v| v.1).collect();
        if potential.iter().any(|v| !v.is_finite())
            || !deposited.is_finite()
            || !diagonal.is_finite()
            || !(deposited - diagonal).is_finite()
        {
            return Err(Error::Nonrepresentable("mesh potential energy"));
        }
        // A cell is a volume of continuous fluid. Only point particles lose
        // their assignment diagonal, independent of how the gas is partitioned.
        let gas_potential = mhd_parallel::map(gas.len(), |i| {
            gas[i].iter().map(|&(j, w)| w * spectrum[j].re).sum::<f64>()
        });
        if gas_potential.iter().any(|v| !v.is_finite()) {
            return Err(Error::Nonrepresentable("gas potential"));
        }
        Ok((
            MeshEnergy {
                deposited,
                diagonal,
                potential,
            },
            gas_potential,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{EntityId, ParticleId};

    fn mass(i: usize, m: f64, x: Vec3) -> ComovingParticle {
        ComovingParticle::from_canonical_momentum(
            ParticleId::new(EntityId::new(7, i as u64)),
            m,
            x,
            [0.; 3],
        )
        .unwrap()
    }

    #[test]
    fn cosine_and_constant_recover_the_fourier_normalization() {
        let mesh = ParticleMesh::new(8, 2.).unwrap();
        for amplitude in [0., 0.125] {
            let points: Vec<_> = (0..512)
                .map(|i| {
                    let x = [i % 8, i / 8 % 8, i / 64].map(|j| j as f64 / 4.);
                    mass(i, (1. + amplitude * (PI * x[0]).cos()) / 512., x)
                })
                .collect();
            let e = mesh.mesh_energy(&points, 1.25).unwrap();
            let expected = -1.25 * PI * amplitude * amplitude / (8. * PI * PI);
            assert!((e.deposited - expected).abs() < 2e-15);
        }
    }

    #[test]
    fn tiled_gravity_preserves_energy_and_gathered_potentials() {
        let points = [
            mass(1, 0.25, [-0.001, 0.999, 0.5]),
            mass(2, 0.375, [0.125, 0.03, 0.4]),
            mass(3, 0.375, [0.97, 0.08, 0.38]),
        ];
        for mesh in [
            ParticleMesh::new(33, 1.).unwrap(),
            ParticleMesh::gaussian_split_tsc(32, 1., 0.02).unwrap(),
        ] {
            let evaluate = |threads| {
                mhd_parallel::with_threads(threads, || mesh.mesh_energy(&points, 1.3).unwrap())
                    .unwrap()
            };
            let serial = evaluate(1);
            let parallel = evaluate(3);
            assert_eq!(serial.deposited.to_bits(), parallel.deposited.to_bits());
            assert_eq!(serial.diagonal.to_bits(), parallel.diagonal.to_bits());
            assert_eq!(serial.potential.len(), parallel.potential.len());
            for (s, p) in serial.potential.iter().zip(parallel.potential) {
                assert_eq!(s.to_bits(), p.to_bits());
            }
        }
    }

    #[test]
    fn mass_transfer_uses_the_difference_of_gathered_pair_potentials() {
        for mesh in [
            ParticleMesh::new(9, 1.).unwrap(),
            ParticleMesh::gaussian_split_tsc(32, 1., 0.02).unwrap(),
        ] {
            let at = |dm| {
                mesh.mesh_energy(
                    &[
                        mass(0, 0.2 - dm, [-0.001, 0.99, 0.316]),
                        mass(1, 0.4 + dm, [0.05, 0.137, 0.223]),
                        mass(2, 0.4, [0.8, 0.243, 0.339]),
                    ],
                    1.3,
                )
                .unwrap()
            };
            let e = at(0.);
            let f = at(0.06);
            let d = 0.03 * (e.potential[1] - e.potential[0] + f.potential[1] - f.potential[0]);
            assert!((f.pairs() - e.pairs() - d).abs() < 2e-12);
            let sum = 0.5 * (0.2 * e.potential[0] + 0.4 * e.potential[1] + 0.4 * e.potential[2]);
            assert!((e.pairs() - sum).abs() < 2e-12);
        }
    }

    #[test]
    fn mesh_self_term_includes_periodic_stencil_overlap() {
        for mesh in [
            ParticleMesh::new(7, 1.).unwrap(),
            ParticleMesh::gaussian_split_tsc(32, 1., 0.02).unwrap(),
        ] {
            let p = mass(0, 0.5, [-0.001, 0.999, 0.307]);
            let q = mass(1, 0.5, p.position());
            let e = mesh.mesh_energy(&[p], 1.).unwrap();
            assert!(e.deposited < 0. && e.pairs().abs() < 1e-12);
            let pair = mesh.mesh_energy(&[p, q], 1.).unwrap();
            assert!((pair.pairs() - 2. * e.deposited).abs() < 1e-12);
            assert!(mesh.mesh_energy(&[], 0.).is_err());
        }
        assert!(
            ParticleMesh::planar(8, 1.)
                .unwrap()
                .mesh_energy(&[], 1.)
                .is_err()
        );
    }
}
