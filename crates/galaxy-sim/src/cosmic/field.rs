//! Collective opt-in for a field with fixed, persistent gas identities.
use super::{Carried, CosmicError, GravityClock, Universe, current, exchange_sized, peers};

mod checkpoint;

fn valid_clock(clock: GravityClock, dark: usize) -> bool {
    match clock {
        GravityClock::Shared => true,
        GravityClock::Dark(eta, depth) => dark > 0 && eta.is_finite() && eta > 0. && depth <= 16,
        GravityClock::Particles(..) => false,
    }
}

impl Universe {
    /// Attach the same damped magnetic model as the reference gas box. Every
    /// peer supplies its local table including the current gas ghosts.
    /// The initial global gas row is the cell's label, independent of later
    /// Hilbert sorting. Restart via [Self::restore_divided_field].
    pub fn carry_divided(&mut self, field: Carried) -> Result<(), CosmicError> {
        self.carry_divided_with_clock(field, GravityClock::Shared)
    }

    /// Pin the gravity schedule before the first divided magnetic step.
    /// Use [Self::step] for a shared clock, [Self::step_dark_blocks] for
    /// short-range dark gravity. The gas and field always advance together.
    pub fn carry_divided_with_clock(
        &mut self,
        field: Carried,
        clock: GravityClock,
    ) -> Result<(), CosmicError> {
        if !peers::agree(self.steps == 0) {
            return Err(CosmicError::Setup("cannot seed a field after stepping"));
        }
        let ids = self.gas.own().map(|i| self.gas.name(i) as u32).collect();
        self.attach_field(field, ids, clock)
    }

    /// The stable labels of the owned magnetic gas rows in current order.
    /// There is no entry for a ghost.
    pub fn field_ids(&self) -> Option<&[u32]> {
        self.field_ids.as_deref()
    }

    /// Attach rows read from a checkpoint already bound to this gas state.
    /// Validate the complete permutation by routing labels to the ranks
    /// responsible for their original ranges. No rank assembles all IDs.
    pub fn restore_divided_field(
        &mut self,
        field: Carried,
        ids: Vec<u32>,
    ) -> Result<(), CosmicError> {
        self.attach_field(field, ids, GravityClock::Shared)
    }

    fn attach_field(
        &mut self,
        field: Carried,
        ids: Vec<u32>,
        clock: GravityClock,
    ) -> Result<(), CosmicError> {
        let peers = current().ok_or(CosmicError::Setup("missing magnetic peers"))?;
        let (mode, eta, depth) = clock.settings();
        let gas = &self.gas;
        let ready = valid_clock(clock, self.particles())
            && self.divided.is_some()
            && self.sources.is_none()
            && self.carried.is_none()
            && self.field_ids.is_none()
            && self.lightest == 0.
            && self.heaviest == 0.
            && gas.count() > 0
            && gas.domain.shear == Default::default()
            && gas.domain.periodic == [true; 3]
            && gas
                .part()
                .is_some_and(|p| p.bounds().len() == peers.size() + 1)
            && ids.len() == gas.own().len()
            && ids.iter().all(|&id| (id as usize) < gas.count())
            && field.force
            && field.damped
            && field.careful
            && field.potential.len() == gas.len()
            && field.potential.as_flattened().iter().all(|x| x.is_finite())
            && field.heat.as_ref().is_some_and(|h| {
                h.energy.len() == gas.len() && h.energy.iter().all(|&x| x.is_finite() && x >= 0.0)
            });
        if !peers::agree(ready) {
            return Err(CosmicError::Setup(
                "divided field needs fixed, unsheared gas and damped heat",
            ));
        }
        let part = gas.part().unwrap();
        let heat = field.heat.as_ref().unwrap();
        let [x, y, z] = field.mean;
        let controls = [
            x,
            y,
            z,
            field.work,
            field.growth,
            field.grown,
            heat.given,
            heat.taken,
            self.a,
            mode,
            eta,
            f64::from(depth),
        ];
        let valid = controls.iter().all(|v| v.is_finite())
            && heat.given >= 0.0
            && heat.taken >= 0.0
            && field.growth >= 0.0;
        if !peers::agree(valid)
            || !peers::alike(&controls)
            || !peers::alike(&[f64::from_bits(field.linear), f64::from_bits(self.steps)])
        {
            return Err(CosmicError::Setup(
                "different magnetic controls across peers",
            ));
        }
        let mut out = vec![Vec::new(); peers.size()];
        let bounds = part.bounds();
        for &id in &ids {
            let rank = bounds.partition_point(|&b| b <= id as usize) - 1;
            out[rank].push(f64::from(id));
        }
        let own = std::mem::take(&mut out[peers.rank()]);
        let mut check = exchange_sized(&*peers, out).map_err(CosmicError::Gravity)?;
        check[peers.rank()] = own;
        let mut check = check.concat();
        check.sort_unstable_by(f64::total_cmp);
        let first = bounds[peers.rank()];
        if !peers::agree(
            check.len() == ids.len()
                && check
                    .iter()
                    .enumerate()
                    .all(|(i, &id)| id == (first + i) as f64),
        ) {
            return Err(CosmicError::Setup(
                "duplicate or missing magnetic gas labels",
            ));
        }
        let row = |i: usize| {
            let [x, y, z] = field.potential[i];
            [x, y, z, heat.energy[i]]
        };
        let copies = gas.rows(row);
        if !peers::agree(
            copies
                .iter()
                .enumerate()
                .all(|(i, values)| values.map(f64::to_bits) == row(i).map(f64::to_bits)),
        ) {
            return Err(CosmicError::Setup("stale magnetic ghost"));
        }
        self.field_clock = clock;
        self.field_ids = Some(ids);
        self.carried = Some(field);
        Ok(())
    }
}
