//! C02 circular Alfvén waves in the periodic unit cube, in code units with μ₀=1.
use crate::benchmarks::harmonic::{phase_sin_cos, tetra_harmonic};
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
    /// Amplitude 0.5 along (1, 1, 1) in the rest frame of the guide direction.
    /// A circular wave with uniform density and pressure is an exact solution
    /// at any amplitude.
    Strong,
    /// The strong wave in the frame where the pattern stands still and the
    /// gas streams through it.
    StrongStanding,
}

struct Shape {
    wave: Vec3,
    amplitude: f64,
    pressure: f64,
    /// Gas speed along the guide field.
    parallel: f64,
}

#[derive(Clone, Copy, Debug)]
pub struct WaveCell3 {
    pub state: CellState3,
    /// Analytic volume mean of B on this cell, independent of the stored curl of A.
    pub mean_field: Vec3,
}

impl ObliqueWave3 {
    /// One period of the registered C02 waves.
    pub fn end_time() -> f64 {
        1. / 14_f64.sqrt()
    }

    fn shape(self) -> Shape {
        let (wave, amplitude) = match self {
            Self::Strong | Self::StrongStanding => ([1.; 3], 0.5),
            _ => (WAVE, AMPLITUDE),
        };
        Shape {
            wave,
            amplitude,
            pressure: match self {
                Self::TravellingLowBeta => LOW_BETA_PRESSURE,
                _ => PRESSURE,
            },
            parallel: match self {
                Self::Standing | Self::StrongStanding => 1.,
                _ => 0.,
            },
        }
    }

    /// Transverse amplitude of B and of the gas velocity.
    pub fn amplitude(self) -> f64 {
        self.shape().amplitude
    }

    /// Uniform gas pressure of the exact solution.
    pub fn pressure(self) -> f64 {
        self.shape().pressure
    }

    /// Wavelengths per unit length. The Alfvén speed along the wave is one.
    pub fn wavenumber(self) -> f64 {
        let wave = self.shape().wave;
        dot(wave, wave).sqrt()
    }

    pub fn period(self) -> f64 {
        1. / self.wavenumber()
    }

    pub fn model(self) -> Result<Model3> {
        let shape = self.shape();
        let guide = shape.wave.map(|x| x / self.wavenumber());
        Ok(Model3 {
            eos: IdealGas::new(GAMMA)?,
            mean_field: guide,
            reference_velocity: guide.map(|b| shape.parallel * b),
            field_scale: (1. + shape.amplitude * shape.amplitude).sqrt(),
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
        let Shape {
            wave,
            amplitude,
            pressure,
            parallel,
        } = self.shape();
        let wavenumber = self.wavenumber();
        let mut turns = dot(wave, cell.generator.position) + wavenumber * (1. - parallel) * time;
        let boosted = boost != [0.; 3];
        if boosted {
            turns -= dot(wave, boost) * time;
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
            let ka = dot(wave, a);
            let mut kb = dot(wave, b);
            for (i, c) in vertices.enumerate() {
                let dv = face
                    .retained_tetrahedron_volume(i)
                    .unwrap_or_else(|| dot(a, cross(b, c)) / 6.);
                let kc = dot(wave, c);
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
        let guide = wave.map(|x| x / wavenumber);
        let across = (wave[0] * wave[0] + wave[1] * wave[1]).sqrt();
        let e1 = [wave[1] / across, -wave[0] / across, 0.];
        let e2 = cross(guide, e1);
        let transverse = |s: f64, c: f64| -> Vec3 {
            std::array::from_fn(|k| amplitude * (e1[k] * s + e2[k] * c))
        };
        let mean = transverse(sine / volume, cosine / volume);
        let centroid_turns = turns + dot(wave, cell.centroid_offset);
        let (point_s, point_c) = phase_sin_cos(centroid_turns);
        let potential = transverse(point_s, point_c).map(|x| x / (TAU * wavenumber));
        let velocity: Vec3 = std::array::from_fn(|k| parallel * guide[k] + mean[k]);
        let energy =
            pressure / (GAMMA - 1.) + (parallel * parallel + 1.) / 2. + amplitude * amplitude;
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
