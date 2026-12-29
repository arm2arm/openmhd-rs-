//! Gas in a small box that orbits with a disk.
//!
//! x points away from the star, y along the orbit and z up. The box turns with the
//! orbit of its middle, so the gas feels the Coriolis force and the tide of the star
//! (Hill 1878; Goldreich & Lynden-Bell 1965). An undisturbed orbit is a flow along
//! y with the velocity -q Ω x, where x = 0 is the middle of the box.

use crate::{
    dust::{Dust, Grains, Stopping},
    gas::{Conserved, Gas, GasError, OWED, sorted, summed},
    layer::Layer,
    system::{SORT, settle},
    vector::{Vec3, dot, scale},
    voronoi::{Domain, Shear},
};
use mhd_parallel::peers::{agree, current, noted};
use rayon::prelude::*;

/// Motion of the box around the star.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Orbit {
    /// Angular velocity Ω.
    pub rate: f64,
    /// q = -d ln Ω / d ln r, 3/2 around a point mass.
    pub shear: f64,
}

impl Orbit {
    /// A box whose sides in x slide with the flow. Its walls, if any, are in z.
    pub fn domain(&self, width: Vec3, closed: bool) -> Domain {
        let mut domain = Domain::cube(0.0, true).with_width(width);
        domain.periodic[2] = !closed;
        domain.shear = Shear {
            rate: self.shear * self.rate,
            moved: 0.0,
        };
        domain
    }

    /// Velocity along y of the undisturbed orbit at the place x in `domain`.
    pub fn flow(&self, domain: &Domain, x: f64) -> f64 {
        -self.shear * self.rate * (x - 0.5 * domain.width[0])
    }
}

/// How a box is advanced.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Limits {
    /// Step of the gas over the time that a signal needs to cross a cell.
    pub courant: f64,
    /// Longest step times Ω.
    pub longest: f64,
    /// Matter falls at most this part of the softening length in a step.
    pub fall: f64,
}

/// Loss of heat.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Cooling {
    None,
    /// The heat falls by a factor e in the time β / Ω (Gammie 2001).
    Beta(f64),
    /// The gas always has this ratio of pressure to density.
    Isothermal(f64),
}

/// Forces and cooling beyond those of the orbit.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Physics {
    /// The star pulls the gas to the middle plane with Ω² z.
    pub vertical: bool,
    /// Accuracy and constant G of the joint gas and dust gravity.
    pub gravity: Option<(Layer, f64)>,
    pub cooling: Cooling,
}

impl Physics {
    pub const NONE: Self = Self {
        vertical: false,
        gravity: None,
        cooling: Cooling::None,
    };
}

/// Reasons for which a step fails.
#[derive(Clone, Debug, PartialEq)]
pub enum DiscError {
    Gas(GasError),
    Gravity(String),
}

impl std::fmt::Display for DiscError {
    fn fmt(&self, formatter: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Gas(error) => error.fmt(formatter),
            Self::Gravity(error) => write!(formatter, "gravity: {error}"),
        }
    }
}

impl std::error::Error for DiscError {}

pub struct DiscBox {
    pub orbit: Orbit,
    pub limits: Limits,
    pub physics: Physics,
    /// Several processes divide the gas and the dust until [`DiscBox::unite`].
    pub gas: Gas,
    pub dust: Option<Dust>,
    pub time: f64,
    pub steps: u64,
    /// Steps of the gas that were refused and repeated with half the length.
    pub repeated: u64,
    /// Heat lost by cooling.
    pub cooled: f64,
    /// Acceleration of both fluids by the star (only in z) and their combined mass.
    pub pull: Vec<Vec3>,
    /// Self-potential of the combined mass, excluding the star, up to a constant.
    pub potential: Vec<f64>,
}

// A divided gas gathers deposits, and Layer::pull shares the FFT even
// for replicated gas. Otherwise each rank can construct a local box.
fn shared_deposit(gas: &Gas, physics: Physics) -> bool {
    gas.part().is_some() || physics.gravity.is_some()
}

impl DiscBox {
    pub fn new(
        orbit: Orbit,
        limits: Limits,
        physics: Physics,
        gas: Gas,
    ) -> Result<Self, DiscError> {
        Self::from_fluids(orbit, limits, physics, gas, None)
    }

    /// Initialize both fluids with one gravity solve. Dust rows must be in the
    /// order of the gas cells. Each cell deposits its total mass at its wrapped
    /// Voronoi centroid and both fluids receive the same acceleration there.
    pub fn from_fluids(
        orbit: Orbit,
        limits: Limits,
        physics: Physics,
        gas: Gas,
        dust: Option<Dust>,
    ) -> Result<Self, DiscError> {
        // The fluid choice changes which collective operations follow.
        if shared_deposit(&gas, physics) && !agree(dust.is_some()) && !agree(dust.is_none()) {
            return Err(DiscError::Gravity(
                "inconsistent dust configuration across peers".into(),
            ));
        }
        let mut disc = Self {
            orbit,
            limits,
            physics,
            gas,
            dust,
            time: 0.0,
            steps: 0,
            repeated: 0,
            cooled: 0.0,
            pull: Vec::new(),
            potential: Vec::new(),
        };
        disc.attract()?;
        Ok(disc)
    }

