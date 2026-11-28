use mhd_core::{IdealGas, cross, dot};
use mhd_vector_pot::moving3::{CellMaterial3, Model3, Result};
use moving_mesh::three_d::{CellRef3, ValidatedGeometry3, Vec3};
use std::f64::consts::TAU;

/// Section 9.1 physical fields in the unit periodic box, at the initial time.
#[derive(Clone, Copy)]
pub struct InitialFields {
    pub gamma: f64,
    pub pressure: f64,
    pub density: f64,
    pub density_amplitudes: Vec3,
    pub potential_amplitude: f64,
    pub velocity: Vec3,
    pub mean_field: Vec3,
}

impl InitialFields {
    pub fn model(self) -> Result<Model3> {
        if ![self.pressure, self.density, self.potential_amplitude]
            .into_iter()
            .chain(self.density_amplitudes)
            .chain(self.velocity)
            .chain(self.mean_field)
            .all(f64::is_finite)
            || self.pressure <= 0.
            || self.density <= self.density_amplitudes.iter().map(|x| x.abs()).sum()
        {
            return Err("invalid periodic material parameters".into());
        }
        let field_scale = dot(self.mean_field, self.mean_field).sqrt()
            + 2. * 3_f64.sqrt() * TAU * self.potential_amplitude.abs();
        if !field_scale.is_finite() || field_scale <= 0. {
            return Err("a positive initial magnetic scale is required".into());
        }
        Ok(Model3 {
            eos: IdealGas::new(self.gamma)?,
            mean_field: self.mean_field,
            reference_velocity: self.velocity,
            field_scale,
        })
    }

    pub fn cell(self, geometry: &ValidatedGeometry3, owner: CellRef3) -> Result<CellMaterial3> {
        let cell = geometry.cell(owner)?;
        let position = cell.generator.position;
        let mut volume = 0.;
        let mut mass = 0.;
        for face in geometry.oriented_faces(owner)? {
            let mut vertices = face.vertices();
            let a = vertices.next().ok_or("missing face pivot")?;
            let mut b = vertices.next().ok_or("missing face edge")?;
            for c in vertices {
                let dv = dot(a, cross(b, c)) / 6.;
                if !dv.is_finite() || dv < 0. {
                    return Err("invalid oriented volume in S20 material integral".into());
                }
                if dv > 0. {
                    let harmonic = |k: usize| tetra_harmonic(position[k], [0., a[k], b[k], c[k]]);
                    let modes = [harmonic(0)?[0], harmonic(1)?[1], harmonic(2)?[0]];
                    mass += dv * (self.density + dot(self.density_amplitudes, modes));
                    volume += dv;
                }
                b = c;
            }
        }
        if !mass.is_finite() || mass <= 0. || (volume - cell.volume).abs() > 2e-12 * cell.volume {
            return Err("S20 material integral disagrees with positive cell volume".into());
        }
        let sin: Vec3 = std::array::from_fn(|k| {
            (TAU * (position[k] + cell.centroid_offset[k]).rem_euclid(1.)).sin()
        });
        let potential =
            std::array::from_fn(|k| self.potential_amplitude * sin[(k + 1) % 3] * sin[(k + 2) % 3]);
        let [px, py, pz] = self.velocity.map(|v| mass * v);
        Ok(CellMaterial3 {
            gas_conserved: [
                mass,
                px,
                py,
                pz,
                self.pressure * cell.volume / (self.gamma - 1.)
                    + 0.5 * mass * dot(self.velocity, self.velocity),
            ],
            potential,
            phi: 0.,
        })
    }
}

/// Tetrahedron-volume means of sin and cos of a single fundamental mode.
/// For four barycentric coordinates the nth exponential-series term is
/// i^n 6 h_n(d)/(n+3)!, with h_n the complete homogeneous polynomial.
/// Centering the four phases keeps the remainder small for coincident and
/// distinct projections alike.
pub fn tetra_harmonic(origin: f64, offsets: [f64; 4]) -> Result<[f64; 2]> {
    const DEGREE: usize = 40;
    if !origin.is_finite() || !offsets.iter().all(|x| x.is_finite()) {
        return Err("nonfinite tetrahedron phase".into());
    }
    let lo = offsets.into_iter().fold(f64::INFINITY, f64::min);
    let hi = offsets.into_iter().fold(f64::NEG_INFINITY, f64::max);
    let middle = 0.5 * (lo + hi);
    let phases = offsets.map(|x| TAU * (x - middle));
    let radius = phases.into_iter().fold(0_f64, |r, x| r.max(x.abs()));
    let remainder = (1..=DEGREE + 1).fold(1., |r, k| r * (radius / k as f64));
    if !remainder.is_finite() || remainder > 1e-15 {
        return Err("tetrahedron Fourier remainder exceeds the initial integration bound".into());
    }
    let mut h = [0.; DEGREE + 1];
    h[0] = 1.;
    for phase in phases {
        for n in 1..=DEGREE {
            h[n] += phase * h[n - 1];
        }
    }
    let mut re = 1.;
    let mut im = 0.;
    let mut weight = 1.;
    for (n, value) in h.into_iter().enumerate().skip(1) {
        weight /= (n + 3) as f64;
        match n % 4 {
            0 => re += weight * value,
            1 => im += weight * value,
            2 => re -= weight * value,
            _ => im -= weight * value,
        }
    }
    let (s, c) = (TAU * (origin.rem_euclid(1.) + middle).rem_euclid(1.)).sin_cos();
    Ok([s * re + c * im, c * re - s * im])
}
