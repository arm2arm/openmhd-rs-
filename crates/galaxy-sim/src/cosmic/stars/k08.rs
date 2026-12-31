//! One central sink in an expanding, source-enabled box. See
//! docs/galaxy/COSMIC_BLACK_HOLE.md for the K08 equations and mesh choices.

use super::{CosmicError, Star, StarConfig, Universe, single_process};
use crate::{
    gas::{Conserved, ENTROPY, Gas, entropy},
    holes::spline,
    vector::{Vec3, dot, norm, scale, shift, sub},
};
use cosmology::ComovingParticle;
use galaxy_ism::constants::{LIGHT, PROTON, THOMSON};
use mhd_parallel::peers::Peers;
use std::f64::consts::PI;

mod divided;

const G: f64 = 6.674_30e-11;
const EFFICIENCY: f64 = 0.1;
const COUPLING: f64 = 0.05;
const BOOST: f64 = 300.0;
const NEIGHBOURS: usize = 40;
const EDDINGTON_SECONDS: f64 = EFFICIENCY * THOMSON * LIGHT / (4.0 * PI * G * PROTON);

/// One preselected halo. The epoch and aperture are explicit input, since
/// K08 does not give a halo finder or a rate for the rapid seed assembly.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct K08Config {
    /// Scale factor at which to begin rapid assembly, after the initial state.
    pub seed_a: f64,
    /// Index into the fixed dark catalogue, used only to locate the seed region.
    pub anchor: usize,
    /// Physical kpc/h around the anchor at seeding and the hole thereafter.
    pub radius_kpc_h: f64,
}

impl K08Config {
    pub(in crate::cosmic) fn validate(
        self,
        start: f64,
        width: f64,
        dark: usize,
        gas: usize,
    ) -> Result<(), CosmicError> {
        if !(start < self.seed_a
            && self.seed_a <= 1.0
            && self.anchor < dark
            && self.radius_kpc_h > 0.0
            && self.radius(self.seed_a) <= 0.5 * width
            && gas > NEIGHBOURS)
        {
            return Err(CosmicError::Setup(
                "K08 needs a future seed epoch, a valid dark index, a physical aperture within half the box and at least 41 gas cells",
            ));
        }
        Ok(())
    }

    pub(in crate::cosmic) fn radius(self, a: f64) -> f64 {
        self.radius_kpc_h / (1000.0 * a)
    }
}

/// The unique central particle. Positions are comoving Mpc/h, velocities
/// are a times peculiar km/s and masses are in 10¹⁰ solar masses/h.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct BlackHole {
    pub position: Vec3,
    pub velocity: Vec3,
    pub mass: f64,
    pub metals: f64,
    /// First endpoint at which the assembled hole and host both qualify.
    /// Accretion and heating start in the following interval.
    pub active_since: Option<f64>,
}

/// Physical quantities sampled before removing gas. Rates are kg/s, with
/// zero rates during seed assembly and the subsequent freeze.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct K08Sample {
    pub host_stars: f64,
    pub radius_kpc_h: f64,
    pub density_kg_m3: f64,
    pub sound_m_s: f64,
    pub bondi_kg_s: f64,
    pub eddington_kg_s: f64,
}

/// Actual transfers. Energies are in box mass × (km/s)². Swallowed energy
/// includes inelastic mixing, excluding the increase in BH kinetic energy.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct HoleBudget {
    pub seeded: f64,
    pub accreted: f64,
    pub heat: f64,
    pub swallowed: f64,
    /// Sum over epochs of a² (heat − swallowed). The gravitational binding
    /// change is included once in the stellar source budget.
    pub scaled_exchange: f64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct K08 {
    pub config: K08Config,
    pub hole: Option<BlackHole>,
    pub sample: K08Sample,
    pub last: HoleBudget,
    pub total: HoleBudget,
}

struct Source<'a> {
    gas: &'a mut Gas,
    stars: &'a [Star],
    peers: Option<&'a dyn Peers>,
}

