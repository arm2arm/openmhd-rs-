//! Conservative single-site edits. Build a private epoch and recompute
//! the magnetic field from remapped centroid data before accepting any edit.
use super::*;
use moving_mesh::three_d::fit::{FitOrder3, PointFit3, SampleKey3, StencilSample3};

mod separated;
pub use separated::SeparatedEdits3;

#[derive(Clone, Copy, Debug, Eq, PartialEq)]
pub enum CellAction3 {
    Keep,
    /// Retire this generator, distributing its conserved state to the cells
    /// that claim its former volume.
    Merge,
    /// Retain the owner and insert a new generator at its farthest vertex.
    Split,
}

#[derive(Clone, Debug, PartialEq)]
pub struct CellEdit3 {
    pub action: CellAction3,
    pub target: CellId,
    /// The new or retired site, including its winding in the periodic lift.
    pub site: Generator3,
    pub overlaps: SiteOverlaps3,
    /// Signed change in the five integrated gas components divided by the
    /// original simulation scales, independent of the cumulative budget.
    pub budget: Conservative,
    pub mean_field: Vec3,
    /// The change in integral B²/2. Total gas energy includes this term.
    pub magnetic_energy_change: f64,
    pub min_density: f64,
    pub min_pressure: f64,
}

fn index(g: &ValidatedGeometry3, id: CellId) -> Result<usize> {
    Ok(g.cell_by_id(id).ok_or("lost remap owner")?.index() as usize)
}

fn potentials(c: &CellState3) -> [f64; 4] {
    [c.potential[0], c.potential[1], c.potential[2], c.phi]
}

fn new_potentials(
    old: &ValidatedGeometry3,
    values: &[[f64; 4]],
    new: &ValidatedGeometry3,
    extra: CellRef3,
) -> Result<[f64; 4]> {
    let cell = new.cell(extra)?;
    let center = add(cell.generator.position, cell.centroid_offset);
    let mut samples = Vec::new();
    for f in new.oriented_faces(extra)? {
        let (owner, image) = f
            .incidence
            .neighbour
            .ok_or("periodic remap needs a neighbour")?;
        if owner == cell.generator.id {
            continue;
        }
        let other = &old.cells()[index(old, owner)?];
        let mut d = sub(add(other.generator.position, other.centroid_offset), center);
        // Wrapped offsets determine distances. Trajectory image labels
        // distinguish samples, but may contain many completed box turns.
        let shift = f.shared.right_wrapped_image;
        for (k, v) in d.iter_mut().enumerate() {
            *v += f64::from(f.incidence.sign) * shift.0[k] as f64 * new.domain().width[k];
        }
        samples.push(StencilSample3 {
            key: SampleKey3 { owner, image },
            displacement: d,
            face_area: Some(f.shared.area),
        });
    }
    let fit = PointFit3::build(FitOrder3::Linear, cell.volume, samples)?;
    let indices = fit
        .samples()
        .iter()
        .map(|s| index(old, s.key.owner))
        .collect::<Result<Vec<_>>>()?;
    let mut intercept = [0.; 4];
    for (k, v) in intercept.iter_mut().enumerate() {
        let y = indices.iter().map(|&i| values[i][k]).collect::<Vec<_>>();
        *v = fit.apply(&y)?.value;
    }
    Ok(intercept)
}

fn remap_state(
    sim: &PeriodicMhd3,
    new: &ValidatedGeometry3,
    site: Generator3,
    split: bool,
    overlaps: &SiteOverlaps3,
) -> Result<Vec<CellState3>> {
    let old = sim.geometry();
    let values = sim.cells().iter().map(potentials).collect::<Vec<_>>();
    let mut state = Vec::with_capacity(new.cells().len());
    for cell in new.cells() {
        let id = cell.generator.id;
        let (u, q) = if split && id == site.id {
            let extra = new
                .cell_by_id(id)
                .ok_or("new generator missing from mesh")?;
            ([0.; 5], new_potentials(old, &values, new, extra)?)
        } else {
            let i = index(old, id)?;
            // The generating point, including its image, did not move.
            let delta = sub(cell.centroid_offset, old.cells()[i].centroid_offset);
            let mut q = values[i];
            if delta != [0.; 3] {
                let fit = sim.epoch.magnetic.samples().fit(i)?;
                let gradient = stage::gradients(fit, &values)?;
                for (value, g) in q.iter_mut().zip(gradient) {
                    *value += dot(g, delta);
                }
            }
            (sim.state[i].conserved, q)
        };
        state.push(CellState3 {
            conserved: u,
            potential: [q[0], q[1], q[2]],
            phi: q[3],
        });
    }
    if split {
        let receiver = index(new, site.id)?;
        for row in &overlaps.transfers {
            let donor = index(old, row.owner)?;
            let retained = index(new, row.owner)?;
            let fraction = row.volume / old.cells()[donor].volume;
            if !(0. ..1.).contains(&fraction) || fraction == 0. {
                return Err("unrepresentable split fraction".into());
            }
            let transfer = sim.state[donor].conserved.map(|u| fraction * u);
            state[retained].conserved = sub(state[retained].conserved, transfer);
            state[receiver].conserved = add(state[receiver].conserved, transfer);
        }
    } else {
        let removed = sim.state[index(old, site.id)?].conserved;
        let rows = &overlaps.transfers;
        let total = rows.iter().map(|r| r.volume).sum::<f64>();
        let largest = rows
            .iter()
            .max_by(|a, b| a.volume.total_cmp(&b.volume))
            .ok_or("unclaimed cell")?
            .owner;
        let mut remainder = removed;
        for row in rows.iter().filter(|r| r.owner != largest) {
            let j = index(new, row.owner)?;
            let transfer = removed.map(|u| u * (row.volume / total));
            state[j].conserved = add(state[j].conserved, transfer);
            remainder = sub(remainder, transfer);
        }
        let j = index(new, largest)?;
        state[j].conserved = add(state[j].conserved, remainder);
    }
    Ok(state)
}