    /// Everything that is not state. A saved run goes on only with the same numbers.
    pub(crate) fn setup(&self) -> Vec<f64> {
        let (orbit, limits, physics) = (self.orbit, self.limits, self.physics);
        let mut out = vec![orbit.rate, orbit.shear];
        out.extend([limits.courant, limits.longest, limits.fall]);
        out.push(f64::from(u8::from(physics.vertical)));
        if let Some((layer, constant)) = physics.gravity {
            out.extend(layer.grid.map(|n| n as f64));
            out.extend([layer.softening, layer.split, layer.cutoff, constant]);
        }
        out.extend(match physics.cooling {
            Cooling::None => [0.0, 0.0],
            Cooling::Beta(beta) => [1.0, beta],
            Cooling::Isothermal(ratio) => [2.0, ratio],
        });
        if let Some(dust) = &self.dust {
            out.extend(match dust.stopping {
                Stopping::Constant(time) => [0.0, time],
                Stopping::Epstein(amount) => [1.0, amount],
            });
            out.push(dust.diffusion);
        }
        out
    }

    /// Adds dust, whose mass also attracts.
    pub fn with_dust(mut self, dust: Dust) -> Result<Self, DiscError> {
        self.dust = Some(dust);
        self.attract()?;
        Ok(self)
    }

    /// Velocity of a cell relative to the undisturbed orbit through its centre.
    pub fn wind(&self, cell: usize) -> Vec3 {
        let mut velocity = self.gas.cells[cell].velocity();
        velocity[1] -= self.orbit.flow(&self.gas.domain, self.gas.center(cell)[0]);
        velocity
    }

    /// Finds the gravity at the present places.
    pub(crate) fn attract(&mut self) -> Result<(), DiscError> {
        let (gas, domain) = (&self.gas, self.gas.domain);
        // Reject bad components before addition can hide a negative mass.
        // On divided meshes only owners supply rows, and every peer must take
        // the same exit before the collective deposit and FFT.
        if let Some(dust) = &self.dust {
            let valid = dust.cells.len() == gas.len()
                && gas.own().into_par_iter().all(|i| {
                    let (g, d) = (gas.cells[i].mass, dust.cells[i].mass);
                    g > 0.0 && d >= 0.0 && (g + d).is_finite()
                });
            let accepted = if shared_deposit(gas, self.physics) {
                agree(valid)
            } else {
                valid
            };
            if !accepted {
                return Err(DiscError::Gravity(
                    "invalid gas or dust mass or cell count".into(),
                ));
            }
        }
        let matter = gas.everywhere(|cell| -> [f64; 4] {
            let [x, y, z] = domain.wrap(gas.center(cell));
            let dust = self.dust.as_ref().map_or(0.0, |dust| dust.cells[cell].mass);
            [x, y, z, gas.cells[cell].mass + dust]
        });
        (self.pull, self.potential) = if let Some((layer, constant)) = self.physics.gravity {
            let found = layer.pull(&domain, &matter, constant);
            let found = found.map_err(DiscError::Gravity)?;
            (found.acceleration, found.potential)
        } else {
            (vec![[0.0; 3]; matter.len()], vec![0.0; matter.len()])
        };
        if self.physics.vertical {
            let square = self.orbit.rate * self.orbit.rate;
            let pulls = self.pull.par_iter_mut().zip(&matter);
            pulls.for_each(|(pull, row)| {
                pull[2] -= square * (row[2] - 0.5 * domain.width[2]);
            });
        }
        Ok(())
    }

    /// Longest step that gravity and the orbit allow.
    fn fall_step(&self) -> f64 {
        let longest = self.limits.longest / self.orbit.rate;
        let Some((layer, _)) = &self.physics.gravity else {
            return longest;
        };
        let strongest = self.pull.par_iter().map(|a| dot(*a, *a));
        let strongest = strongest.reduce(|| 0.0, f64::max).sqrt();
        longest.min((2.0 * self.limits.fall * layer.softening / strongest).sqrt())
    }

    fn kick(&mut self, dt: f64) {
        let pull = &self.pull;
        (self.gas).each(|_, name, cell| cell.kick(scale(dt, pull[name])));
        if let Some(dust) = &mut self.dust {
            let (gas, cells) = (&self.gas, dust.cells.par_iter_mut().enumerate());
            cells.for_each(|(place, cell)| cell.kick(scale(dt, pull[gas.name(place)])));
        }
    }