impl Universe {
    /// Select one central BH for the single-process G3 run. Leaving this
    /// disabled preserves the source-only evolution and checkpoint format.
    pub fn enable_k08(&mut self, config: K08Config) -> Result<(), CosmicError> {
        single_process()?;
        if self.divided.is_some() {
            return Err(CosmicError::Setup("K08 requires an undivided box"));
        }
        let s = self
            .sources
            .as_mut()
            .ok_or(CosmicError::Setup("enable stars before K08"))?;
        if self.steps != 0 || s.k08.is_some() {
            return Err(CosmicError::Setup(
                "K08 can only be enabled once at the start",
            ));
        }
        config.validate(
            self.a,
            self.gas.domain.width[0],
            self.dark.len(),
            self.gas.len(),
        )?;
        s.k08 = Some(K08::new(config));
        Ok(())
    }

    pub fn k08(&self) -> Option<&K08> {
        self.sources()?.k08.as_ref()
    }

    pub fn black_hole(&self) -> Option<&BlackHole> {
        self.k08()?.hole.as_ref()
    }
}

impl K08 {
    /// K08 §2.3, both in units of 10¹⁰ solar masses/h.
    pub const SEED_MASS: f64 = 0.002;
    pub const HOST_MASS: f64 = 1.2;

    /// Standalone source at a preselected halo. The caller supplies the
    /// potential minimum at seeding, the orbit and the source interval.
    /// This does not enable any sources on a [`Universe`].
    pub fn for_box(
        config: K08Config,
        start: f64,
        width: f64,
        dark_count: usize,
        gas_count: usize,
    ) -> Result<Self, CosmicError> {
        if !(start > 0.0 && width.is_finite() && width > 0.0) {
            return Err(CosmicError::Setup("invalid K08 box or start epoch"));
        }
        config.validate(start, width, dark_count, gas_count)?;
        Ok(Self::new(config))
    }

    pub(in crate::cosmic) fn new(config: K08Config) -> Self {
        Self {
            config,
            hole: None,
            sample: K08Sample::default(),
            last: HoleBudget::default(),
            total: HoleBudget::default(),
        }
    }

    pub(in crate::cosmic) fn minimum(
        &self,
        run: &Universe,
        matter: &[ComovingParticle],
        potential: &[f64],
    ) -> Result<Vec3, String> {
        let x = run.dark[self.config.anchor].position;
        let r = self.config.radius(run.a);
        matter
            .iter()
            .zip(potential)
            .filter(|(p, _)| norm(run.gas.domain.nearest_image(sub(p.position(), x))) <= r)
            .min_by(|(_, p), (_, q)| p.total_cmp(q))
            .map(|(p, _)| p.position())
            .ok_or_else(|| "no TreePM samples in the seed region".to_owned())
    }

    pub(super) fn limit(&self, run: &Universe, end: f64) -> Result<f64, CosmicError> {
        let Some(hole) = self.hole else {
            return Ok(end.min(self.config.seed_a));
        };
        if hole.active_since.is_none() {
            return Ok(end);
        }
        // An active explicit step may grow by at most 5% at Eddington.
        // H(a) decreases, so H at the tentative end gives a safe log step.
        let trial = end.min(run.a * run.accuracy.longest.exp());
        let h = run
            .background
            .hubble(trial)
            .map_err(|e| CosmicError::Gravity(e.to_string()))?;
        let dt = 0.05 * EDDINGTON_SECONDS / run.sources().unwrap().config.seconds();
        Ok(end.min(run.a * (dt * h).exp()))
    }

    /// One serial endpoint on an undivided box. Returns whether the gas
    /// or sink mass changed. Gravity and clocks are maintained by the caller.
    pub fn advance(
        &mut self,
        gas: &mut Gas,
        stars: &[Star],
        units: StarConfig,
        a: f64,
        seconds: f64,
        seed_site: Option<Vec3>,
    ) -> Result<bool, CosmicError> {
        single_process()?;
        if gas.part().is_some() || gas.len() <= NEIGHBOURS {
            return Err(CosmicError::Setup(
                "serial K08 needs at least 41 undivided cells",
            ));
        }
        if !stars.iter().all(|s| {
            s.mass.is_finite() && s.mass >= 0.0 && s.position.iter().all(|v| v.is_finite())
        }) {
            return Err(CosmicError::BlackHole("invalid stellar aperture input"));
        }
        // The kernel stages its gas donors. Stage the sink too, so a failed
        // seed or transfer cannot change the direct caller's orbit or budget.
        let mut next = self.clone();
        let changed = next.update(
            Source {
                gas,
                stars,
                peers: None,
            },
            units,
            a,
            seconds,
            seed_site,
        )?;
        *self = next;
        Ok(changed)
    }

