//! Validation-only classical RK4 on the instantaneous spatial equations (S17).
//! Each stage constructs its own geometry, Riemann fluxes and screened solve.
//! No finite-step swept exchange or Heun predictor enters this reference.
use super::*;

struct Derivative {
    cells: Vec<CellState3>,
    bulk: Vec3,
    residual: f64,
    magnetic_power: Vec<Vec3>,
    volume_rate: Vec<f64>,
}

/// Four independent stage residuals and RK4 integrals of the geometry, raw
/// potential and screened-projection magnetic powers in geometry cell order.
#[derive(Debug)]
pub struct PartitionQuadrature3 {
    pub residuals: [f64; 4],
    pub transfers: Vec<Vec3>,
}

impl PeriodicMhd3 {
    fn magnetic_channel_power(&self, correction: &[Vec3]) -> Result<Vec<Vec3>> {
        let geometry = self.geometry();
        let motion = self.epoch.rates.cells_and_faces();
        let a: Vec<_> = self.state.iter().map(|v| v.potential).collect();
        let geometric = self
            .epoch
            .op
            .apply(&self.epoch.support, &self.epoch.rates, &a)?;
        let raw = self.epoch.op.field().apply(&self.staged.raw)?;
        let projected = self.epoch.op.field().apply(correction)?;
        geometry
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| {
                let b = self.field()[i];
                let volume_rate = motion.cell(geometry.cell_ref(i)?)?.volume_rate;
                let power = [
                    0.5 * volume_rate * dot(b, b) + c.volume * dot(b, geometric[i]),
                    c.volume * dot(b, raw[i]),
                    c.volume * dot(b, projected[i]),
                ];
                if !power.iter().all(|v| v.is_finite()) {
                    return Err("nonfinite RK4 magnetic power".into());
                }
                Ok(power)
            })
            .collect()
    }

    fn instantaneous_derivative<const PARTITION: bool, const BALANCED: bool>(
        &self,
    ) -> Result<Derivative> {
        let geometry = self.geometry();
        let indices: BTreeMap<_, _> = geometry
            .cells()
            .iter()
            .enumerate()
            .map(|(i, c)| (c.generator.id, i))
            .collect();
        let (correction, solve) = self.epoch.screen.correction(&self.staged.defect, 1.)?;
        let magnetic_power = if PARTITION {
            self.magnetic_channel_power(&correction)?
        } else {
            Vec::new()
        };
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
        let volume_rate = if BALANCED {
            let motion = self.epoch.rates.cells_and_faces();
            (0..cells.len())
                .map(|i| Ok(motion.cell(geometry.cell_ref(i)?)?.volume_rate))
                .collect::<Result<Vec<_>>>()?
        } else {
            Vec::new()
        };
        Ok(Derivative {
            volume_rate,
            cells,
            bulk: self.closure.bulk,
            residual: solve.true_residual,
            magnetic_power,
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
        uniform: Option<&Conservative>,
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
            let quadrature_volume = uniform.map_or(0., |_| {
                interval
                    * weights
                        .iter()
                        .map(|(d, w)| w * d.volume_rate[i])
                        .sum::<f64>()
            });
            state.insert(
                cell.generator.id,
                (
                    cell.volume,
                    quadrature_volume,
                    CellState3 {
                        conserved: axpy(base.conserved, interval, q),
                        potential: axpy(base.potential, interval, a),
                        phi: base.phi + interval * phi,
                    },
                ),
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
            |c| {
                let &(base_volume, quadrature_volume, mut trial) =
                    state.get(&c.generator.id).ok_or("unknown RK4 cell")?;
                if let Some(mean) = uniform {
                    // Classical RK4 in Q_i - U* V_i. All stages use the same
                    // U*. On a closed box the reinserted volume defects sum to zero.
                    let defect = (c.volume - base_volume) - quadrature_volume;
                    trial.conserved = axpy(trial.conserved, defect, *mean);
                }
                Ok(trial)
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
        Ok(self.advance_rk4::<false, false>(dt)?.residuals)
    }

    /// Integrate the instantaneous product-rule channels at each of the four
    /// independent geometries while advancing the same semidiscrete state.
    pub fn step_rk4_partition_reference(&mut self, dt: f64) -> Result<PartitionQuadrature3> {
        self.advance_rk4::<true, false>(dt)
    }

    /// Integrate extensive perturbations about the conserved box-average gas.
    /// This form satisfies geometric conservation at each RK4 intermediate state.
    pub fn step_rk4_gcl_reference(&mut self, dt: f64) -> Result<[f64; 4]> {
        Ok(self.advance_rk4::<false, true>(dt)?.residuals)
    }

    /// The same geometry-balanced stages with four-stage magnetic power integration.
    pub fn step_rk4_gcl_partition_reference(&mut self, dt: f64) -> Result<PartitionQuadrature3> {
        self.advance_rk4::<true, true>(dt)
    }

    fn advance_rk4<const PARTITION: bool, const BALANCED: bool>(
        &mut self,
        dt: f64,
    ) -> Result<PartitionQuadrature3> {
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
        let uniform = if BALANCED {
            let volume: f64 = g.domain().width.into_iter().product();
            let mean = self.initial_totals.map(|x| x / volume);
            if !mean.into_iter().all(f64::is_finite) {
                return Err("nonfinite RK4 reference density".into());
            }
            Some(mean)
        } else {
            None
        };
        smooth_path(g, &self.velocity, dt)?;
        let middle = generator_endpoints3(g, &self.velocity, 0.5 * dt)?;
        let end = generator_endpoints3(g, &self.velocity, dt)?;
        let k1 = self.instantaneous_derivative::<PARTITION, BALANCED>()?;
        let k2 = self
            .rk_stage(&middle, 0.5 * dt, &[(&k1, 1.)], dt, uniform.as_ref())?
            .instantaneous_derivative::<PARTITION, BALANCED>()?;
        let k3 = self
            .rk_stage(&middle, 0.5 * dt, &[(&k2, 1.)], dt, uniform.as_ref())?
            .instantaneous_derivative::<PARTITION, BALANCED>()?;
        let k4 = self
            .rk_stage(&end, dt, &[(&k3, 1.)], dt, uniform.as_ref())?
            .instantaneous_derivative::<PARTITION, BALANCED>()?;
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
            uniform.as_ref(),
        )?;
        let mut transfers = Vec::with_capacity(k1.magnetic_power.len());
        for (((a, b), c), d) in k1
            .magnetic_power
            .iter()
            .zip(k2.magnetic_power)
            .zip(k3.magnetic_power)
            .zip(k4.magnetic_power)
        {
            let integral: Vec3 =
                std::array::from_fn(|j| (dt / 6.) * (a[j] + 2. * b[j] + 2. * c[j] + d[j]));
            if !integral.iter().all(|v| v.is_finite()) {
                return Err("nonfinite magnetic power quadrature".into());
            }
            transfers.push(integral);
        }
        *self = next;
        Ok(PartitionQuadrature3 {
            residuals: [k1.residual, k2.residual, k3.residual, k4.residual],
            transfers,
        })
    }
}