    /// Coriolis force and tide for a time `dt` at fixed places. They turn the
    /// velocity relative to the orbit, by an exact rotation.
    fn turn(&mut self, dt: f64) {
        let (sin, cos) = (2.0 * self.orbit.rate * dt).sin_cos();
        let flows: Vec<f64> = (0..self.gas.len())
            .into_par_iter()
            .map(|cell| self.orbit.flow(&self.gas.domain, self.gas.center(cell)[0]))
            .collect();
        let change = |[u, v, _]: Vec3, flow: f64| {
            let v = v - flow;
            [u * (cos - 1.0) + v * sin, v * (cos - 1.0) - u * sin, 0.0]
        };
        let cells = self.gas.cells.par_iter_mut().zip(&flows);
        cells.for_each(|(cell, flow)| cell.kick(change(cell.velocity(), *flow)));
        if let Some(dust) = &mut self.dust {
            let cells = dust.cells.par_iter_mut().zip(&flows);
            cells.for_each(|(cell, flow)| cell.kick(change(cell.velocity(), *flow)));
        }
    }

    fn cool(&mut self, dt: f64) {
        let (rate, gamma) = (self.orbit.rate, self.gas.gamma);
        let heat = |q: &Conserved| match self.physics.cooling {
            Cooling::None => q.thermal(),
            Cooling::Beta(beta) => q.thermal() * (-dt * rate / beta).exp(),
            Cooling::Isothermal(ratio) => q.mass * ratio / (gamma - 1.0),
        };
        if self.physics.cooling == Cooling::None {
            return;
        }
        let change = |q: &Conserved| heat(q) - q.thermal();
        let own = &self.gas.cells[self.gas.own()];
        self.cooled -= summed(own, |q| change(q));
        let cells = self.gas.cells.par_iter_mut();
        cells.for_each(|q| q.energy += change(q));
    }

    /// Gives every process all cells again. All processes must call this together,
    /// before they read more than the time.
    pub fn unite(&mut self) -> Result<(), DiscError> {
        if self.gas.part().is_none() {
            return Ok(());
        }
        noted("gas unite", || {
            if let Some(dust) = &mut self.dust {
                let rows = self.gas.everywhere(|cell| dust.cells[cell].row());
                dust.cells = rows.into_par_iter().map(Grains::from_row).collect();
            }
            self.gas = self.gas.unite().map_err(DiscError::Gas)?;
            Ok(())
        })
    }

    /// Puts the cells in order along a Peano–Hilbert curve. See [`crate::system::System::sort`].
    fn sort(&mut self) -> Result<(), DiscError> {
        let order = self.gas.sort().map_err(DiscError::Gas)?;
        if let Some(dust) = &mut self.dust {
            dust.cells = sorted(&order, &dust.cells);
        }
        self.pull = sorted(&order, &self.pull);
        self.potential = sorted(&order, &self.potential);
        Ok(())
    }

    /// Advances by one step that ends at `end` at the latest. Several processes
    /// divide the gas and the dust, see [`DiscBox::unite`].
    pub fn step(&mut self, end: f64) -> Result<(), DiscError> {
        if self.steps.is_multiple_of(SORT) {
            self.unite()?;
            self.sort()?;
        }
        let shared = current().is_some_and(|peers| peers.size() > 1);
        if shared && self.gas.part().is_none() {
            self.gas = noted("gas divide", || self.gas.divide()).map_err(DiscError::Gas)?;
            if let Some(dust) = &mut self.dust {
                dust.cells = self.gas.here(&dust.cells);
            }
        }
        let dt = noted("gas", || self.flow(end))?;
        self.cool(dt);
        noted("gravity", || self.attract())?;
        self.turn(0.5 * dt);
        self.kick(0.5 * dt);
        self.steps += 1;
        Ok(())
    }