fn magnetic_integrals(sim: &PeriodicMhd3) -> (Vec3, f64) {
    let mut b = [0.; 3];
    let mut volume = 0.;
    let mut energy = 0.;
    for (c, &field) in sim.geometry().cells().iter().zip(sim.field()) {
        volume += c.volume;
        b = axpy(b, c.volume, field);
        energy += 0.5 * c.volume * dot(field, field);
    }
    (b.map(|x| x / volume), energy)
}

impl PeriodicMhd3 {
    /// All owners are synchronized at this call. No data are published if
    /// geometry, the linear fit, primitive recovery or either budget fails.
    pub(super) fn trial_site_change(
        &self,
        target: CellId,
        insert: Option<CellId>,
    ) -> Result<(Self, CellEdit3)> {
        let g = self.geometry();
        let owner = g.cell_by_id(target).ok_or("unknown adaptation target")?;
        let mut sites = g.cells().iter().map(|c| c.generator).collect::<Vec<_>>();
        let mut velocity = self.velocity.clone();
        let (action, site) = if let Some(id) = insert {
            let child = g.refinement_site(owner, id)?;
            sites.push(child);
            velocity.insert(id, velocity[&target]);
            (CellAction3::Split, child)
        } else {
            velocity.remove(&target);
            (CellAction3::Merge, sites.remove(owner.index() as usize))
        };
        let epoch = Arc::new(Epoch::new(g.domain(), &sites, &velocity, self.methods)?);
        let new = epoch.support.geometry();
        let overlaps = if insert.is_some() {
            new.site_overlaps(new.cell_by_id(site.id).ok_or("missing new site")?, g)?
        } else {
            g.site_overlaps(owner, new)?
        };
        let state = remap_state(self, new, site, insert.is_some(), &overlaps)?;
        let change = sub(totals(&state), totals(&self.state));
        let budget = std::array::from_fn(|k| change[k] / self.budget_scales[k]);
        if budget.iter().any(|e| !e.is_finite() || e.abs() > 1e-10) {
            return Err("single-site conservation failure".into());
        }
        let field =
            epoch.magnetic_field(self.model.mean_field, state.iter().map(|s| s.potential))?;
        let saved = Continuation {
            time: self.time,
            origin: self.origin,
            gauge_offset: self.gauge_offset,
            initial_totals: self.initial_totals,
            injected_energy: 0.,
        };
        let next = Self::finish_assembly(
            epoch,
            velocity,
            self.model,
            self.methods,
            Some(saved),
            state,
            field,
        )?;
        let (mean_field, after) = magnetic_integrals(&next);
        let magnetic_energy_change = after - magnetic_integrals(self).1;
        if !magnetic_energy_change.is_finite()
            || mean_field
                .iter()
                .zip(self.model.mean_field)
                .any(|(&a, b)| !a.is_finite() || (a - b).abs() > 1e-9 * self.model.field_scale)
        {
            return Err("invalid magnetic remap integrals".into());
        }
        let min_density = next
            .primitives()
            .iter()
            .map(|q| q.density)
            .fold(f64::INFINITY, f64::min);
        let min_pressure = next
            .primitives()
            .iter()
            .map(|q| q.pressure)
            .fold(f64::INFINITY, f64::min);
        let edit = CellEdit3 {
            action,
            target,
            site,
            overlaps,
            budget,
            mean_field,
            magnetic_energy_change,
            min_density,
            min_pressure,
        };
        Ok((next, edit))
    }
}
