//! Many splits and merges with one mesh rebuild. The edited regions do not
//! touch, so each surviving cell trades volume with a single added or removed
//! site and the overlap identity of a single edit holds for each of them.
//! Conserved integrals move with their linear profile and the potentials with
//! their quadratic one, both second order in the resulting densities and field.
use super::*;
use std::collections::BTreeSet;

/// The accepted edits of one rebuild.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct SeparatedEdits3 {
    /// Retained owner and new site of every split.
    pub split: Vec<(CellId, CellId)>,
    pub merged: Vec<CellId>,
    /// Requested edits left out because their regions touched another one.
    pub deferred: usize,
    /// Change of the five conserved integrals over the simulation scales.
    pub budget: Conservative,
    /// Change of the integral of B²/2. The total gas energy includes it.
    pub magnetic_energy_change: f64,
    pub mean_field: Vec3,
    pub min_density: f64,
    pub min_pressure: f64,
}

#[derive(Clone, Copy)]
struct Request {
    target: usize,
    child: Option<Generator3>,
}

fn neighbours(g: &ValidatedGeometry3, i: usize) -> Result<Vec<usize>> {
    let mut rows = g.cells()[i]
        .checked_incidences()?
        .iter()
        .map(|inc| index(g, inc.neighbour.ok_or("edits need a periodic mesh")?.0))
        .collect::<Result<Vec<_>>>()?;
    rows.sort_unstable();
    rows.dedup();
    Ok(rows)
}

/// Keep requests in order while all cells within two faces stay untouched.
fn separate(g: &ValidatedGeometry3, wanted: &[(usize, CellAction3)]) -> Result<Vec<usize>> {
    let mut blocked = vec![false; g.cells().len()];
    let mut kept = Vec::new();
    for (k, &(target, _)) in wanted.iter().enumerate() {
        let ring = neighbours(g, target)?;
        if blocked[target] || ring.iter().any(|&i| blocked[i]) {
            continue;
        }
        blocked[target] = true;
        for &i in &ring {
            blocked[i] = true;
            for j in neighbours(g, i)? {
                blocked[j] = true;
            }
        }
        kept.push(k);
    }
    Ok(kept)
}

/// Taylor increment of a quadratic fit at displacement `d` from its centre.
fn increment(jet: &moving_mesh::three_d::fit::ScalarJet3, d: Vec3) -> f64 {
    let second = jet
        .hessian
        .map_or(0., |h| (0..3).map(|k| d[k] * dot(h[k], d)).sum::<f64>());
    dot(jet.gradient, d) + 0.5 * second
}

impl PeriodicMhd3 {
    /// Split and merge the cells named by `select` as far as their regions are
    /// separated, in the order of the largest relative excess that it returns.
    /// `fresh` names new cells. All cells must be synchronized.
    ///
    /// The result is private to the caller. Nothing changes in `self`, also
    /// when the geometry, a budget, a fit or a pressure is rejected.
    pub fn with_separated_edits(
        &self,
        select: impl Fn(&CellGeometry3, &CellState3, &mhd_core::Primitive) -> (CellAction3, f64),
        mut fresh: impl FnMut() -> CellId,
    ) -> Result<Option<(Self, SeparatedEdits3)>> {
        if self.dual.is_some() || self.epoch.translation.is_some() {
            return Err("cell edits need the total energy profile without translation".into());
        }
        let g = self.geometry();
        let mut wanted = Vec::new();
        for (i, ((c, s), p)) in g
            .cells()
            .iter()
            .zip(self.cells())
            .zip(self.primitives())
            .enumerate()
        {
            let (action, excess) = select(c, s, p);
            if !excess.is_finite() {
                return Err("a cell edit needs a finite excess".into());
            }
            if action != CellAction3::Keep {
                wanted.push((excess, i, action));
            }
        }
        if wanted.is_empty() {
            return Ok(None);
        }
        // Cells are stored by persistent ID, which settles equal excesses.
        wanted.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        let wanted: Vec<_> = wanted.into_iter().map(|(_, i, a)| (i, a)).collect();
        let requests = separate(g, &wanted)?
            .into_iter()
            .map(|k| {
                let (target, action) = wanted[k];
                let child = if action == CellAction3::Split {
                    Some(g.rounded_refinement_site(g.cell_ref(target)?, fresh())?)
                } else {
                    None
                };
                Ok(Request { target, child })
            })
            .collect::<Result<Vec<_>>>()?;
        self.edit_together(requests, wanted.len()).map(Some)
    }

