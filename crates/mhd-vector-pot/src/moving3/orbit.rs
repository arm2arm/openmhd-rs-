//! Local orbital sources for flows that do not vary along the orbit.
use super::*;

/// Rotation about z with the background shear `-shear * rate * x` along y.
/// Velocities are deviations from that shear.
///
/// The background also carries every quantity along y. This source leaves that
/// transport out, so it represents a shearing box only for states without
/// variation along y. Those need no shear-periodic boundary.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct OrbitalShear3 {
    /// Angular frequency.
    pub rate: f64,
    /// Logarithmic shear, 3/2 for a Keplerian orbit. Below 2.
    pub shear: f64,
}

impl OrbitalShear3 {
    /// Exact change of a velocity by rotation, tide and background shear.
    pub fn velocity(&self, u: Vec3, duration: f64) -> Vec3 {
        // u_x' = 2 rate u_y and u_y' = (shear - 2) rate u_x.
        let ratio = (2. / (2. - self.shear)).sqrt();
        let (sine, cosine) = (2. * self.rate / ratio * duration).sin_cos();
        [
            cosine.mul_add(u[0], ratio * sine * u[1]),
            cosine.mul_add(u[1], -sine / ratio * u[0]),
            u[2],
        ]
    }

    /// Exact change of the periodic vector potential by the background shear,
    /// up to a gradient. Its curl turns B_x into B_y at `-shear * rate`.
    pub fn potential(&self, a: Vec3, duration: f64) -> Vec3 {
        [
            (self.shear * self.rate * duration).mul_add(a[1], a[0]),
            a[1],
            a[2],
        ]
    }
}

impl PeriodicMhd3 {
    /// Apply the orbital sources between two complete intervals. Mass and
    /// thermal energy stay fixed. The kinetic and magnetic energy they exchange
    /// with the background enter the expected totals.
    pub fn orbit_synchronized_mhd(&mut self, orbit: OrbitalShear3, duration: f64) -> Result<()> {
        if self.dual.is_some()
            || self.epoch.translation.is_some()
            || !duration.is_finite()
            || duration <= 0.
            || !orbit.rate.is_finite()
            || !orbit.shear.is_finite()
            || orbit.shear >= 2.
        {
            return Err("invalid orbital source".into());
        }
        // The shear would turn a mean B_x into a growing mean B_y.
        if self.model.mean_field[0] != 0. {
            return Err("orbital shear requires zero mean field along x".into());
        }
        let mut trial = self.state.clone();
        for cell in &mut trial {
            cell.potential = orbit.potential(cell.potential, duration);
        }
        let b = self
            .epoch
            .magnetic_field(self.model.mean_field, trial.iter().map(|s| s.potential))?;
        let mut source = [0.; 5];
        let mesh = self.epoch.magnetic.samples().mesh();
        for (((cell, metric), &new), &old) in trial
            .iter_mut()
            .zip(mesh.cell_metrics())
            .zip(&b)
            .zip(self.field())
        {
            let q = &mut cell.conserved;
            let mass = q[0];
            let before = [q[1], q[2], q[3]];
            let after = orbit.velocity(before, duration);
            let change = add(after, before.map(|p| -p));
            let work = 0.5
                * (dot(change, add(after, before)) / mass
                    + metric.volume * dot(add(new, old.map(|x| -x)), add(new, old)));
            q[1..4].copy_from_slice(&after);
            q[4] += work;
            source = add(source, [0., change[0], change[1], change[2], work]);
        }
        let expected = add(self.initial_totals, source);
        let scales = conservation_scales(expected)?;
        let closure = self
            .epoch
            .close_with_field(&self.model, &trial, self.origin.position, b)?;
        let staged = self.epoch.stage_geometry(DepartureSide3::Future).rates(
            &trial,
            &closure,
            &self.model,
            &self.velocity,
            self.methods.induction,
            None,
        )?;
        self.state = trial;
        self.closure = closure;
        self.staged = staged;
        self.initial_totals = expected;
        self.budget_scales = scales;
        Ok(())
    }
}
