//! Potential of either synchronized configuration on the other one's gas
//! cells. The crossed term cancels from the global work but determines its
//! distribution among owners and its split between gas and point motion.
use super::{
    ComovingParticle, Error, ParticleMesh, ValidatedGeometry3, allocate, positive, short_gas,
};

/// Same ordered owners and same particle masses across a moving interval.
/// Gas masses and the validated polyhedra themselves may both change.
#[derive(Clone, Copy)]
pub struct VolumeSnapshot<'a> {
    pub geometry: &'a ValidatedGeometry3,
    pub masses: &'a [f64],
    pub particles: &'a [ComovingParticle],
}

/// Extra gathers for a symmetric difference of the Gaussian split binding.
/// All values omit the cosmological scale factor.
#[derive(Debug, PartialEq)]
pub struct BetweenVolumes {
    /// Entry i is the combined potential at gas cells i from all sources 1−i.
    pub gas: [Vec<f64>; 2],
    /// Full cross energy of gas at i and points at 1−i.
    pub cross: [f64; 2],
    /// Long point-only binding at i, with the point diagonal removed.
    pub point_pm: [f64; 2],
    /// Additional short work, including both crossed gas–point solves.
    pub evaluations: usize,
}

impl ParticleMesh {
    /// Companion to two `treepm_reference` samples, with the same G, split,
    /// refinement and node budget per map. No interpolation of cell centres
    /// or velocities. One additional double gas integral for each (old,new)
    /// pair. The short evaluation limit applies to this entire operation.
    pub fn treepm_between_volumes(
        &self,
        states: [VolumeSnapshot<'_>; 2],
        gravity: f64,
        refinement: u32,
        max_nodes: usize,
        max_evaluations: usize,
    ) -> Result<BetweenVolumes, Error> {
        positive(gravity, "between-volume gravity")?;
        let [a, b] = states;
        let n = a.masses.len();
        let d = a.particles.len();
        if n != b.masses.len()
            || d != b.particles.len()
            || a.geometry
                .cells()
                .iter()
                .zip(b.geometry.cells())
                .any(|(x, y)| x.generator.id != y.generator.id)
            || a.particles
                .iter()
                .zip(b.particles)
                .any(|(x, y)| x.id() != y.id() || x.mass() != y.mass())
        {
            return Err(Error::Invalid("between-volume carrier mismatch"));
        }
        let search = n
            .checked_mul(d)
            .and_then(|v| v.checked_mul(27))
            .and_then(|v| v.checked_add(n))
            .and_then(|v| v.checked_add(d))
            .and_then(|v| v.checked_mul(2))
            .ok_or(Error::Allocation)?;
        let mut left = max_evaluations
            .checked_sub(search)
            .ok_or(Error::Allocation)?;
        let mut maps = [
            self.treepm_volume_long(a.geometry, max_nodes)?,
            self.treepm_volume_long(b.geometry, max_nodes)?,
        ];
        for (map, s) in maps.iter().zip(states) {
            map.validate(s.geometry, s.masses)?;
        }

        // A zero mass row is still a gather target. Reuse the exact same
        // origin, clipping and compensation as in the endpoint forces.
        let mut gas = [Vec::new(), Vec::new()];
        let mut point_pm = [0.; 2];
        let mut cross = [0.; 2];
        let zero = allocate(n, 0.)?;
        for i in [0, 1] {
            let map = &maps[i];
            let target = states[i];
            let points = states[1 - i].particles;
            let short = map.short_cross(
                target.geometry,
                target.masses,
                points,
                gravity,
                refinement,
                left,
            )?;
            left = left
                .checked_sub(short.evaluations)
                .ok_or(Error::Allocation)?;
            let (energy, mut phi) = self.energy_with(
                points,
                gravity,
                |x| map.point_stencil(x),
                &map.rows,
                &zero,
                map.transfer(points),
            )?;
            point_pm[1 - i] = energy.pairs();
            for ((p, m), s) in phi.iter_mut().zip(target.masses).zip(short.gas_potential) {
                *p += s;
                cross[i] += m * *p;
            }
            gas[i] = phi;
        }
        // Move the sparse maps into a single list. No particle rows occur
        // in these two gas-only PM solves.
        let mut rows = std::mem::take(&mut maps[0].rows);
        rows.try_reserve(n).map_err(|_| Error::Allocation)?;
        rows.append(&mut maps[1].rows);
        let mut masses = allocate(rows.len(), 0.)?;
        for i in [0, 1] {
            masses.fill(0.);
            let source = (1 - i) * n;
            masses[source..source + n].copy_from_slice(states[1 - i].masses);
            let (_, phi) = self.energy_with(
                &[],
                gravity,
                |x| maps[i].point_stencil(x),
                &rows,
                &masses,
                maps[i].transfer(&[]),
            )?;
            for (p, s) in gas[i].iter_mut().zip(&phi[i * n..]) {
                *p += s;
            }
        }
        let used = short_gas::between(self, states, gravity, refinement, left, &mut gas)?;
        if gas
            .iter()
            .flatten()
            .chain(&point_pm)
            .chain(&cross)
            .any(|v| !v.is_finite())
        {
            return Err(Error::Nonrepresentable("between-volume potentials"));
        }
        Ok(BetweenVolumes {
            gas,
            cross,
            point_pm,
            evaluations: max_evaluations - left + used,
        })
    }
}