    fn edit_together(
        &self,
        mut requests: Vec<Request>,
        wanted: usize,
    ) -> Result<(Self, SeparatedEdits3)> {
        let g = self.geometry();
        // A new cell can reach further than two faces on irregular cells. Then
        // the later one of the two edits waits for another call.
        let (epoch, velocity, regions) = loop {
            let mut velocity = self.velocity.clone();
            let removed: BTreeSet<_> = requests
                .iter()
                .filter(|r| r.child.is_none())
                .map(|r| r.target)
                .collect();
            let mut sites: Vec<_> = (0..g.cells().len())
                .filter(|i| !removed.contains(i))
                .map(|i| g.cells()[i].generator)
                .collect();
            for r in &requests {
                let id = g.cells()[r.target].generator.id;
                if let Some(child) = r.child {
                    sites.push(child);
                    velocity.insert(child.id, velocity[&id]);
                } else {
                    velocity.remove(&id);
                }
            }
            let epoch = Epoch::new(g.domain(), &sites, &velocity, self.methods)?;
            let new = epoch.support.geometry();
            let mut taken = BTreeSet::new();
            let mut regions = Vec::with_capacity(requests.len());
            let mut keep = Vec::with_capacity(requests.len());
            for r in &requests {
                let (mesh, row) = match r.child {
                    Some(child) => (new, index(new, child.id)?),
                    None => (g, r.target),
                };
                let mut region: Vec<_> = neighbours(mesh, row)?
                    .into_iter()
                    .map(|i| mesh.cells()[i].generator.id)
                    .collect();
                region.push(mesh.cells()[row].generator.id);
                let free = region.iter().all(|id| !taken.contains(id));
                if free {
                    taken.extend(region.iter().copied());
                    region.pop();
                    regions.push(region);
                }
                keep.push(free);
            }
            if keep.iter().all(|&k| k) {
                break (epoch, velocity, regions);
            }
            let mut row = keep.into_iter();
            requests.retain(|_| row.next() == Some(true));
        };
        let new = epoch.support.geometry();
        let state = self.moved_state(new, &requests, &regions)?;
        let change = sub(totals(&state), totals(&self.state));
        let budget: Conservative = std::array::from_fn(|k| change[k] / self.budget_scales[k]);
        if budget.iter().any(|e| !e.is_finite() || e.abs() > 1e-10) {
            return Err("cell edits changed a conserved total".into());
        }
        let field =
            epoch.magnetic_field(self.model.mean_field, state.iter().map(|s| s.potential))?;
        let mut edits = SeparatedEdits3 {
            deferred: wanted - requests.len(),
            budget,
            min_density: f64::INFINITY,
            min_pressure: f64::INFINITY,
            ..SeparatedEdits3::default()
        };
        for r in &requests {
            let id = g.cells()[r.target].generator.id;
            match r.child {
                Some(child) => edits.split.push((id, child.id)),
                None => edits.merged.push(id),
            }
        }
        let saved = Continuation {
            time: self.time,
            origin: self.origin,
            gauge_offset: self.gauge_offset,
            initial_totals: self.initial_totals,
            injected_energy: 0.,
        };
        let next = Self::finish_assembly(
            Arc::new(epoch),
            velocity,
            self.model,
            self.methods,
            Some(saved),
            state,
            field,
        )?;
        let (mean_field, energy) = magnetic_integrals(&next);
        edits.mean_field = mean_field;
        edits.magnetic_energy_change = energy - magnetic_integrals(self).1;
        if !edits.magnetic_energy_change.is_finite()
            || (0..3).any(|k| {
                let gap = (mean_field[k] - self.model.mean_field[k]).abs();
                !gap.is_finite() || gap > 1e-9 * self.model.field_scale
            })
        {
            return Err("cell edits changed the mean field".into());
        }
        for q in next.primitives() {
            edits.min_density = edits.min_density.min(q.density);
            edits.min_pressure = edits.min_pressure.min(q.pressure);
        }
        Ok((next, edits))
    }

