//! The least density and temperature of the thin gas around a disc with layers.
use super::{
    CellState3, Conservative, Exchange, GRAIN, Gravity, Mesh, ShearingBox, Snapshot, boost, dot,
    parallel, plus, store::sums, totals,
};

/// Cold gas that falls from a thin atmosphere moves much faster than its sound. Its
/// pressure is then lost in the errors of its energy.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Floor {
    pub density: f64,
    /// Least pressure over density.
    pub temperature: f64,
}

impl Floor {
    /// Lifts the cells that are too thin or too cold. New gas in a thin cell is cold and
    /// follows the flow of the orbits, so that it cannot multiply the heat or the motion
    /// of the gas that it joins. Its mass comes from all cells in proportion. A cell
    /// without any mass stays, so that the step fails.
    fn lift(self, state: &mut [CellState3], mesh: &Mesh, ex: &mut Exchange) {
        let least = self.density * mesh.volume;
        let cold = self.temperature / (mesh.config.gamma - 1.);
        let flow = |i: usize| mesh.auxiliary(mesh.x(i));
        // Mass, momentum and energy without the flow of the orbits
        let own = |i: usize, c: &Conservative| boost(*c, flow(i).map(|v| -v));
        let heat =
            |c: &Conservative| c[4] - 0.5 * dot([c[1], c[2], c[3]], [c[1], c[2], c[3]]) / c[0];
        let low = |c: &Conservative| c[0] > 0. && (c[0] < least || heat(c) < cold * c[0]);
        let [mass, added, count, old] = sums(state.len(), |i| {
            let c = own(i, &state[i].conserved);
            let missing = if low(&c) { (least - c[0]).max(0.) } else { 0. };
            [c[0], missing, f64::from(u8::from(low(&c))), c[4]]
        });
        if count == 0. {
            return;
        }
        let before = totals(state);
        let kept = mass / (mass + added);
        parallel::update_indexed(state, GRAIN, |i, cell| {
            let mut c = own(i, &cell.conserved);
            if low(&c) {
                let missing = (least - c[0]).max(0.);
                c[0] += missing;
                c[4] += cold * missing;
                c[4] += (cold * c[0] - heat(&c)).max(0.);
                cell.conserved = boost(c, flow(i));
            }
            cell.conserved = cell.conserved.map(|v| v * kept);
        });
        let [new] = sums(state.len(), |i| [own(i, &state[i].conserved)[4]]);
        ex.lifted = plus(ex.lifted, 1., plus(totals(state), -1., before));
        ex.lift_energy += new - old;
        ex.moved += added;
    }
}

impl Snapshot {
    pub(super) fn lift(&mut self, mesh: &Mesh) {
        if let Some(floor) = self.floor {
            floor.lift(&mut self.state, mesh, &mut self.exchange);
        }
    }
}

impl ShearingBox {
    /// Keeps the gas of a disc with layers and without a field above a least density and
    /// temperature from now on. What this adds is counted in [`super::Exchange`].
    pub fn set_floor(&mut self, floor: Floor) -> Result<(), String> {
        let s = &self.snapshot;
        let valid = [floor.density, floor.temperature]
            .iter()
            .all(|x| x.is_finite() && *x > 0.);
        let layers = matches!(s.disc.gravity, Gravity::Stratified { .. });
        let field = s.config.mean != [0.; 3]
            || !parallel::all(s.state.len(), |i| s.state[i].potential == [0.; 3]);
        if !valid || !layers || field {
            return Err("a floor needs a disc with layers and without a field".into());
        }
        let mut next = s.copy(&self.mesh.store);
        next.floor = Some(floor);
        next.lift(&self.mesh);
        *self = Self::restore(next)?;
        Ok(())
    }
}
