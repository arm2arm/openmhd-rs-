//! Area means and finite-window energy accounting for a cooled Keplerian sheet, or for
//! the vertical integrals of a disc with layers.
//! See benchmarks/discs/sheet-stress/PROTOCOL.md for the stress conventions.
//! Sampling performs a fresh gravity solve and leaves the evolution untouched.

use super::{Config, Disc, Gravity, POLAR, ShearingBox, Sum, Transport, dot, plus};
use std::f64::consts::PI;

/// Outward flux of azimuthal momentum, in surface pressure units.
#[derive(Clone, Copy, Debug)]
pub struct Stress {
    pub reynolds: f64,
    pub maxwell: f64,
    pub gravity: f64,
    /// Minus the xy component of the solver's full-velocity viscous tensor.
    pub viscous: f64,
}

impl Stress {
    pub fn total(self) -> f64 {
        self.reynolds + self.maxwell + self.gravity + self.viscous
    }
}

/// One accepted step boundary. Densities, stresses and energies, including cumulative
/// cooling, are per unit area. The Q of a disc with layers uses the mean speed of sound
/// by mass. Kinetic energy excludes the affine grid velocity.
#[derive(Clone, Copy, Debug)]
pub struct Sample {
    setup: (Config, Disc, Transport),
    pub time: f64,
    pub density: f64,
    pub pressure: f64,
    pub toomre: f64,
    pub stress: Stress,
    pub kinetic: f64,
    pub magnetic: f64,
    pub potential: f64,
    pub cooled: f64,
}

impl Sample {
    /// Riols & Latter (2016), Eqs. 9–10, with the physical outgoing viscous flux, and
    /// Riols, Latter & Paardekooper (2017), Eqs. 12–14, for a disc with layers.
    pub fn measure(sim: &ShearingBox) -> Result<Self, String> {
        let s = sim.snapshot();
        let c = s.config;
        let (g, layers) = match s.disc.gravity {
            Gravity::Sheet(g) => (g, false),
            Gravity::Stratified { g, .. } if g > 0. => (g, true),
            _ => return Err("stress requires the gravity of a sheet or of layers".into()),
        };
        if c.orbit.shear != 1.5 || s.disc.beta.is_none() {
            return Err("stress requires a beta-cooled Keplerian sheet".into());
        }
        let mesh = sim.mesh();
        let gas = sim.primitives()?;
        let area = c.lengths[0] * c.lengths[1];
        let field = mesh.pull(s.disc, &s.state)?.ok_or("missing sheet field")?;
        let shear = c.shear();
        let nu = s.transport.viscosity;
        let velocity = |i: usize| {
            let frame = mesh.auxiliary(mesh.position(i)[0]);
            plus(gas[i].velocity, -1., frame)
        };
        let mut sums = [Sum::default(); 8];
        for (i, p) in gas.iter().enumerate() {
            let u = velocity(i);
            let b = p.magnetic;
            let rho = p.density;
            let viscous = if nu == 0. {
                0.
            } else {
                let d = mesh.gradient(i, POLAR, velocity);
                nu * rho * (shear - d[0][1] - d[1][0])
            };
            let values = [
                rho,
                p.pressure,
                (c.gamma * p.pressure / rho).sqrt() * if layers { rho } else { 1. },
                rho * u[0] * u[1],
                -b[0] * b[1],
                viscous,
                0.5 * rho * dot(u, u),
                0.5 * dot(b, b),
            ];
            for (sum, value) in sums.iter_mut().zip(values) {
                sum.add(value);
            }
        }
        let [
            density,
            pressure,
            sound,
            reynolds,
            maxwell,
            viscous,
            kinetic,
            magnetic,
        ] = sums.map(|v| c.lengths[2] * v.total() / gas.len() as f64);
        let sound = if layers { sound / density } else { sound };
        let sample = Self {
            setup: (c, s.disc, s.transport),
            time: s.time,
            density,
            pressure,
            toomre: sound * c.orbit.rate / (PI * g * density),
            stress: Stress {
                reynolds,
                maxwell,
                viscous,
                // For the sheet kernel, dW/dt at fixed masses equals
                // S times the vertically integrated gravity stress times area.
                gravity: field.shear_power / (shear * area),
            },
            kinetic,
            magnetic,
            potential: field.energy / area,
            cooled: s.exchange.cooled / area,
        };
        sample.validate()?;
        Ok(sample)
    }