    /// Jets of the conserved densities and of the potentials of one old cell.
    fn jets(&self, i: usize, gas: &[Conservative], potential: &[[f64; 4]]) -> Result<Jets> {
        let fit = self.epoch.magnetic.samples().fit(i)?;
        let apply = |value: &dyn Fn(usize) -> f64| {
            fit.fit
                .apply(&fit.owners.iter().map(|&j| value(j)).collect::<Vec<_>>())
        };
        let mut gas_jet = Vec::with_capacity(5);
        for k in 0..5 {
            gas_jet.push(apply(&|j| gas[j][k])?);
        }
        let mut potential_jet = Vec::with_capacity(4);
        for k in 0..4 {
            potential_jet.push(apply(&|j| potential[j][k])?);
        }
        Ok(Jets {
            gas: gas_jet,
            potential: potential_jet,
        })
    }

    fn moved_state(
        &self,
        new: &ValidatedGeometry3,
        requests: &[Request],
        regions: &[Vec<CellId>],
    ) -> Result<Vec<CellState3>> {
        const LIMIT: f64 = 1e-10;
        let old = self.geometry();
        let gas: Vec<Conservative> = old
            .cells()
            .iter()
            .zip(&self.state)
            .map(|(c, s)| s.conserved.map(|u| u / c.volume))
            .collect();
        let potential: Vec<_> = self.state.iter().map(potentials).collect();
        let edited: BTreeSet<CellId> = regions.iter().flatten().copied().collect();
        let added: BTreeSet<CellId> = requests.iter().filter_map(|r| Some(r.child?.id)).collect();
        // Cells outside all regions keep their cell and state.
        let mut state = Vec::with_capacity(new.cells().len());
        for cell in new.cells() {
            let id = cell.generator.id;
            if added.contains(&id) {
                state.push(CellState3 {
                    conserved: [0.; 5],
                    potential: [0.; 3],
                    phi: 0.,
                });
                continue;
            }
            let i = index(old, id)?;
            let before = &old.cells()[i];
            if before.generator != cell.generator {
                return Err("a cell edit moved a surviving site".into());
            }
            if !edited.contains(&id) && (cell.volume - before.volume).abs() > LIMIT * before.volume
            {
                return Err("a cell edit reached beyond its region".into());
            }
            state.push(self.state[i]);
        }
        for (r, region) in requests.iter().zip(regions) {
            let mut claimed = 0.;
            let mut shares = Vec::with_capacity(region.len());
            for &id in region {
                let (i, j) = (index(old, id)?, index(new, id)?);
                let (before, after) = (&old.cells()[i], &new.cells()[j]);
                let sign = if r.child.is_some() { 1. } else { -1. };
                let volume = sign * (before.volume - after.volume);
                if !volume.is_finite() || volume < -LIMIT * before.volume {
                    return Err("cells around an edit are not nested".into());
                }
                claimed += volume;
                shares.push((i, j, volume.max(0.)));
            }
            let site = match r.child {
                Some(child) => new.cell(new.cell_by_id(child.id).ok_or("lost new cell")?)?,
                None => &old.cells()[r.target],
            };
            if (claimed - site.volume).abs() > LIMIT * site.volume {
                return Err("the regions of a cell edit do not close".into());
            }
            // Centroid of each neighbour relative to the centroid of the
            // edited cell, in the periodic image that touches it.
            let mesh = if r.child.is_some() { new } else { old };
            let offsets = offsets(mesh, site.generator.id)?;
            let donor = match r.child {
                Some(_) => None,
                None => Some(self.jets(r.target, &gas, &potential)?),
            };
            let mut received = [0.; 5];
            let mut average = [0.; 4];
            for &(i, j, volume) in &shares {
                let (before, after) = (&old.cells()[i], &new.cells()[j]);
                let shift = sub(after.centroid_offset, before.centroid_offset);
                let jets = self.jets(i, &gas, &potential)?;
                // First moment of the traded piece about the donor's centroid.
                let (value, jet, moment) = match &donor {
                    None => (gas[i], &jets.gas, shift.map(|d| -after.volume * d)),
                    Some(d) => {
                        let place = sub(offsets[&before.generator.id], site.centroid_offset);
                        let moment = std::array::from_fn(|k| {
                            after.volume * after.centroid_offset[k]
                                - before.volume * before.centroid_offset[k]
                                + volume * place[k]
                        });
                        (gas[r.target], &d.gas, moment)
                    }
                };
                let piece: Conservative =
                    std::array::from_fn(|k| volume * value[k] + dot(jet[k].gradient, moment));
                let q = &mut state[j];
                if r.child.is_some() {
                    q.conserved = sub(q.conserved, piece);
                    let place = sub(
                        site.centroid_offset,
                        add(offsets[&before.generator.id], before.centroid_offset),
                    );
                    for (k, a) in average.iter_mut().enumerate() {
                        let here = potential[i][k] + increment(&jets.potential[k], place);
                        *a += volume / claimed * here;
                    }
                } else {
                    q.conserved = add(q.conserved, piece);
                }
                received = add(received, piece);
                let mut moved = potential[i];
                for (a, jet) in moved.iter_mut().zip(&jets.potential) {
                    *a += increment(jet, shift);
                }
                q.potential = [moved[0], moved[1], moved[2]];
                q.phi = moved[3];
            }
            if let Some(child) = r.child {
                state[index(new, child.id)?] = CellState3 {
                    conserved: received,
                    potential: [average[0], average[1], average[2]],
                    phi: average[3],
                };
            } else {
                // The pieces close to rounding. The largest takes the rest.
                let &(_, j, _) = shares
                    .iter()
                    .max_by(|a, b| a.2.total_cmp(&b.2))
                    .ok_or("unclaimed cell")?;
                let rest = sub(self.state[r.target].conserved, received);
                state[j].conserved = add(state[j].conserved, rest);
            }
        }
        Ok(state)
    }
}

