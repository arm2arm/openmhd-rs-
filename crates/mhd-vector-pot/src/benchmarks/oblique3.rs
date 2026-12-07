//! C02 circular Alfvén waves in the periodic unit cube, in code units with μ₀=1.
use crate::benchmarks::harmonic::tetra_harmonic;
use crate::moving3::{CellState3, Model3, Result};
use mhd_core::{IdealGas, cross, dot};
use moving_mesh::three_d::{Boundary3, CellRef3, ValidatedGeometry3, Vec3};
use std::f64::consts::TAU;

const WAVE: Vec3 = [1., 2., 3.];
const AMPLITUDE: f64 = 0.1;
const PRESSURE: f64 = 0.1;
const LOW_BETA_PRESSURE: f64 = 0.01 * (1. + AMPLITUDE * AMPLITUDE) / 2.;
const GAMMA: f64 = 5. / 3.;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum ObliqueWave3 {
    Travelling,
    Standing,
    TravellingLowBeta,
}

#[derive(Clone, Copy, Debug)]
pub struct WaveCell3 {
    pub state: CellState3,
    /// Analytic volume mean of B on this cell, independent of the stored curl of A.
    pub mean_field: Vec3,
}

impl ObliqueWave3 {
    pub fn end_time() -> f64 {
        1. / 14_f64.sqrt()
    }

    fn parallel_speed(self) -> f64 {
        match self {
            Self::Travelling | Self::TravellingLowBeta => 0.,
            Self::Standing => 1.,
        }
    }

    pub fn model(self) -> Result<Model3> {
        let guide = WAVE.map(|x| x / 14_f64.sqrt());
        Ok(Model3 {
            eos: IdealGas::new(GAMMA)?,
            mean_field: guide,
            reference_velocity: guide.map(|b| self.parallel_speed() * b),
            field_scale: (1. + AMPLITUDE * AMPLITUDE).sqrt(),
        })
    }

    /// Integrate the full Eulerian conserved state on this physical polyhedron.
    /// The potential is sampled at the moving centroid. All face offsets belong
    /// to the generator's local chart, including across periodic seams.
    pub fn sample(
        self,
        geometry: &ValidatedGeometry3,
        owner: CellRef3,
        time: f64,
    ) -> Result<WaveCell3> {
        self.sample_boosted(geometry, owner, time, [0.; 3])
    }

    /// Sample the same wave in a jointly boosted fluid and mesh frame.
    pub fn sample_boosted(
        self,
        geometry: &ValidatedGeometry3,
        owner: CellRef3,
        time: f64,
        boost: Vec3,
    ) -> Result<WaveCell3> {
        let domain = geometry.domain();
        if domain.boundary != Boundary3::Periodic
            || domain.anchor != [0.; 3]
            || domain.width != [1.; 3]
        {
            return Err("the C02 wave requires the periodic unit cube".into());
        }
        let cell = geometry.cell(owner)?;
        let parallel = self.parallel_speed();
        let wavenumber = 14_f64.sqrt();
        let mut turns = dot(WAVE, cell.generator.position) + wavenumber * (1. - parallel) * time;
        let boosted = boost != [0.; 3];
        if boosted {
            turns -= dot(WAVE, boost) * time;
        }
        if !turns.is_finite() {
            return Err("nonfinite C02 phase".into());
        }
        let mut volume = 0.;
        let mut sine = 0.;
        let mut cosine = 0.;
        for face in geometry.oriented_faces(owner)? {
            let mut vertices = face.vertices();
            let a = vertices.next().ok_or("missing wave-cell face pivot")?;
            let mut b = vertices.next().ok_or("missing wave-cell face edge")?;
            let ka = dot(WAVE, a);
            let mut kb = dot(WAVE, b);
            for (i, c) in vertices.enumerate() {
                let dv = face
                    .retained_tetrahedron_volume(i)
                    .unwrap_or_else(|| dot(a, cross(b, c)) / 6.);
                let kc = dot(WAVE, c);
                if !dv.is_finite() || dv < 0. {
                    return Err("invalid oriented volume in C02 cell".into());
                }
                if dv > 0. {
                    let [s, co] = tetra_harmonic(turns, [0., ka, kb, kc])?;
                    sine += dv * s;
                    cosine += dv * co;
                    volume += dv;
                }
                b = c;
                kb = kc;
            }
        }
        if volume <= 0. || !volume.is_finite() || (volume - cell.volume).abs() > 2e-12 * cell.volume
        {
            return Err("C02 tetrahedra do not reproduce the cell volume".into());
        }
        let guide = WAVE.map(|x| x / wavenumber);
        let e1 = [2. / 5_f64.sqrt(), -1. / 5_f64.sqrt(), 0.];
        let e2 = cross(guide, e1);
        let transverse = |s: f64, c: f64| -> Vec3 {
            std::array::from_fn(|k| AMPLITUDE * (e1[k] * s + e2[k] * c))
        };
        let mean = transverse(sine / volume, cosine / volume);
        let centroid_turns = turns + dot(WAVE, cell.centroid_offset);
        let (point_s, point_c) = (TAU * centroid_turns.rem_euclid(1.)).sin_cos();
        let potential = transverse(point_s, point_c).map(|x| x / (TAU * wavenumber));
        let velocity: Vec3 = std::array::from_fn(|k| parallel * guide[k] + mean[k]);
        let pressure = match self {
            Self::TravellingLowBeta => LOW_BETA_PRESSURE,
            Self::Travelling | Self::Standing => PRESSURE,
        };
        let energy =
            pressure / (GAMMA - 1.) + (parallel * parallel + 1.) / 2. + AMPLITUDE * AMPLITUDE;
        let mut conserved =
            [1., velocity[0], velocity[1], velocity[2], energy].map(|q| cell.volume * q);
        if boosted {
            let momentum = [conserved[1], conserved[2], conserved[3]];
            conserved[4] += dot(boost, momentum) + 0.5 * conserved[0] * dot(boost, boost);
            for (p, b) in conserved[1..4].iter_mut().zip(boost) {
                *p += cell.volume * b;
            }
            if !conserved.iter().all(|q| q.is_finite()) {
                return Err("unrepresentable boosted C02 conserved integrals".into());
            }
        }
        Ok(WaveCell3 {
            state: CellState3 {
                conserved,
                potential,
                phi: 0.,
            },
            mean_field: std::array::from_fn(|k| guide[k] + mean[k]),
        })
    }
}
