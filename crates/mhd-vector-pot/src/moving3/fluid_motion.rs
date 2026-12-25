//! Choose the generator velocity from the accepted gas on each macro step.
//! A trial owns its entire affine path. No velocity is changed mid-sweep.
use super::*;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum MeshMotion3 {
    /// Retain the supplied affine trajectory, including rigid translation.
    Prescribed,
    /// Independently advect every generator and run predictive Lloyd iterations.
    Fluid(LloydConfig3),
    /// On a product grid project the flow onto one normal velocity per
    /// coordinate plane. This is a separate symmetry-constrained control.
    Planes(LloydConfig3),
}

pub(super) fn gas_motion(eos: IdealGas, q: &mhd_core::Primitive) -> GasMotion3 {
    GasMotion3 {
        velocity: q.velocity,
        sound_speed: (eos.gamma() * q.pressure / q.density).sqrt(),
    }
}

impl MeshMotion3 {
    pub(super) fn check_interval(self, time: f64, duration: f64) -> Result<()> {
        self.check()?;
        if !duration.is_finite()
            || duration <= 0.
            || time + duration <= time
            || !(time + duration).is_finite()
        {
            return Err("invalid moving interval".into());
        }
        Ok(())
    }

    pub(super) fn check(self) -> Result<()> {
        if let Self::Fluid(config) | Self::Planes(config) = self
            && config
                .sound_speed_fraction
                .is_some_and(|x| !(0. ..=1.).contains(&x))
        {
            return Err(LloydError3::InvalidSoundSpeedFraction.into());
        }
        Ok(())
    }
}

fn plane_means(g: &ValidatedGeometry3, flow: &mut BTreeMap<CellId, GasMotion3>) {
    for k in 0..3 {
        let mut sums = BTreeMap::new();
        for c in g.cells() {
            let key = c.generator.position[k].to_bits();
            let (total, volume) = sums.entry(key).or_insert((0., 0.));
            *total += c.volume * flow[&c.generator.id].velocity[k];
            *volume += c.volume;
        }
        for c in g.cells() {
            let (u, w) = sums[&c.generator.position[k].to_bits()];
            flow.get_mut(&c.generator.id).unwrap().velocity[k] = u / w;
        }
    }
}

impl PeriodicMhd3 {
    /// Prepare a private, fully restaged state. The accepted extensive
    /// integrals, auxiliary origin, mean field and generator IDs are retained.
    /// Use the same duration for prediction and for the ensuing interval.
    pub fn motion_trial(&self, motion: MeshMotion3, duration: f64) -> Result<Self> {
        self.motion_trial_with(
            motion,
            duration,
            |domain, sites| Ok(Epoch::support_at(domain, sites)?.geometry().into()),
            |velocity| self.restage_motion(velocity),
        )
    }

    pub(super) fn restage_motion(&self, velocity: BTreeMap<CellId, Vec3>) -> Result<Self> {
        let sites = self
            .geometry()
            .cells()
            .iter()
            .map(|c| c.generator)
            .collect::<Vec<_>>();
        self.rebuild_for_velocity(&sites, velocity)
    }

    /// The caller can supply a collective tessellator for Lloyd prediction.
    /// No MPI handle is passed to the parallel centroid correction.
    pub(super) fn motion_trial_with(
        &self,
        motion: MeshMotion3,
        duration: f64,
        rebuild: impl FnMut(Domain3, &[Generator3]) -> std::result::Result<LloydCentroids3, LloydError3>,
        restage: impl FnOnce(BTreeMap<CellId, Vec3>) -> Result<Self>,
    ) -> Result<Self> {
        self.motion_trial_using(
            motion,
            duration,
            |g, gas, config| predict_lloyd_velocities3(g, gas, duration, config, rebuild),
            restage,
        )
    }