struct Jets {
    gas: Vec<moving_mesh::three_d::fit::ScalarJet3>,
    potential: Vec<moving_mesh::three_d::fit::ScalarJet3>,
}

/// Displacement from one site to each neighbour in the image that shares a
/// face. One neighbour in two images would leave the pieces ambiguous.
fn offsets(g: &ValidatedGeometry3, id: CellId) -> Result<BTreeMap<CellId, Vec3>> {
    let owner = g.cell_by_id(id).ok_or("lost edited cell")?;
    let here = g.cell(owner)?.generator.position;
    let mut rows = BTreeMap::new();
    for f in g.oriented_faces(owner)? {
        let (other, _) = f.incidence.neighbour.ok_or("edits need a periodic mesh")?;
        let there = g.cells()[index(g, other)?].generator.position;
        let image = f.shared.right_wrapped_image;
        let d = std::array::from_fn(|k| {
            let turns = f64::from(f.incidence.sign) * image.0[k] as f64;
            there[k] - here[k] + turns * g.domain().width[k]
        });
        if other == id || rows.insert(other, d).is_some() {
            return Err("the box is too small for cell edits".into());
        }
    }
    Ok(rows)
}

#[cfg(test)]
mod tests {
    use super::*;
    use mhd_core::IdealGas;
    use moving_mesh::three_d::Boundary3;

    const N: usize = 8;

    fn id(space: u64, i: usize) -> CellId {
        SampleKey3::from_words(space, i as u64, Image3::ZERO).owner
    }

    /// Densities linear and potentials quadratic in the position inside the
    /// unit box, with a jump at its seam.
    fn exact(x: Vec3) -> (Conservative, [f64; 4]) {
        let gas = [
            1. + 0.2 * x[0] - 0.1 * x[1],
            0.1 * x[2],
            0.05 - 0.1 * x[0],
            0.1 * x[1],
            5. + x[0] + 0.5 * x[2],
        ];
        let square = |a: f64| 1e-3 * a * a;
        let potential = [
            square(x[1] - 0.3 * x[2]) + 1e-3 * x[0],
            square(x[2] + 0.2 * x[0]),
            square(x[0] - x[1]),
            square(x[0] + x[1] + x[2]),
        ];
        (gas, potential)
    }

    fn center(c: &CellGeometry3) -> Vec3 {
        add(c.generator.position, c.centroid_offset)
    }