    fn update(
        &mut self,
        source: Source<'_>,
        units: StarConfig,
        a: f64,
        seconds: f64,
        seed_site: Option<Vec3>,
    ) -> Result<bool, CosmicError> {
        let Source { gas, stars, peers } = source;
        self.last = HoleBudget::default();
        self.sample = K08Sample::default();
        if a < self.config.seed_a {
            return Ok(false);
        }
        if self.hole.is_none() {
            self.hole = Some(BlackHole {
                position: seed_site.ok_or(CosmicError::BlackHole("missing seed potential"))?,
                velocity: [0.0; 3],
                mass: 0.0,
                metals: 0.0,
                active_since: None,
            });
        }
        let hole = self.hole.as_mut().unwrap();
        let r = self.config.radius(a);
        let masses = stars
            .iter()
            .filter(|s| norm(gas.domain.nearest_image(sub(s.position, hole.position))) <= r)
            .map(|s| s.mass);
        // A single final rounding keeps the activation decision independent
        // of both the ownership layout and the order of local star births.
        let host = divided::host_mass(peers, masses)?;
        self.sample.host_stars = host;
        let active = hole.active_since.is_some();
        if hole.mass < Self::SEED_MASS || active {
            let mut kernel = match peers {
                Some(p) => divided::nearest(p, gas, hole.position)?,
                None => Kernel::nearest(gas, hole.position),
            };
            kernel.sample(gas.gamma, a, units, &mut self.sample)?;
            let desired = if active {
                // K08 uses Bondi, without the isolated model's relative-speed term.
                let mass = hole.mass * units.mass_kg();
                let s = &mut self.sample;
                s.bondi_kg_s =
                    4.0 * PI * BOOST * (G * mass).powi(2) * s.density_kg_m3 / s.sound_m_s.powi(3);
                s.eddington_kg_s = mass / EDDINGTON_SECONDS;
                if !s.bondi_kg_s.is_finite() || !s.eddington_kg_s.is_finite() {
                    return Err(CosmicError::BlackHole("non-finite accretion rate"));
                }
                s.bondi_kg_s.min(s.eddington_kg_s) * seconds / units.mass_kg()
            } else {
                Self::SEED_MASS - hole.mass
            };
            self.last = kernel.transfer(gas.gamma, hole, desired, a, active)?;
            self.total.seeded += self.last.seeded;
            self.total.accreted += self.last.accreted;
            self.total.heat += self.last.heat;
            self.total.swallowed += self.last.swallowed;
            self.total.scaled_exchange += self.last.scaled_exchange;
            if !self.total.values().iter().all(|v| v.is_finite()) {
                return Err(CosmicError::BlackHole("non-finite sink budget"));
            }
            kernel.commit(gas);
        }
        if !active && hole.mass >= Self::SEED_MASS && host >= Self::HOST_MASS {
            hole.active_since = Some(a);
        }
        Ok(self.last.seeded > 0.0 || self.last.accreted > 0.0)
    }
}

impl HoleBudget {
    fn values(&self) -> [f64; 5] {
        [
            self.seeded,
            self.accreted,
            self.heat,
            self.swallowed,
            self.scaled_exchange,
        ]
    }
}

// Staging the 40 cells keeps both paths in the same arithmetic order. No
// gas is written until the whole transfer is valid, including the last row.
struct Donor {
    name: usize,
    square: f64,
    volume: f64,
    cell: Conserved,
    share: f64,
}

struct Kernel {
    radius: f64,
    donors: Vec<Donor>,
}

