//! Shared-clock galaxy control. Only the gas interval is distributed.
//! Gravity, the outer rollback copy and the checkpoint retain global rows.
use super::{Carried, Kind, System, SystemError, alike, current, noted};
use crate::gas::Motion;
use mhd_parallel::peers::agree;
use sha2::{Digest, Sha256};

fn same(bytes: &[u8]) -> bool {
    let digest: [u8; 32] = Sha256::digest(bytes).into();
    alike(&digest.map(f64::from))
}

impl System {
    /// Restore the same complete galaxy checkpoint on every process.
    /// Check both digests before any collective in the gravity constructor.
    /// The caller can change the number of processes across this boundary.
    pub fn from_divided_field(state: &[u8], companion: &[u8]) -> Result<Self, SystemError> {
        if current().is_none() || !same(state) || !same(companion) {
            return Err(SystemError::Field("different galaxy checkpoint inputs"));
        }
        let field = Carried::from_bytes(companion, state).map_err(SystemError::Field)?;
        let mut system = Self::from_bytes(state, None)
            .map_err(|_| SystemError::Field("invalid galaxy checkpoint"))?;
        system.carried = Some(field);
        if !agree(system.fixed_sources()) {
            return Err(SystemError::Field("unsupported galaxy checkpoint"));
        }
        Ok(system)
    }

    fn fixed_sources(&self) -> bool {
        let gas = &self.gas;
        let n = gas.len();
        let mut names = self.names.clone();
        names.sort_unstable();
        let fixed = self.stars.is_none()
            && self.settings.cell_mass == 0.
            && self.settings.gas_steps > 0
            && self.finest.is_none()
            && self.bodies.iter().all(|body| body.kind != Kind::Hole)
            && self.meals.is_empty()
            && gas.part().is_none()
            && gas.motion == Motion::Flow
            && gas.domain.periodic == [false; 3]
            && gas.domain.shear == Default::default()
            && gas.faint == 0.
            && gas.cool == 0.
            && n > 0
            && names.len() == n
            && self.pull.len() == n
            && names.windows(2).all(|p| p[0] < p[1])
            && gas.cells.iter().all(|q| {
                q.mass.is_finite() && q.mass > 0. && q.thermal().is_finite() && q.thermal() > 0.
            });
        fixed
            && self.carried.as_ref().is_some_and(|field| {
                field.force
                    && field.damped
                    && field.careful
                    && field.grown == 0.
                    && field.mean == [0.; 3]
                    && field.work.is_finite()
                    && field.growth.is_finite()
                    && field.growth >= 0.
                    && field.potential.len() == n
                    && field.potential.as_flattened().iter().all(|v| v.is_finite())
                    && field.heat.as_ref().is_some_and(|heat| {
                        heat.given.is_finite()
                            && heat.given >= 0.
                            && heat.taken.is_finite()
                            && heat.taken >= 0.
                            && heat.energy.len() == n
                            && heat.energy.iter().all(|e| e.is_finite() && *e >= 0.)
                    })
            })
    }

    /// Divide a fixed set of gas cells for a full magnetic flow interval.
    /// All peers must enter together with the same outer state. This path
    /// rejects stellar sources, adaptation, sinks and undamped fields.
    /// The ordinary [Self::step] retains its original restrictions.
    pub fn step_divided_field(&mut self, end: f64) -> Result<f64, SystemError> {
        if current().is_none()
            || !agree(end.is_finite() && end > self.time && self.fixed_sources())
            || !alike(&[end, f64::from(self.deal.united)])
        {
            return Err(SystemError::Field(
                "unsupported divided galaxy field or interval",
            ));
        }
        // Keep the accepted galaxy intact even after a late failure of the
        // acceleration solve. Sources were ruled out before copying anything.
        let mut trial = noted("field rollback copy", || Self {
            settings: self.settings,
            stars: None,
            gas: self.gas.clone(),
            finest: None,
            carried: self.carried.clone(),
            names: self.names.clone(),
            bodies: self.bodies.clone(),
            time: self.time,
            steps: self.steps,
            ledger: self.ledger,
            holes: self.holes,
            meals: Vec::new(),
            pace: self.pace,
            next_name: self.next_name,
            pull: self.pull.clone(),
            potential: self.potential,
            deal: self.deal.clone(),
        });
        noted("field input", || trial.match_boundary())?;
        let dt = trial.advance_interval(end, true)?;
        noted("field output", || trial.match_boundary())?;
        *self = trial;
        Ok(dt)
    }

    fn match_boundary(&mut self) -> Result<(), SystemError> {
        self.unite()?;
        let field = self.carried.as_ref().expect("checked magnetic input");
        let bytes = field.to_bytes(&self.to_bytes());
        if !same(&bytes) || !alike(self.pull.as_flattened()) || !agree(self.fixed_sources()) {
            return Err(SystemError::Field("inconsistent divided galaxy state"));
        }
        Ok(())
    }

    pub(super) fn flow_divided_field(&mut self, dt: f64) -> Result<(), SystemError> {
        self.gas = noted("gas divide", || self.gas.divide())?;
        noted("field divide", || {
            let field = self.carried.as_mut().expect("checked magnetic input");
            field.potential = self.gas.here(&field.potential);
            let heat = field.heat.as_mut().expect("checked heat");
            heat.energy = self.gas.here(&heat.energy);
        });
        noted("divided galaxy flow", || self.flow_here(dt))?;
        // System's gravity and outer sort still consume a complete gas
        // catalogue. Reunite each gas/field pair only here, after the solve.
        noted("field unite", || {
            let field = self.carried.as_mut().expect("checked magnetic input");
            let heat = field.heat.as_mut().expect("checked heat");
            let rows = self.gas.everywhere(|i| {
                let [x, y, z] = field.potential[i];
                [x, y, z, heat.energy[i]]
            });
            (field.potential, heat.energy) =
                rows.into_iter().map(|[x, y, z, e]| ([x, y, z], e)).unzip();
        });
        self.gas = noted("gas unite", || self.gas.unite())?;
        Ok(())
    }
}