    fn mesh() -> PeriodicMhd3 {
        let sites: Vec<_> = (0..N * N * N)
            .map(|i| {
                let at = [i / (N * N), i / N % N, i % N];
                let wobble = |k: usize| 0.12 * ((i * (k + 3) * 7919) as f64).sin();
                Generator3 {
                    id: id(9, i),
                    position: std::array::from_fn(|k| (at[k] as f64 + 0.5 + wobble(k)) / N as f64),
                    winding: Image3::ZERO,
                }
            })
            .collect();
        PeriodicMhd3::from_conserved_integrals_with_methods(
            Domain3 {
                anchor: [0.; 3],
                width: [1.; 3],
                boundary: Boundary3::Periodic,
            },
            &sites,
            sites.iter().map(|s| (s.id, [0.; 3])).collect(),
            Model3 {
                eos: IdealGas::new(5. / 3.).unwrap(),
                mean_field: [0.1, 0., 0.],
                reference_velocity: [0.; 3],
                field_scale: 1.,
            },
            CoupledMethods3 {
                magnetic: MagneticReconstruction3::PeriodicMetricCompact,
                face: FaceReconstruction3::CompactCellAverages,
                correction: InductionCorrection3::MeshScaledResidualLattice,
                ..CoupledMethods3::default()
            },
            |g, i| {
                let c = g.cell(i)?;
                let (gas, a) = exact(center(c));
                Ok(CellState3 {
                    conserved: gas.map(|u| u * c.volume),
                    potential: [a[0], a[1], a[2]],
                    phi: a[3],
                })
            },
        )
        .unwrap()
    }

    /// Largest differences from the exact profile well inside the box.
    fn error(sim: &PeriodicMhd3) -> [f64; 2] {
        let mut worst = [0_f64; 2];
        for (c, s) in sim.geometry().cells().iter().zip(sim.cells()) {
            let x = center(c);
            if x.iter().any(|&x| (x - 0.5).abs() > 0.2) {
                continue;
            }
            let (gas, a) = exact(x);
            for (u, v) in s.conserved.iter().zip(gas) {
                worst[0] = worst[0].max((u / c.volume - v).abs());
            }
            for (u, v) in potentials(s).iter().zip(a) {
                worst[1] = worst[1].max((u - v).abs());
            }
        }
        worst
    }

    #[test]
    fn edits_keep_linear_densities_and_quadratic_potentials() {
        let sim = mesh();
        let near = |c: &CellGeometry3, x: Vec3| {
            let d = sub(center(c), x);
            dot(d, d) < 0.07 * 0.07
        };
        let mut next = 0;
        let mut fresh = || {
            next += 1;
            id(10, next)
        };
        // One action near the middle and the other at a corner of the box.
        for (inside, outside) in [
            (CellAction3::Split, CellAction3::Merge),
            (CellAction3::Merge, CellAction3::Split),
        ] {
            let pick = |c: &CellGeometry3, _: &CellState3, _: &mhd_core::Primitive| {
                if near(c, [0.4375; 3]) {
                    (inside, 1.)
                } else if near(c, [0.0625; 3]) {
                    (outside, 0.5)
                } else {
                    (CellAction3::Keep, 0.)
                }
            };
            let (out, edits) = sim.with_separated_edits(pick, &mut fresh).unwrap().unwrap();
            assert_eq!((edits.split.len(), edits.merged.len()), (1, 1));
            assert_eq!(out.cells().len(), sim.cells().len());
            assert!(edits.budget.iter().all(|b| b.abs() < 1e-13));
            let [gas, potential] = error(&out);
            assert!(gas < 1e-12 && potential < 1e-14, "{gas:e} {potential:e}");
        }
        assert!(error(&sim).iter().all(|&e| e < 1e-14));
    }

    #[test]
    fn crowded_requests_wait_and_the_totals_stay() {
        let mut sim = mesh();
        let before = totals(&sim.state);
        let mut next = 0;
        let mut fresh = || {
            next += 1;
            id(10, next)
        };
        let mean = 1. / (N * N * N) as f64;
        let mut edited = [0; 2];
        // Merges first, so that the count stays within the default limit.
        for (heavy, light) in [(f64::INFINITY, 0.95), (1.1, 0.)] {
            let pick = |_: &CellGeometry3, s: &CellState3, _: &mhd_core::Primitive| {
                let mass = s.conserved[0] / mean;
                if mass > heavy {
                    (CellAction3::Split, mass)
                } else if mass < light {
                    (CellAction3::Merge, 1. / mass)
                } else {
                    (CellAction3::Keep, 0.)
                }
            };
            let (out, edits) = sim.with_separated_edits(pick, &mut fresh).unwrap().unwrap();
            assert!(edits.deferred > 0);
            edited[0] += edits.split.len();
            edited[1] += edits.merged.len();
            sim = out;
        }
        assert!(edited.iter().all(|&n| n > 1), "{edited:?}");
        assert_eq!(sim.cells().len(), N * N * N + edited[0] - edited[1]);
        let after = totals(&sim.state);
        assert!((0..5).all(|k| (after[k] - before[k]).abs() < 1e-13 * before[4]));
    }
}
