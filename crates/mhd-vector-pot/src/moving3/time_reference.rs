//! Validation-only classical RK4 on the instantaneous spatial equations (S17).
//! Each stage constructs its own geometry, Riemann fluxes and screened solve.
//! No finite-step swept exchange or Heun predictor enters this reference.
use super::*;

struct Derivative {
    cells: Vec<CellState3>,
    bulk: Vec3,
    residual: f64,
}

impl PeriodicMhd3 {
    fn instantaneous_derivative(&self) -> Result<Derivative> {
        let geometry = self.geometry();
        let indices: BTreeMap<_, _> = geometry
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| (c.generator.id, i))
            .collect();
        let (correction, solve) = self.epoch.screen.correction(&self.staged.defect, 1.)?;
        let mut cells: Vec<_> = self
            .staged
            .raw
            .iter()
            .zip(correction)
            .zip(&self.staged.chi)
            .map(|((&raw, response), &phi)| CellState3 {
                conserved: [0.; 5],
                potential: add(raw, response),
                phi,
            })
            .collect();
        for (&key, flux) in &self.staged.face_flux {
            let FaceKey3::Interior { lo, hi, .. } = key else {
                return Err("reference requires periodic interior faces".into());
            };
            if lo != hi {
                let (left, right) = (indices[&lo], indices[&hi]);
                for (k, &f) in flux.iter().take(5).enumerate() {
                    cells[left].conserved[k] -= f;
                    cells[right].conserved[k] += f;
                }
            }
        }
        Ok(Derivative {
            cells,
            bulk: self.closure.bulk,
            residual: solve.true_residual,
        })
    }

    /// Assemble Y0 + interval * sum(weight * dY) at its prescribed geometry.
    /// Every trial uses the same accepted base state, including the wrapped origin.
    fn rk_stage(
        &self,
        sites: &[Generator3],
        interval: f64,
        weights: &[(&Derivative, f64)],
        full_dt: f64,
    ) -> Result<Self> {
        let mut state = BTreeMap::new();
        for (i, (cell, &base)) in self.geometry().cells().iter().zip(&self.state).enumerate() {
            let mut q = [0.; 5];
            let mut a = [0.; 3];
            let mut phi = 0.;
            for &(d, w) in weights {
                q = axpy(q, w, d.cells[i].conserved);
                a = axpy(a, w, d.cells[i].potential);
                phi += w * d.cells[i].phi;
            }
            state.insert(
                cell.generator.id,
                CellState3 {
                    conserved: axpy(base.conserved, interval, q),
                    potential: axpy(base.potential, interval, a),
                    phi: base.phi + interval * phi,
                },
            );
        }
        let bulk = weights
            .iter()
            .fold([0.; 3], |v, &(d, w)| axpy(v, w, d.bulk));
        let domain = self.geometry().domain();
        let continuation = Continuation {
            time: self.time + interval,
            origin: self.origin.shifted(domain, bulk, interval)?,
            gauge_offset: axpy(
                self.gauge_offset,
                interval,
                cross(self.model.reference_velocity, self.model.mean_field),
            ),
            initial_totals: self.initial_totals,
        };
        let next = Self::assemble(
            domain,
            sites,
            self.velocity.clone(),
            self.model,
            self.induction_transport,
            |c| {
                state
                    .get(&c.generator.id)
                    .copied()
                    .ok_or_else(|| "unknown RK4 cell".into())
            },
            Some(continuation),
        )?;
        self.epoch.check_smooth_successor(&next.epoch)?;
        if next.closure.auxiliary.intervals() != self.closure.auxiliary.intervals() {
            return Err("auxiliary root changed at RK4 stage".into());
        }
        if full_dt > next.timestep_limit() {
            return Err("RK4 stage CFL exceeded".into());
        }
        Ok(next)
    }

    /// A same-spatial-ODE time reference for smooth prescribed paths. Returns the
    /// four true screened-rate residuals. Failed intermediate states are discarded.
    pub fn step_rk4_reference(&mut self, dt: f64) -> Result<[f64; 4]> {
        let t = self.time + dt;
        if !dt.is_finite()
            || !t.is_finite()
            || self.time + 0.5 * dt <= self.time
            || self.time + 0.5 * dt >= t
            || dt > self.timestep_limit()
        {
            return Err("invalid RK4 timestep or old-stage CFL exceeded".into());
        }
        let g = self.geometry();
        smooth_path(g, &self.velocity, dt)?;
        let middle = generator_endpoints3(g, &self.velocity, 0.5 * dt)?;
        let end = generator_endpoints3(g, &self.velocity, dt)?;
        let k1 = self.instantaneous_derivative()?;
        let k2 = self
            .rk_stage(&middle, 0.5 * dt, &[(&k1, 1.)], dt)?
            .instantaneous_derivative()?;
        let k3 = self
            .rk_stage(&middle, 0.5 * dt, &[(&k2, 1.)], dt)?
            .instantaneous_derivative()?;
        let k4 = self
            .rk_stage(&end, dt, &[(&k3, 1.)], dt)?
            .instantaneous_derivative()?;
        let next = self.rk_stage(
            &end,
            dt,
            &[
                (&k1, 1. / 6.),
                (&k2, 1. / 3.),
                (&k3, 1. / 3.),
                (&k4, 1. / 6.),
            ],
            dt,
        )?;
        *self = next;
        Ok([k1.residual, k2.residual, k3.residual, k4.residual])
    }
}
