//! Synchronized expansion source using the comoving convention in
//! benchmarks/cosmology/magnetic-expansion/PROTOCOL.md. This independent
//! convention leaves the Appendix A pressure, source and cleaning questions open.

use super::{Continuation, PeriodicMhd3, Result};
use mhd_core::dot;
use std::sync::Arc;

impl PeriodicMhd3 {
    /// Apply just the scale-factor source from positive `a` to positive `b`.
    /// The caller advances the drift clock dτ = dt/a² separately and stores
    /// the expansion phase and scale factor in its own checkpoint metadata.
    ///
    /// The experiment uses ρc = a³ρ, q = a v_pec, P* = a⁵P, B* = √a Bc,
    /// A* = √a Ac and φ* = a^(3/2) φc, with Bc = a²B and Ac = aA.
    /// Hold ρc, q and material energy fixed. Reconstruct the new magnetic
    /// energy from the scaled periodic potential and harmonic field. Return
    /// the independently integrated signed work (b−a) ∫|Bc|²/2 d³x, in
    /// total E* units. This also increments the expected conservation budget.
    ///
    /// Only fixed generators, no split translation, zero reference velocity,
    /// γ = 5/3 and the total-energy closure are supported. A rejected trial
    /// leaves the complete accepted state unchanged. Neither a source nor
    /// its inverse advances the solver time, geometry or auxiliary origin.
    pub fn expand_fixed_mhd(&mut self, a: f64, b: f64) -> Result<f64> {
        if !self.supports_expansion() || self.velocity.values().any(|w| *w != [0.; 3]) {
            return Err("expansion needs fixed, zero-frame, gamma=5/3 total-energy MHD".into());
        }
        self.expand_instantaneous(a, b)
    }

    /// Apply [`Self::expand_fixed_mhd`]'s source between complete, globally
    /// synchronized moving intervals. Use the accepted volumes and curl at
    /// this boundary. Neither generators nor their velocities dx/dτ change
    /// during the source. The next interval can retain the prescribed path
    /// or choose a new one with [`Self::step_with_motion`].
    ///
    /// Requires an unsplit chart, zero reference velocity, γ = 5/3 and
    /// total-energy closure. The caller owns the scale factor, phase and
    /// drift clock. Return the signed energy increment on success and leave
    /// the accepted state intact on rejection.
    pub fn expand_synchronized_mhd(&mut self, a: f64, b: f64) -> Result<f64> {
        if !self.supports_expansion() {
            return Err("expansion needs unsplit, zero-frame, gamma=5/3 total-energy MHD".into());
        }
        self.expand_instantaneous(a, b)
    }

    fn supports_expansion(&self) -> bool {
        self.dual.is_none()
            && self.epoch.translation.is_none()
            && self.model.reference_velocity == [0.; 3]
            && self.model.eos.gamma() == 5. / 3.
    }

    fn expand_instantaneous(&mut self, a: f64, b: f64) -> Result<f64> {
        if !(a.is_finite() && b.is_finite() && a > 0. && b > 0.) {
            return Err("scale factors must be positive and finite".into());
        }
        if a == b {
            return Ok(0.);
        }
        let scale = (b / a).sqrt();
        let scalar = scale.powi(3);
        if !scalar.is_finite() || scalar <= 0. {
            return Err("unrepresentable expansion ratio".into());
        }
        let mut model = self.model;
        // Recover the comoving harmonic flux at the old epoch first.
        // Repeated products of rounded scale ratios drift even for an
        // exactly representable constant Bc such as the axial strip guide.
        let old_root = a.sqrt();
        let new_root = b.sqrt();
        model.mean_field = model.mean_field.map(|v| (v / old_root) * new_root);
        Self::validate_initial_model(self.geometry().domain(), &model)?;
        let mut state = self.state.clone();
        for row in &mut state {
            row.potential = row.potential.map(|v| scale * v);
            row.phi *= scalar;
            if !row.phi.is_finite() || row.potential.iter().any(|v| !v.is_finite()) {
                return Err("nonfinite expansion potential or scalar".into());
            }
        }
        let field = self
            .epoch
            .magnetic_field(model.mean_field, state.iter().map(|s| s.potential))?;

        // Integrate the old magnetic energy in deterministic cell order.
        // The source budget must not absorb a curl or energy closure error.
        let (mut magnetic, mut correction) = (0., 0.);
        for (i, row) in state.iter_mut().enumerate() {
            let half_volume = 0.5 * self.geometry().cells()[i].volume;
            let old = half_volume * dot(self.field()[i], self.field()[i]);
            let new = half_volume * dot(field[i], field[i]);
            row.conserved[4] = (row.conserved[4] - old) + new;
            let term = old - correction;
            let next = magnetic + term;
            correction = (next - magnetic) - term;
            magnetic = next;
        }
        let work = ((b - a) / a) * magnetic;
        let mut expected = self.initial_totals;
        expected[4] += work;
        let saved = Continuation {
            time: self.time,
            origin: self.origin,
            gauge_offset: self.gauge_offset,
            initial_totals: expected,
            injected_energy: 0.,
        };
        // Use the native restart checks and recompute all accepted rates on
        // the existing geometry. The fixed field_scale remains the original
        // scale for the mean-field guard.
        let mut next = Self::finish_assembly(
            Arc::clone(&self.epoch),
            self.velocity.clone(),
            model,
            self.methods,
            Some(saved),
            state,
            field,
        )?;
        if self
            .primitives()
            .iter()
            .zip(next.primitives())
            .any(|(old, new)| (new.pressure / old.pressure - 1.).abs() >= 1e-10)
        {
            return Err("expansion lost material pressure precision".into());
        }
        // Projection starting vectors use the same spatial operator and
        // stationary sweep catalogues depend only on the preserved epoch.
        next.earlier = self.earlier.take();
        next.stationary_sweeps = self.stationary_sweeps.take();
        *self = next;
        Ok(work)
    }
}