    pub fn alpha(self) -> f64 {
        2. * self.stress.total() / (3. * self.setup.0.gamma * self.pressure)
    }

    pub fn energy(self) -> f64 {
        self.pressure / (self.setup.0.gamma - 1.) + self.kinetic + self.magnetic + self.potential
    }

    fn validate(self) -> Result<(), String> {
        if self.time >= 0.
            && self.time.is_finite()
            && self.density > 0.
            && self.density.is_finite()
            && self.pressure > 0.
            && self.toomre > 0.
            && self.toomre.is_finite()
            && self.kinetic >= 0.
            && self.magnetic >= 0.
            && self.cooled >= 0.
            && self.cooled.is_finite()
            && self.energy().is_finite()
            && self.alpha().is_finite()
        {
            Ok(())
        } else {
            Err("invalid sheet stress sample".into())
        }
    }
}

/// Time means over the supplied interval. Rates are per area per unit time.
/// Stationarity and convergence must be tested separately.
#[derive(Clone, Copy, Debug)]
pub struct Window {
    pub stress: Stress,
    pub pressure: f64,
    pub toomre: f64,
    /// Mean of instantaneous alpha.
    pub alpha: f64,
    /// Ratio of time-averaged stress and pressure times 2/(3 gamma).
    pub pressure_weighted_alpha: f64,
    /// Prediction for a stationary sheet whose shear work balances cooling.
    pub equilibrium_alpha: f64,
    pub shear_power: f64,
    /// Mean pressure divided by (gamma - 1) and the cooling time.
    pub cooling_law: f64,
    /// Difference of the actual cumulative losses divided by elapsed time.
    pub cooling: f64,
    pub storage: f64,
    /// Storage plus cooling minus shear power. Includes time quadrature error.
    pub residual: f64,
}

impl Window {
    /// Trapezoidal time average on strictly increasing, possibly uneven samples.
    /// Include both endpoints. Accumulated losses may only increase.
    pub fn average(rows: &[Sample]) -> Result<Self, String> {
        let [first, .., last] = rows else {
            return Err("a stress window needs at least two samples".into());
        };
        let mut prev = None;
        for row in rows {
            row.validate()?;
            if row.setup != first.setup
                || prev.is_some_and(|p: &Sample| row.time <= p.time || row.cooled < p.cooled)
            {
                return Err("inconsistent sheet configuration, time or cooling history".into());
            }
            prev = Some(row);
        }
        let duration = last.time - first.time;
        let mean = |read: fn(Sample) -> f64| {
            let mut sum = Sum::default();
            for pair in rows.windows(2) {
                let (a, b) = (pair[0], pair[1]);
                sum.add((b.time - a.time) * (0.5 * read(a) + 0.5 * read(b)));
            }
            sum.total() / duration
        };
        let (config, disc, _) = first.setup;
        let beta = disc.beta.ok_or("missing cooling time")?;
        let gamma = config.gamma;
        let stress = Stress {
            reynolds: mean(|s| s.stress.reynolds),
            maxwell: mean(|s| s.stress.maxwell),
            gravity: mean(|s| s.stress.gravity),
            viscous: mean(|s| s.stress.viscous),
        };
        let pressure = mean(|s| s.pressure);
        let shear_power = config.shear() * stress.total();
        let cooling = (last.cooled - first.cooled) / duration;
        let storage = (last.energy() - first.energy()) / duration;
        let out = Self {
            stress,
            pressure,
            toomre: mean(|s| s.toomre),
            alpha: mean(Sample::alpha),
            pressure_weighted_alpha: 2. * stress.total() / (3. * gamma * pressure),
            equilibrium_alpha: 4. / (9. * gamma * (gamma - 1.) * beta),
            shear_power,
            cooling_law: config.orbit.rate * pressure / ((gamma - 1.) * beta),
            cooling,
            storage,
            residual: storage + cooling - shear_power,
        };
        if [
            pressure,
            out.toomre,
            out.alpha,
            out.pressure_weighted_alpha,
            out.equilibrium_alpha,
            out.cooling_law,
            out.residual,
        ]
        .into_iter()
        .all(f64::is_finite)
        {
            Ok(out)
        } else {
            Err("nonfinite sheet stress window".into())
        }
    }
}
