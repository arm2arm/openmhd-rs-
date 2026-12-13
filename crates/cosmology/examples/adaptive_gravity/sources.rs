//! Fixed number of PM quadrature sites, shared among the changing gas
//! cells in this small control only. Keep the PM self term associated
//! with its original quadrature site, even when a cell is split.
use super::*;
use galaxy_types::CellId;
use mhd_vector_pot::moving3::{CellAction3, CellEdit3};
use std::collections::BTreeMap;

pub type Before = BTreeMap<CellId, (f64, Vec3)>;

pub fn before(gas: &PeriodicMhd3) -> Before {
    gas.geometry()
        .cells()
        .iter()
        .zip(gas.cells())
        .map(|(c, u)| {
            let x = std::array::from_fn(|k| {
                c.generator.position[k] + c.centroid_offset[k] + c.generator.winding.0[k] as f64
            });
            (c.generator.id, (u.conserved[0], x))
        })
        .collect()
}

#[derive(Clone)]
pub struct Sources {
    x: [Vec3; N],
    // Row i is the fraction of cell i's mass assigned to each PM site.
    rows: BTreeMap<CellId, [f64; N]>,
}

impl Sources {
    pub fn new(gas: &PeriodicMhd3) -> Result<Self> {
        let mut x = [[0.; 3]; N];
        let mut rows = BTreeMap::new();
        let initial = before(gas);
        if initial.len() != N {
            return Err("expected original gas catalog".into());
        }
        for (i, (id, (_, p))) in initial.into_iter().enumerate() {
            if id.entity() != EntityId::new(40, i as u64) {
                return Err("unexpected initial carrier".into());
            }
            let mut row = [0.; N];
            row[i] = 1.;
            rows.insert(id, row);
            x[i] = p;
        }
        Ok(Self { x, rows })
    }

    fn masses(&self, state: &Before) -> Result<[f64; N]> {
        let mut mass = [0.; N];
        if state.len() != self.rows.len() {
            return Err("source count mismatch".into());
        }
        for (id, (m, _)) in state {
            let row = self.rows.get(id).ok_or("missing source fractions")?;
            if row.iter().any(|&v| !v.is_finite() || v < 0.)
                || (row.iter().sum::<f64>() - 1.).abs() > 1e-12
            {
                return Err("invalid mass fractions".into());
            }
            for (a, w) in mass.iter_mut().zip(row) {
                *a += m * w;
            }
        }
        if mass.iter().any(|&v| !v.is_finite() || v <= 0.) {
            return Err("invalid carrier mass".into());
        }
        Ok(mass)
    }

    pub fn update(&mut self, old: &Before, new: &PeriodicMhd3, edit: &CellEdit3) -> Result<()> {
        let original = self.masses(old)?;
        let state = before(new);
        let id = edit.site.id;
        match edit.action {
            CellAction3::Split => {
                let mut row = [0.; N];
                for entry in &edit.overlaps.transfers {
                    let donor = entry.owner;
                    let fraction = (old[&donor].0 - state[&donor].0) / state[&id].0;
                    for (a, w) in row.iter_mut().zip(self.rows[&donor]) {
                        *a += fraction * w;
                    }
                }
                self.rows.insert(id, row);
            }
            CellAction3::Merge => {
                let retired = self.rows.remove(&id).ok_or("unknown retiring owner")?;
                for entry in &edit.overlaps.transfers {
                    let recipient = entry.owner;
                    let retained = old[&recipient].0 / state[&recipient].0;
                    let row = self.rows.get_mut(&recipient).ok_or("missing recipient")?;
                    for (a, w) in row.iter_mut().zip(retired) {
                        *a = retained * *a + (1. - retained) * w;
                    }
                }
            }
            CellAction3::Keep => return Err("expected an edit".into()),
        }
        let maximum = original
            .into_iter()
            .zip(self.masses(&state)?)
            .map(|(a, b)| (a - b).abs())
            .fold(0., f64::max);
        if maximum > 1e-13 {
            return Err("edit changed PM deposition".into());
        }
        Ok(())
    }

    /// During a hydro window only, advect the quadrature sites with the
    /// opening-mass weighted displacement of their contributing cells.
    pub fn drift(&mut self, old: &Before, new: &PeriodicMhd3) -> Result<()> {
        let mass = self.masses(old)?;
        let state = before(new);
        for (id, (m, p)) in old {
            let (_, q) = state.get(id).ok_or("catalog changed during hydro")?;
            for (j, &w) in self.rows[id].iter().enumerate() {
                if w == 0. {
                    continue;
                }
                for k in 0..3 {
                    self.x[j][k] += (m * w / mass[j]) * (q[k] - p[k]);
                }
            }
        }
        Ok(())
    }

    pub fn particles(&self, gas: &PeriodicMhd3) -> Result<Vec<Particle>> {
        let mass = self.masses(&before(gas))?;
        self.x
            .iter()
            .enumerate()
            .map(|(j, p)| {
                Ok(Particle::from_canonical_momentum(
                    ParticleId::new(EntityId::new(40, j as u64)),
                    mass[j],
                    p.map(|v| v.rem_euclid(1.)),
                    [0.; 3],
                )?)
            })
            .collect()
    }

    /// Gather with the transpose of the linear deposition operator.
    pub fn gather(&self, gas: &PeriodicMhd3, field: &[Vec3]) -> Result<Vec<Vec3>> {
        if field.len() != N {
            return Err("wrong number of PM forces".into());
        }
        gas.geometry()
            .cells()
            .iter()
            .map(|c| {
                let row = self.rows.get(&c.generator.id).ok_or("unmapped force")?;
                Ok(std::array::from_fn(|k| {
                    row.iter().zip(field).map(|(w, g)| w * g[k]).sum()
                }))
            })
            .collect()
    }

    pub fn encode(&self, w: &mut Encoder) {
        for v in &self.x {
            w.floats(v);
        }
        w.usize(self.rows.len());
        for (id, row) in &self.rows {
            w.u64(id.entity().namespace());
            w.u64(id.entity().counter());
            w.floats(row);
        }
    }

    pub fn decode(r: &mut Decoder<'_>, gas: &PeriodicMhd3) -> Result<Self> {
        let mut x = [[0.; 3]; N];
        for v in &mut x {
            *v = r.floats()?;
        }
        if x.iter().flatten().any(|v| !v.is_finite()) || r.usize()? != gas.cells().len() {
            return Err("invalid PM checkpoint".into());
        }
        let mut rows = BTreeMap::new();
        for c in gas.geometry().cells() {
            let id = EntityId::new(r.u64()?, r.u64()?);
            if id != c.generator.id.entity() {
                return Err("checkpoint owner mismatch".into());
            }
            rows.insert(c.generator.id, r.floats()?);
        }
        let map = Self { x, rows };
        map.masses(&before(gas))?;
        Ok(map)
    }
}
