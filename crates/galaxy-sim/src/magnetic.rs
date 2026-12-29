//! Initial vector potential for an isolated disc. The analytic field is an
//! independent reference for the numerical curl. No time evolution here.
use crate::{
    system::{LENGTH, MASS, System},
    vector::{Vec3, dot, norm, scale, sub},
    voronoi::Domain,
};
use galaxy_types::{CellId, EntityId};
use std::collections::HashSet;

pub mod carried;
pub mod resolution;

/// CODATA 2022, N A⁻². Magnetic pressure in code units is B²/2.
pub const MU_0: f64 = 1.256_637_061_27e-6;

/// Tesla per code field unit. The gas uses kpc, 10¹⁰ solar masses and km/s.
pub fn tesla() -> f64 {
    1e3 * (MU_0 * MASS / LENGTH.powi(3)).sqrt()
}

/// Smooth toroidal seed confined to an ellipsoid centred on the galaxy.
/// Sizes are in kpc and the field is specified by its midplane maximum.
#[derive(Clone, Copy, Debug)]
pub struct Toroidal {
    radius: f64,
    height: f64,
    amplitude: f64,
}

impl Toroidal {
    pub fn new(radius: f64, height: f64, peak_microgauss: f64) -> Result<Self, &'static str> {
        if ![radius, height, peak_microgauss]
            .iter()
            .all(|x| x.is_finite() && *x > 0.0)
        {
            return Err("invalid size or field strength");
        }
        let s = 1.0 / 3.0_f64.sqrt();
        let slope = 2.0 * s.sqrt() * libm::exp(-1.0 / (1.0 - s)) / (1.0 - s).powi(2);
        let amplitude = (peak_microgauss * 1e-10 / tesla()) * radius / slope;
        if !(amplitude.is_finite() && amplitude > 0.0) {
            return Err("unrepresentable magnetic potential");
        }
        Ok(Self {
            radius,
            height,
            amplitude,
        })
    }

    /// (A, analytic curl A) at an offset from the centre in kpc.
    pub fn at(self, [x, y, z]: Vec3) -> (Vec3, Vec3) {
        let s = (x / self.radius).powi(2) + (y / self.radius).powi(2) + (z / self.height).powi(2);
        if s >= 1.0 {
            return ([0.0; 3], [0.0; 3]);
        }
        let inverse = 1.0 / (1.0 - s);
        let a = self.amplitude * libm::exp(-inverse);
        let derivative = 2.0 * a * inverse.powi(2) / self.radius;
        (
            [0.0, 0.0, a],
            scale(derivative, [-y / self.radius, x / self.radius, 0.0]),
        )
    }

    /// Sample only the initial closed-box geometry. This deliberately borrows
    /// the stellar system immutably. The analytic B cannot enter the gas EOS.
    pub fn sample(self, system: &System) -> Result<(Vec<Potential>, Reference), &'static str> {
        let gas = &system.gas;
        let width = gas.domain.width;
        let mid = scale(0.5, width);
        if system.time != 0.0
            || system.steps != 0
            || gas.domain != Domain::cube(0.0, false).with_width(width)
            || gas.gamma != 5.0 / 3.0
            || !width.iter().all(|x| x.is_finite())
            || self.radius >= mid[0].min(mid[1])
            || self.height >= mid[2]
            || system.names.len() != gas.len()
            || gas.sites.len() != gas.len()
            || gas.mesh.shapes.len() != gas.len()
        {
            return Err("need a closed initial galaxy with an unmagnetized wall collar");
        }
        let mut result = Vec::with_capacity(gas.len());
        let mut ids = HashSet::with_capacity(gas.len());
        let mut stats = Reference::default();
        for (i, &name) in system.names.iter().enumerate() {
            let id = CellId::new(EntityId::new(1, name));
            let x = gas.center(i);
            let q = gas.primitive(i);
            let volume = gas.mesh.shapes[i].volume;
            if !ids.insert(id)
                || !gas.domain.contains(x)
                || ![volume, q.pressure, q.density]
                    .iter()
                    .all(|v| v.is_finite() && *v > 0.0)
            {
                return Err("invalid initial gas cell or repeated identity");
            }
            let (a, b) = self.at(sub(x, mid));
            let pressure = 0.5 * dot(b, b);
            let ratio = pressure / q.pressure;
            let alfven = norm(b) / q.density.sqrt();
            if ![a[2], pressure, ratio, alfven]
                .iter()
                .all(|x| x.is_finite())
            {
                return Err("invalid seed thermodynamics");
            }
            stats.field_cells += usize::from(b != [0.0; 3]);
            stats.peak = stats.peak.max(norm(b));
            stats.energy += pressure * volume;
            stats.max_pressure_ratio = stats.max_pressure_ratio.max(ratio);
            // The original atmosphere has no metals. Disc gas has a nonzero
            // initial metallicity. This distinction applies only at frame zero.
            if gas.cells[i].tracers[0] == 0.0 {
                stats.ambient_pressure_ratio = stats.ambient_pressure_ratio.max(ratio);
            }
            stats.max_alfven = stats.max_alfven.max(alfven);
            result.push(Potential { id, a, phi: 0.0 });
        }
        if !(stats.energy.is_finite() && stats.energy > 0.0) {
            return Err("empty or nonfinite sampled magnetic field");
        }
        Ok((result, stats))
    }
}

/// A real gas-cell sample. No persistent local mesh index or independent B.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Potential {
    pub id: CellId,
    pub a: Vec3,
    pub phi: f64,
}

/// Centroid estimates for the analytic seed in galaxy code units.
#[derive(Clone, Copy, Debug, Default)]
pub struct Reference {
    pub field_cells: usize,
    pub peak: f64,
    pub energy: f64,
    pub max_pressure_ratio: f64,
    pub ambient_pressure_ratio: f64,
    pub max_alfven: f64,
}