    /// The first half of the forces and the step of gas and dust. Returns its length.
    fn flow(&mut self, end: f64) -> Result<f64, DiscError> {
        let left = end - self.time;
        let mut part = 1.0;
        let pace = {
            let prepared = self.gas.prepare();
            let dust = self.dust.as_ref().map_or(f64::INFINITY, |dust| {
                dust.courant(&self.gas, &prepared.velocities)
            });
            prepared.courant.min(dust)
        };
        loop {
            let safe = part * self.fall_step().min(self.limits.courant * pace);
            // Equal steps to the end, up to 10% longer than wanted.
            let count = (left / (1.1 * safe)).ceil().max(1.0);
            let dt = left / count;
            // A step that is refused may still change which copies are here.
            let first = self.gas.own().start;
            let before = self.gas.cells.clone();
            let dust_before = self.dust.as_ref().map(|dust| dust.cells.clone());
            self.kick(0.5 * dt);
            self.turn(0.5 * dt);
            let mut prepared = self.gas.prepare();
            let mut ready = self
                .dust
                .as_ref()
                .map(|dust| dust.prepare(&self.gas, &mut prepared, dt));
            match self.gas.step(&prepared, dt) {
                Ok(moved) => {
                    // As in `system`: the work of gravity on the mass that moved
                    // between cells. The Coriolis force does no work.
                    let floor = self.gas.floor;
                    let pull = &self.pull;
                    self.gas.each(|place, name, cell| {
                        cell.tracers[OWED] += dot(moved.lags[place], pull[name]);
                        settle(floor, cell);
                    });
                    if let (Some(dust), Some(ready)) = (&mut self.dust, &mut ready) {
                        dust.flow(&self.gas, ready, &moved, dt)
                            .map_err(DiscError::Gas)?;
                        dust.drag(&mut self.gas, ready, dt);
                    }
                    self.time = if count == 1.0 { end } else { self.time + dt };
                    return Ok(dt);
                }
                Err(error) => {
                    let old = |cell: usize, own: usize| cell - own + first;
                    let own = self.gas.own().start;
                    self.gas.fill(|cell| before[old(cell, own)]);
                    if let (Some(dust), Some(before)) = (&mut self.dust, dust_before) {
                        let rows = self.gas.rows(|cell| before[old(cell, own)].row());
                        dust.cells = rows.into_iter().map(Grains::from_row).collect();
                    }
                    self.repeated += 1;
                    part *= 0.5;
                    if part < 1e-6 {
                        return Err(DiscError::Gas(error));
                    }
                }
            }
        }
    }
}

/// An isothermal layer at rest between walls at ± `height` / 2, held by the star and
/// by its own gravity. Surface density, speed of sound and Ω are 1, so G = 1 / (π Q).
pub struct Profile {
    step: f64,
    density: Vec<f64>,
}

impl Profile {
    pub fn new(q: f64, height: f64) -> Self {
        const STEPS: usize = 20_000;
        let step = 0.5 * height / STEPS as f64;
        // Outwards from the middle: d ln ρ / dz = -z - 4 π G Σ(z).
        let walk = |middle: f64| {
            let (mut log, mut sum) = (middle.ln(), 0.0_f64);
            let mut density = vec![middle];
            for i in 0..STEPS {
                let z = i as f64 * step;
                let half = log + 0.5 * step * (-z - 4.0 / q * sum);
                let above = sum + 0.5 * step * log.exp();
                log += step * (-(z + 0.5 * step) - 4.0 / q * above);
                sum += step * half.exp();
                density.push(log.exp());
            }
            (density, 2.0 * sum)
        };
        let (mut low, mut high) = (1e-3_f64, 1e3_f64);
        for _ in 0..60 {
            let middle = (low * high).sqrt();
            if walk(middle).1 < 1.0 {
                low = middle;
            } else {
                high = middle;
            }
        }
        let density = walk(low).0;
        Self { step, density }
    }

    /// Density at the height z over the middle plane.
    pub fn at(&self, z: f64) -> f64 {
        let place = (z.abs() / self.step).min(self.density.len() as f64 - 1.001);
        let i = place as usize;
        self.density[i] + (place - i as f64) * (self.density[i + 1] - self.density[i])
    }

    /// Sites of irregular cells of about equal mass, `n` per unit length in the middle
    /// plane. Cells above it are at most `longest` times longer.
    pub fn sites(&self, domain: &Domain, n: f64, longest: f64, seed: u64) -> Vec<Vec3> {
        let (width, middle) = (domain.width, 0.5 * domain.width[2]);
        let mut next = random(seed);
        let mut next = move || next() - 0.5;
        let mut sites = Vec::new();
        let mut z = 0.0;
        while z < middle {
            let size = (self.at(0.0) / self.at(z)).cbrt().min(longest) / n;
            let count = [0, 1].map(|k| (width[k] / size).round().max(4.0));
            let place = z + 0.5 * size;
            for side in [-1.0, 1.0] {
                for i in 0..count[0] as usize {
                    for j in 0..count[1] as usize {
                        let x = [
                            (i as f64 + 0.5 + 0.3 * next()) * width[0] / count[0],
                            (j as f64 + 0.5 + 0.3 * next()) * width[1] / count[1],
                            middle + side * (place + 0.3 * size * next()),
                        ];
                        if x[2] > 0.0 && x[2] < width[2] {
                            sites.push(domain.wrap(x));
                        }
                    }
                }
            }
            z += size;
        }
        sites
    }
}

/// Numbers from 0 to 1 (a linear congruential generator).
pub fn random(seed: u64) -> impl FnMut() -> f64 {
    let mut state = seed;
    move || {
        state = state
            .wrapping_mul(6364136223846793005)
            .wrapping_add(1442695040888963407);
        (state >> 33) as f64 / (1_u64 << 31) as f64
    }
}