impl Kernel {
    fn nearest(gas: &Gas, x: Vec3) -> Self {
        // One nearest periodic image per physical cell, including small boxes.
        let mut distances: Vec<_> = (0..gas.len())
            .map(|i| {
                let d = gas.domain.nearest_image(sub(gas.home(i), x));
                (dot(d, d), i)
            })
            .collect();
        let order = |l: &(f64, usize), r: &(f64, usize)| l.0.total_cmp(&r.0).then(l.1.cmp(&r.1));
        let (near, edge, _) = distances.select_nth_unstable_by(NEIGHBOURS, order);
        near.sort_unstable_by(order);
        let radius = edge.0.sqrt().next_up();
        let donors = near
            .iter()
            .map(|&(square, name)| Donor {
                name,
                square,
                volume: gas.mesh.shapes[name].volume,
                cell: gas.cells[name],
                share: 0.0,
            })
            .collect();
        Self { radius, donors }
    }

    fn sample(
        &mut self,
        gamma: f64,
        a: f64,
        units: StarConfig,
        sample: &mut K08Sample,
    ) -> Result<(), CosmicError> {
        let (mut mass, mut volume, mut heat) = (0.0, 0.0, 0.0);
        for donor in &mut self.donors {
            let weight = spline(donor.square.sqrt() / self.radius);
            donor.share = donor.cell.mass * weight;
            mass += donor.share;
            volume += donor.volume * weight;
            heat += donor.cell.thermal() * weight;
        }
        sample.radius_kpc_h = self.radius * a * 1000.0;
        sample.density_kg_m3 = mass / volume * units.mass_kg() / (a * units.length_m()).powi(3);
        // Use the *printed* K08 §2.3 c_s² = P/(γρ), not γP/ρ.
        sample.sound_m_s = ((gamma - 1.0) * heat / (gamma * mass)).sqrt() * 1000.0 / a;
        if ![
            mass,
            volume,
            heat,
            sample.radius_kpc_h,
            sample.density_kg_m3,
            sample.sound_m_s,
        ]
        .iter()
        .all(|&x| x.is_finite() && x > 0.0)
        {
            return Err(CosmicError::BlackHole("invalid gas kernel"));
        }
        for donor in &mut self.donors {
            donor.share /= mass;
        }
        Ok(())
    }

    fn commit(self, gas: &mut Gas) {
        for donor in self.donors {
            // An owner and any local copy install the same final state.
            let index = match gas.part() {
                Some(part) => part.place(donor.name),
                None => Some(donor.name),
            };
            if let Some(i) = index {
                gas.cells[i] = donor.cell;
            }
        }
    }