    pub(super) fn motion_trial_using(
        &self,
        motion: MeshMotion3,
        duration: f64,
        predict: impl FnOnce(
            &ValidatedGeometry3,
            &BTreeMap<CellId, GasMotion3>,
            LloydConfig3,
        ) -> std::result::Result<BTreeMap<CellId, Vec3>, LloydError3>,
        restage: impl FnOnce(BTreeMap<CellId, Vec3>) -> Result<Self>,
    ) -> Result<Self> {
        motion.check_interval(self.time, duration)?;
        if self.dual.is_some() || self.epoch.translation.is_some() {
            return Err("moving intervals require total energy and an unsplit chart".into());
        }
        let g = self.geometry();

        let config = match motion {
            MeshMotion3::Prescribed => {
                // No Riemann or geometry work is needed to fork an unchanged
                // path. Share the immutable geometry and copy the live rates.
                return Ok(Self {
                    model: self.model,
                    methods: self.methods,
                    epoch: Arc::clone(&self.epoch),
                    velocity: self.velocity.clone(),
                    state: self.state.clone(),
                    closure: self.closure.clone(),
                    staged: self.staged.clone(),
                    initial_totals: self.initial_totals,
                    budget_scales: self.budget_scales,
                    time: self.time,
                    origin: self.origin,
                    gauge_offset: self.gauge_offset,
                    dual: None,
                    earlier: self.earlier.clone(),
                    stationary_sweeps: None,
                });
            }
            MeshMotion3::Fluid(config) | MeshMotion3::Planes(config) => config,
        };
        let mut gas: BTreeMap<_, _> = g
            .cells()
            .iter()
            .zip(&self.closure.gas)
            .map(|(c, q)| (c.generator.id, gas_motion(self.model.eos, q)))
            .collect();
        let planes = matches!(motion, MeshMotion3::Planes(_));
        if planes {
            if !self.epoch.support.is_cartesian_product() {
                return Err("coordinate-plane motion requires a product grid".into());
            }
            plane_means(g, &mut gas);
        }
        let velocity = if planes {
            // Each coordinate in a tensor product has its own 1D Voronoi
            // centroid. Correct entire planes together. A common per-axis
            // bound limits the vector correction even for unequal c_s.
            let cap = config.sound_speed_fraction.map_or(f64::INFINITY, |s| {
                s * gas
                    .values()
                    .map(|v| v.sound_speed)
                    .fold(f64::INFINITY, f64::min)
                    / 3_f64.sqrt()
            });
            let initial = gas
                .iter()
                .map(|(&id, q)| (id, q.velocity))
                .collect::<BTreeMap<_, _>>();
            let mut w = initial.clone();
            for _ in 0..config.iterations {
                let predicted = generator_endpoints3(g, &w, duration)?;
                let end = Epoch::support_at(g.domain(), &predicted)?;
                for c in end.geometry().cells() {
                    let id = c.generator.id;
                    gas.get_mut(&id)
                        .ok_or("lost generator in plane prediction")?
                        .velocity = axpy(w[&id], 1. / duration, c.centroid_offset);
                }
                plane_means(g, &mut gas);
                for (&id, v) in &mut w {
                    *v = std::array::from_fn(|k| {
                        let u = initial[&id][k];
                        u + (gas[&id].velocity[k] - u).clamp(-cap, cap)
                    });
                }
            }
            smooth_path(g, &w, duration)?;
            w
        } else {
            predict(g, &gas, config)?
        };
        restage(velocity)
    }

    /// Synchronized fluid-driven ALE. Certify the full path and publish
    /// only after geometry, induction, CFL and budgets all succeed.
    pub fn step_with_motion(
        &mut self,
        motion: MeshMotion3,
        dt: f64,
        max_images: usize,
    ) -> Result<StepReport3> {
        let mut trial = self.motion_trial(motion, dt)?;
        let report = trial.step_with_certified_predictor(dt, max_images)?.0;
        *self = trial;
        Ok(report)
    }

    /// Velocity of the accepted affine path in stable owner order.
    pub fn generator_velocities(&self) -> &BTreeMap<CellId, Vec3> {
        &self.velocity
    }
}
