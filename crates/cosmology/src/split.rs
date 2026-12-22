pub(crate) mod tree;
use crate::{ComovingParticle, Error, Vec3, positive, wrap};
use std::f64::consts::FRAC_2_SQRT_PI;

const SPLIT_WIDTH_CELLS: f64 = 1.5;
const CUTOFF_WIDTHS: f64 = 8.0;

/// Gaussian long-range PM and the complementary spherically softened force.
pub(crate) struct GaussianSplit {
    pub(crate) filter: Vec<f64>,
    pub(crate) softening: f64,
    pub(crate) kernel: ShortRangeKernel,
}

#[derive(Clone, Copy)]
pub(crate) struct ShortRangeKernel {
    pub(crate) cutoff: f64,
    pub(crate) inv_diameter: f64,
    pub(crate) spline_radius: f64,
    inv_spline_cube: f64,
}

impl GaussianSplit {
    pub(crate) fn new(
        waves: &[f64],
        cell_width: f64,
        length: f64,
        softening: f64,
        compensation_power: i32,
    ) -> Result<Self, Error> {
        let smoothing = SPLIT_WIDTH_CELLS * cell_width;
        let spline_radius = positive(2.8 * softening, "comoving spline softening radius")?;
        let cutoff = (CUTOFF_WIDTHS * smoothing).max(spline_radius);
        if cutoff >= 0.5 * length {
            return Err(Error::Invalid(
                "Gaussian force cutoff must fit the periodic half-box",
            ));
        }
        let inv_diameter = (2.0 * smoothing).recip();
        positive(
            inv_diameter.powi(3),
            "inverse cubed Gaussian split diameter",
        )?;
        let inv_spline_cube =
            positive(spline_radius.recip().powi(3), "inverse cubed spline radius")?;
        // CIC contributes sinc² per assignment and TSC contributes sinc³.
        // Gathering contributes a second copy of the same window.
        let filter = waves
            .iter()
            .map(|&k| {
                if k == 0.0 {
                    return 1.0;
                }
                let half_phase = 0.5 * cell_width * k;
                (-(smoothing * k).powi(2)).exp()
                    / (half_phase.sin() / half_phase).powi(compensation_power)
            })
            .collect();
        Ok(Self {
            filter,
            softening,
            kernel: ShortRangeKernel {
                cutoff,
                inv_diameter,
                spline_radius,
                inv_spline_cube,
            },
        })
    }
}

impl GaussianSplit {
    pub(crate) fn truncate(&mut self, widths: f64) {
        let smoothing = 0.5 / self.kernel.inv_diameter;
        self.kernel.cutoff = (widths * smoothing).max(self.kernel.spline_radius);
    }
}

impl ShortRangeKernel {
    pub(crate) fn radial_factor(&self, distance: f64) -> f64 {
        let t = distance * self.inv_diameter;
        let tail = FRAC_2_SQRT_PI * t * (-t * t).exp();
        if distance >= self.spline_radius {
            return (libm::erfc(t) + tail) / distance.powi(3);
        }

        // Integrate the cubic spline's enclosed mass and divide by r³.
        let x = distance / self.spline_radius;
        let spline = if x < 0.5 {
            32.0 / 3.0 + x * x * (32.0 * x - 192.0 / 5.0)
        } else {
            64.0 / 3.0 - 48.0 * x + x * x * (192.0 / 5.0 - (32.0 / 3.0) * x)
                - 1.0 / (15.0 * x.powi(3))
        } * self.inv_spline_cube;
        // The enclosed Gaussian mass vanishes as r³. Its series avoids
        // cancellation and provides the finite r = 0 limit.
        let gaussian = if t < 0.125 {
            let t2 = t * t;
            let integral = 1.0 / 3.0
                - t2 * (1.0 / 5.0
                    - t2 * (1.0 / 14.0
                        - t2 * (1.0 / 54.0
                            - t2 * (1.0 / 264.0 - t2 * (1.0 / 1560.0 - t2 / 10800.0)))));
            2.0 * FRAC_2_SQRT_PI * integral * self.inv_diameter.powi(3)
        } else {
            (libm::erf(t) - tail) / distance.powi(3)
        };
        spline - gaussian
    }
}

/// Buckets are at least one cutoff radius wide. Each target visits every
/// nearest-image source within the cutoff once, in a fixed order.
pub(crate) struct ShortRange {
    kernel: ShortRangeKernel,
    length: f64,
    bins: usize,
    coordinates: Vec<[usize; 3]>,
    positions: Vec<Vec3>,
    members: Vec<Vec<usize>>,
}

impl ShortRange {
    pub(crate) fn new(
        split: &GaussianSplit,
        length: f64,
        particles: &[ComovingParticle],
    ) -> Result<Self, Error> {
        let bins = (length / split.kernel.cutoff).floor() as usize;
        let width = length / bins as f64;
        let positions: Vec<_> = particles
            .iter()
            .map(|p| p.position().map(|x| wrap(x, length)))
            .collect();
        let coordinates: Vec<_> = positions
            .iter()
            .map(|p| p.map(|x| ((x / width).floor() as usize).min(bins - 1)))
            .collect();
        let count = bins.checked_pow(3).ok_or(Error::Allocation)?;
        let mut members = Vec::new();
        members
            .try_reserve_exact(count)
            .map_err(|_| Error::Allocation)?;
        members.resize_with(count, Vec::new);
        for (i, &coord) in coordinates.iter().enumerate() {
            members[flat(coord, bins)].push(i);
        }
        Ok(Self {
            kernel: split.kernel,
            length,
            bins,
            coordinates,
            positions,
            members,
        })
    }

    pub(crate) fn acceleration(
        &self,
        target: usize,
        particles: &[ComovingParticle],
        gravity: f64,
    ) -> Vec3 {
        let mut force = [0.0; 3];
        self.for_each_within(
            target,
            |_| true,
            |source, delta, radial| {
                let factor = gravity * particles[source].mass() * radial;
                for (value, d) in force.iter_mut().zip(delta) {
                    *value += factor * d;
                }
            },
        );
        force
    }

    pub(crate) fn for_each_within(
        &self,
        target: usize,
        select: impl Fn(usize) -> bool,
        mut visit: impl FnMut(usize, Vec3, f64),
    ) {
        let axes = self.coordinates[target].map(|i| adjacent(i, self.bins));
        let count = self.bins.min(3);
        let origin = self.positions[target];
        let limit = self.kernel.cutoff * self.kernel.cutoff;
        for &z in &axes[2][..count] {
            for &y in &axes[1][..count] {
                for &x in &axes[0][..count] {
                    for &source in &self.members[flat([x, y, z], self.bins)] {
                        if source == target || !select(source) {
                            continue;
                        }
                        let position = self.positions[source];
                        let delta: Vec3 = std::array::from_fn(|axis| {
                            let d = position[axis] - origin[axis];
                            d - self.length * (d / self.length).round()
                        });
                        let square = delta.iter().map(|d| d * d).sum::<f64>();
                        if square < limit {
                            visit(source, delta, self.kernel.radial_factor(square.sqrt()));
                        }
                    }
                }
            }
        }
    }
}

fn adjacent(i: usize, side: usize) -> [usize; 3] {
    let before = if i == 0 { side - 1 } else { i - 1 };
    [before, i, (i + 1) % side]
}

fn flat([x, y, z]: [usize; 3], side: usize) -> usize {
    x + side * (y + side * z)
}