    fn transfer(
        &mut self,
        gamma: f64,
        hole: &mut BlackHole,
        desired: f64,
        a: f64,
        active: bool,
    ) -> Result<HoleBudget, CosmicError> {
        // Mesh adaptation of K08's whole-particle draw: transfer the conditional
        // mean with one common reduction so no cell gives up more than half.
        let mut take = desired;
        for donor in &self.donors {
            take = take.min(0.5 * donor.cell.mass / donor.share);
        }
        if !(take.is_finite() && take > 0.0 && desired.is_finite()) {
            return Err(CosmicError::BlackHole("invalid requested gas mass"));
        }
        let mass = hole.mass + take;
        if mass == hole.mass {
            return Ok(HoleBudget::default());
        }
        let heat = if active {
            take * COUPLING * EFFICIENCY * (LIGHT / 1000.0).powi(2)
        } else {
            0.0
        };
        let mut momentum = scale(hole.mass, hole.velocity);
        let mut swallowed = 0.0;
        for donor in &self.donors {
            momentum = shift(momentum, take * donor.share, donor.cell.velocity());
        }
        let velocity = scale(1.0 / mass, momentum);
        // Positive, boost-invariant form of the kinetic energy lost to mixing.
        let relative = sub(hole.velocity, velocity);
        swallowed += 0.5 * hole.mass * dot(relative, relative);
        for donor in &mut self.donors {
            let q = &mut donor.cell;
            let share = donor.share;
            let dm = take * share;
            let fraction = dm / q.mass;
            let relative = sub(q.velocity(), velocity);
            swallowed += fraction * q.thermal() + 0.5 * dm * dot(relative, relative);
            hole.metals += fraction * q.tracers[0];
            q.mass -= dm;
            q.momentum = scale(1.0 - fraction, q.momentum);
            q.energy = (1.0 - fraction) * q.energy + share * a * a * heat;
            q.tracers[0] *= 1.0 - fraction;
            q.tracers[1] *= 1.0 - fraction;
            // Deferred gravity work stays in the gas.
            q.tracers[ENTROPY] = entropy(q.thermal(), q.mass, donor.volume, gamma);
            if !(q.mass > q.tracers[1]
                && q.tracers[1] >= 0.0
                && q.thermal() > 0.0
                && q.tracers.iter().all(|v| v.is_finite()))
            {
                return Err(CosmicError::BlackHole("invalid post-accretion cell"));
            }
        }
        if !velocity.iter().all(|v| v.is_finite())
            || !hole.metals.is_finite()
            || !mass.is_finite()
            || !swallowed.is_finite()
            || !heat.is_finite()
        {
            return Err(CosmicError::BlackHole("non-finite sink transfer"));
        }
        hole.mass = mass;
        hole.velocity = velocity;
        Ok(HoleBudget {
            seeded: if active { 0.0 } else { take },
            accreted: if active { take } else { 0.0 },
            heat,
            swallowed: swallowed / (a * a),
            scaled_exchange: a * a * heat - swallowed,
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::{
        cosmic::GAMMA,
        gas::{Motion, Primitive},
        voronoi::Domain,
    };
    use galaxy_types::{CellId, EntityId, ParticleId};

    const UNITS: StarConfig = StarConfig {
        h: 0.678,
        target_mass: 1e-5,
        seed: [0; 32],
        wind: None,
    };
    const A: f64 = 0.1;
    const X: Vec3 = [0.99, 0.125, 0.125];

    fn uniform(sound: f64, boost: f64) -> Gas {
        let sites = (0..64)
            .map(|i| [i % 4, i / 4 % 4, i / 16].map(|x| (x as f64 + 0.5) / 4.0))
            .collect();
        Gas::new(Domain::cube(1.0, true), GAMMA, Motion::Flow, sites, |_| {
            Primitive {
                density: 4.0,
                velocity: [boost + 1.0, -0.5, 0.0],
                pressure: GAMMA * 4.0 * (A * sound / 1000.0).powi(2),
                tracers: [0.001, 0.25, 0.0, 0.0],
            }
        })
        .unwrap()
    }

    fn active(boost: f64) -> K08 {
        let mut model = K08::new(K08Config {
            seed_a: A,
            anchor: 0,
            radius_kpc_h: 5.0,
        });
        model.hole = Some(BlackHole {
            position: X,
            velocity: [boost - 2.0, 0.0, 0.0],
            mass: K08::SEED_MASS,
            metals: 0.0,
            active_since: Some(A),
        });
        model.total.seeded = K08::SEED_MASS;
        model
    }

    fn close(got: f64, expected: f64) {
        assert!(
            (got - expected).abs() <= 2e-11 * expected.abs(),
            "{got:e} vs {expected:e}"
        );
    }

    #[test]
    fn rates_and_feedback_match_both_physical_limits() {
        let m = 0.002 * UNITS.mass_kg();
        let rho = 4.0 * UNITS.mass_kg() / (A * UNITS.length_m()).powi(3);
        let edd = 4.0 * PI * G * m * PROTON / (0.1 * THOMSON * LIGHT);
        for sound in [1000.0_f64, 50000.0] {
            let bondi = 4.0 * PI * 300.0 * (G * m).powi(2) * rho / sound.powi(3);
            assert_eq!(bondi > edd, sound == 1000.0);
            let mut reference = None;
            for boost in [0.0, 3.0] {
                let mut gas = uniform(sound, boost);
                let mut model = active(boost);
                let initial = gas.total();
                let p = model.hole.unwrap();
                let seconds = 1e13;
                model
                    .advance(&mut gas, &[], UNITS, A, seconds, None)
                    .unwrap();
                let q = model.hole.unwrap();
                let s = model.sample;
                let b = model.last;
                close(s.sound_m_s, sound);
                close(s.density_kg_m3, rho);
                close(s.bondi_kg_s, bondi);
                close(s.eddington_kg_s, edd);
                close(b.accreted, bondi.min(edd) * seconds / UNITS.mass_kg());
                close(b.heat, 0.005 * b.accreted * 299792.458_f64.powi(2));
                close(q.mass, p.mass + b.accreted);
                close(q.metals, b.accreted * 0.001);
                let end = gas.total();
                close(end.mass + q.mass, initial.mass + p.mass);
                close(end.tracers[0] + q.metals, initial.tracers[0]);
                close(end.tracers[1] + 0.25 * b.accreted, initial.tracers[1]);
                for i in 0..2 {
                    close(
                        end.momentum[i] + q.mass * q.velocity[i],
                        initial.momentum[i] + p.mass * p.velocity[i],
                    );
                }
                let kinetic = |p: BlackHole| 0.5 * p.mass * dot(p.velocity, p.velocity);
                close(
                    end.energy + kinetic(q),
                    initial.energy + kinetic(p) + A * A * (b.heat - b.swallowed),
                );
                if let Some((rate, swallowed)) = reference {
                    close(s.bondi_kg_s, rate);
                    close(b.swallowed, swallowed);
                }
                reference = Some((s.bondi_kg_s, b.swallowed));
            }
        }
    }

    #[test]
    fn periodic_host_threshold_latches_without_backdating_heat() {
        let mut gas = uniform(1000.0, 0.0);
        let mut model = K08::new(active(0.0).config);
        let star = |x, mass| Star {
            position: [x, X[1], X[2]],
            velocity: [0.0; 3],
            mass,
            metals: 0.0,
            thermal: 0.0,
            birth_a: A,
            birth_seconds: 1.0,
            step: 1,
            id: ParticleId::new(EntityId::new(0, 128)),
            parent: CellId::new(EntityId::new(0, 0)),
        };
        let initial = gas.cells.clone();
        model
            .advance(&mut gas, &[star(0.5, 2.0)], UNITS, A, 1e10, Some(X))
            .unwrap();
        assert_eq!(model.sample.host_stars, 0.0);
        assert_eq!(model.last.heat, 0.0);
        assert!(gas.cells[0].mass < initial[0].mass && gas.cells[3].mass < initial[3].mass);
        let frozen = gas.cells.clone();
        for (i, mass) in [1.19, 1.2].into_iter().enumerate() {
            let a = A + 0.001 * (i + 1) as f64;
            model
                .advance(&mut gas, &[star(0.01, mass)], UNITS, a, 1e10, None)
                .unwrap();
            assert_eq!(model.hole.unwrap().active_since, (i == 1).then_some(a));
            assert_eq!(model.last, HoleBudget::default());
            assert_eq!(gas.cells, frozen);
        }
        model
            .advance(&mut gas, &[], UNITS, A + 0.003, 1e10, None)
            .unwrap();
        assert!(model.last.accreted > 0.0 && model.last.heat > 0.0);
    }

    #[test]
    fn insufficient_gas_limits_all_transfers_and_delays_activation() {
        let mut gas = uniform(1000.0, 0.0);
        let mut model = K08::new(active(0.0).config);
        for q in &mut gas.cells {
            q.mass *= 1e-5;
            q.energy *= 1e-5;
            q.momentum = scale(1e-5, q.momentum);
            q.tracers[0] *= 1e-5;
            q.tracers[1] *= 1e-5;
        }
        let before = gas.total().mass;
        model
            .advance(&mut gas, &[], UNITS, A, 1e10, Some(X))
            .unwrap();
        assert!(model.last.seeded > 0.0 && model.last.seeded < K08::SEED_MASS);
        assert!(model.hole.unwrap().active_since.is_none());
        close(gas.total().mass + model.last.seeded, before);
        let least = gas
            .cells
            .iter()
            .map(|q| q.mass)
            .fold(f64::INFINITY, f64::min);
        close(least, 0.5 * before / 64.0);
        let mut active = active(0.0);
        let before = gas.total().mass;
        active.advance(&mut gas, &[], UNITS, A, 1e22, None).unwrap();
        close(gas.total().mass + active.last.accreted, before);
        close(
            active.last.heat,
            0.005 * active.last.accreted * 299792.458_f64.powi(2),
        );
    }

    #[test]
    fn late_time_step_respects_physical_eddington_clock() {
        use crate::cosmic::{Accuracy, Dark};
        use cosmology::FlatLambdaCdm;

        let background = FlatLambdaCdm::new(100., 1., 43.018_708_368_144_7).unwrap();
        let accuracy = Accuracy {
            mesh: 32,
            softening: 0.01,
            opening: 0.3,
            longest: 0.02,
            fall: 0.01,
            courant: 0.3,
            gas_steps: 4,
            cool: 100.0,
        };
        let gas = uniform(1000.0, 0.0);
        let dark = vec![Dark {
            mass: background.mean_density_today() - gas.total().mass,
            position: X,
            velocity: [0.0; 3],
        }];
        let mut run = Universe::new(background, accuracy, 0.8, gas, dark).unwrap();
        run.enable_stars(UNITS).unwrap();
        let mut model = active(0.0);
        let end = model.limit(&run, 1.0).unwrap();
        // Independent integral dt = da / (a H) for Einstein-de Sitter.
        let seconds = (end.powf(1.5) - run.a.powf(1.5)) * (2.0 / 300.0) * UNITS.length_m() / 1000.0;
        let growth = seconds * 4.0 * PI * G * PROTON / (0.1 * THOMSON * LIGHT);
        assert!((0.048..=0.05).contains(&growth), "{growth}");
        assert_eq!(model.limit(&run, 0.800001).unwrap(), 0.800001);
        model.hole.as_mut().unwrap().active_since = None;
        assert_eq!(model.limit(&run, 1.0).unwrap(), 1.0);
    }

    #[test]
    fn eddington_growth_converges_at_first_order() {
        let mut gas = uniform(1000.0, 0.0);
        let bath = gas.cells.clone();
        let exact = K08::SEED_MASS * 0.2_f64.exp();
        let mut previous = None;
        for n in [8, 16, 32] {
            let mut model = active(0.0);
            for _ in 0..n {
                gas.cells.clone_from(&bath);
                model
                    .advance(
                        &mut gas,
                        &[],
                        UNITS,
                        A,
                        0.2 * EDDINGTON_SECONDS / f64::from(n),
                        None,
                    )
                    .unwrap();
                assert!(model.sample.bondi_kg_s > model.sample.eddington_kg_s);
            }
            let error = 1.0 - model.hole.unwrap().mass / exact;
            println!("steps {n} relative error {error:.12e}");
            assert!(error > 0.0);
            if let Some(last) = previous {
                assert!((1.9..2.1).contains(&(last / error)));
            }
            previous = Some(error);
        }
    }

    #[test]
    fn divided_empty_owners_match_serial_including_cap() {
        use mhd_parallel::peers::local;
        let initial = uniform(1000.0, 3.0);
        let mut serial = uniform(1000.0, 3.0);
        let mut expected = active(3.0);
        let intervals = [1e13, 1e44];
        for seconds in intervals {
            assert!(
                expected
                    .advance(&mut serial, &[], UNITS, A, seconds, None)
                    .unwrap()
            );
        }
        for size in [1, 3, 5] {
            let outcomes = local::run(size, |_| {
                let mut gas = initial.divide().unwrap();
                let mut sink = active(3.0);
                for seconds in intervals {
                    assert!(
                        sink.advance_divided(&mut gas, &[], UNITS, A, seconds, None)
                            .unwrap()
                    );
                }
                (sink, gas)
            });
            assert_eq!(
                outcomes.iter().filter(|(_, g)| g.own().is_empty()).count(),
                size - 1
            );
            for (sink, gas) in outcomes {
                assert_eq!(sink, expected);
                for (i, q) in gas.cells.iter().enumerate() {
                    assert_eq!(*q, serial.cells[gas.name(i)]);
                }
            }
        }
    }

    #[test]
    fn rejected_serial_seed_preserves_the_sink_and_can_retry() {
        let mut model = K08::new(active(0.).config);
        let mut gas = uniform(1000., 0.);
        let good = gas.cells.clone();
        for cell in &mut gas.cells {
            cell.energy = -1.;
        }
        let rejected = gas.cells.clone();
        let before = model.clone();
        let error = model
            .advance(&mut gas, &[], UNITS, A, 1e10, Some(X))
            .unwrap_err();
        assert_eq!(error, CosmicError::BlackHole("invalid gas kernel"));
        assert_eq!(gas.cells, rejected);
        assert_eq!(model, before);
        gas.cells = good;
        assert!(
            model
                .advance(&mut gas, &[], UNITS, A, 1e10, Some(X))
                .unwrap()
        );
        assert_eq!(model.hole.unwrap().mass, K08::SEED_MASS);
    }

    #[test]
    fn host_rounding_activates_at_the_same_boundary_on_every_layout() {
        use mhd_parallel::peers::local;
        let config = active(0.).config;
        let tiny = f64::EPSILON / 4.;
        let masses = [K08::HOST_MASS.next_down(), tiny, tiny, tiny];
        assert!(masses.iter().sum::<f64>() < K08::HOST_MASS);
        let stars: Vec<_> = masses
            .into_iter()
            .enumerate()
            .map(|(i, mass)| Star {
                position: X,
                velocity: [0.; 3],
                mass,
                metals: 0.,
                thermal: 0.,
                birth_a: A,
                birth_seconds: 1.,
                step: 1,
                id: ParticleId::new(EntityId::new(0, 128 + i as u64)),
                parent: CellId::new(EntityId::new(0, i as u64)),
            })
            .collect();
        let initial = uniform(1000., 0.);
        let mut gas = uniform(1000., 0.);
        let mut serial = K08::new(config);
        serial
            .advance(&mut gas, &stars, UNITS, A, 1e10, Some(X))
            .unwrap();
        assert_eq!(serial.sample.host_stars, K08::HOST_MASS);
        assert_eq!(serial.hole.unwrap().active_since, Some(A));
        assert_eq!(serial.last.heat, 0.);
        for size in [1, 3, 5] {
            for sink in local::run(size, |rank| {
                let mut gas = initial.divide().unwrap();
                let mut model = K08::new(config);
                let local_stars: Vec<_> = stars.iter().copied().skip(rank).step_by(size).collect();
                model
                    .advance_divided(&mut gas, &local_stars, UNITS, A, 1e10, Some(X))
                    .unwrap();
                model
            }) {
                assert_eq!(sink, serial);
            }
        }
    }

    #[test]
    fn divided_rejection_is_collective_and_atomic() {
        use mhd_parallel::peers::local;
        let initial = uniform(1000.0, 0.0);
        let results = local::run(3, |rank| {
            let mut gas = initial.divide().unwrap();
            let mut sink = active(0.0);
            let before = sink.clone();
            let cells = gas.cells.clone();
            let different =
                sink.advance_divided(&mut gas, &[], UNITS, A + 0.01 * rank as f64, 1e13, None);
            let rejected = different.is_err() && gas.cells == cells && sink == before;
            if let Some(i) = gas.own().next() {
                gas.cells[i].tracers[1] = 2.0 * gas.cells[i].mass;
            }
            let cells = gas.cells.clone();
            let invalid = sink.advance_divided(&mut gas, &[], UNITS, A, 1e13, None);
            let rejected = rejected && invalid.is_err() && gas.cells == cells && sink == before;
            // The serial API must not silently take a distributed path.
            let denied = sink.advance(&mut gas, &[], UNITS, A, 1e13, None);
            rejected && denied.is_err() && gas.cells == cells && sink == before
        });
        assert!(results.into_iter().all(|ok| ok));
    }
}
