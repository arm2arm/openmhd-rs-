//! Space-time geometry for a dyadic window with unchanged face incidence.
//! Advance the volume and oriented area measures on every common tick.
//! Faces have their own integration intervals, so correcting the volume alone
//! would leave a spurious pressure force in a uniform flow on a rotating face.
use super::*;

#[derive(Clone, Copy, Default)]
struct Measure {
    area: Vec3,
    volume: f64,
}

#[derive(Clone, Copy)]
struct Sample {
    geometry: Measure,
    average: Conservative,
    tensor: [Conservative; 3],
}

fn physical_flux(u: Conservative, q: mhd_core::Primitive, k: usize) -> Conservative {
    let v = q.velocity;
    let b = q.magnetic;
    let pt = q.pressure + 0.5 * dot(b, b);
    let mut f = u.map(|x| v[k] * x);
    for a in 0..3 {
        f[a + 1] -= b[k] * b[a];
    }
    f[k + 1] += pt;
    f[4] += pt * v[k] - dot(b, v) * b[k];
    f
}

impl Sample {
    fn new(
        epoch: &Epoch,
        rates: &Rates,
        closure: &Closure,
        j: usize,
        stencil: Option<&stage::stencil::Stencil>,
    ) -> Result<Self> {
        let g = epoch.support.geometry();
        let f = &g.faces()[j];
        let volume = epoch
            .magnetic
            .rates
            .cells_and_faces()
            .face(g.face_ref(j)?)?
            .volume_flux;
        let l = stage::stencil::slot(stencil, f.left as usize);
        let r = stage::stencil::slot(
            stencil,
            f.right.ok_or("moving face lacks periodic neighbour")? as usize,
        );
        let values =
            |i: usize| -> Conservative { std::array::from_fn(|k| rates.average_rows[i][k]) };
        let mean = |a, b| add(a, b).map(|v| 0.5 * v);
        Ok(Self {
            geometry: Measure {
                area: f.normal.map(|x| f.area * x),
                volume,
            },
            average: mean(values(l), values(r)),
            tensor: std::array::from_fn(|k| {
                mean(
                    physical_flux(values(l), closure.gas[l], k),
                    physical_flux(values(r), closure.gas[r], k),
                )
            }),
        })
    }

    fn correction(&self, integral: Measure, dt: f64) -> Conservative {
        // The sampled Riemann flux already contains A.F - w_n A U.
        // Supply only the difference to the integrated measures.
        let mut delta = self
            .average
            .map(|u| u * (dt * self.geometry.volume - integral.volume));
        for k in 0..3 {
            delta = axpy(
                delta,
                integral.area[k] - dt * self.geometry.area[k],
                self.tensor[k],
            );
        }
        delta
    }
}

pub(super) struct MovingMetric {
    pub(super) epoch: Arc<Epoch>,
    indexed: bool,
    pub(super) synchronous_planes: bool,
    integrals: Vec<Measure>,
    samples: Vec<Sample>,
    pub(super) max_gcl: f64,
}

impl MovingMetric {
    pub(super) fn new(
        sim: &PeriodicMhd3,
        width: f64,
        budget: usize,
        synchronous_planes: bool,
    ) -> Result<Self> {
        let indexed = sim.check_smooth_interval(width, Some(budget))?;
        let n = sim.geometry().faces().len();
        let samples = (0..n)
            .map(|j| Sample::new(&sim.epoch, &sim.staged, &sim.closure, j, None))
            .collect::<Result<_>>()?;
        Ok(Self {
            epoch: Arc::clone(&sim.epoch),
            indexed,
            synchronous_planes,
            integrals: vec![Measure::default(); n],
            samples,
            max_gcl: 0.,
        })
    }

    pub(super) fn retain(&mut self, ordinals: &[usize]) {
        self.integrals = ordinals.iter().map(|&j| self.integrals[j]).collect();
        self.samples = ordinals.iter().map(|&j| self.samples[j]).collect();
    }
    pub(super) fn drift(
        &mut self,
        sim: &PeriodicMhd3,
        elapsed: f64,
        dt: f64,
        incident: Option<&stage::routing::Incident>,
        targets: Option<MetricOwners<'_>>,
    ) -> Result<()> {
        // Always materialize from the same lifted initial cloud, so the
        // endpoint and winding are independent of intermediate tick count.
        let sites = generator_endpoints3(sim.geometry(), &sim.velocity, elapsed)?;
        let support = Epoch::support_at(sim.geometry().domain(), &sites)?;
        let end = Epoch::from_support_for(support, &sim.velocity, sim.methods, None, targets)?;
        sim.check_smooth_epoch(&end, self.indexed)?;
        let a = self.epoch.support.geometry();
        let b = end.support.geometry();
        let sweep = SharedSweeps3::heun(
            a,
            self.epoch.magnetic.rates.cells_and_faces(),
            b,
            end.stage_geometry(DepartureSide3::Past)
                .magnetic
                .rates
                .cells_and_faces(),
            dt,
        )?;
        if !sweep.max_corrected_relative_defect.is_finite()
            || sweep.max_corrected_relative_defect > GCL_LIMIT
        {
            return Err("moving local geometric conservation failure".into());
        }
        self.max_gcl = self.max_gcl.max(sweep.max_corrected_relative_defect);
        if a.faces().len() != b.faces().len() {
            return Err("moving face count changed inside a bin".into());
        }
        for (j, (x, y)) in a.faces().iter().zip(b.faces()).enumerate() {
            if x.key != y.key || x.left != y.left || x.right != y.right {
                return Err("moving face incidence changed inside a bin".into());
            }
            let face = sweep
                .faces()
                .get(&x.key)
                .ok_or("missing local face sweep")?;
            let Some(s) = incident.map_or(Some(j), |faces| faces.slot(j)) else {
                continue;
            };
            let measure = &mut self.integrals[s];
            measure.volume += face.raw + face.correction;
            measure.area = axpy(
                axpy(measure.area, 0.5 * dt * x.area, x.normal),
                0.5 * dt * y.area,
                y.normal,
            );
        }
        self.epoch = Arc::new(end);
        Ok(())
    }

    pub(super) fn sample(
        &mut self,
        rates: &Rates,
        closure: &Closure,
        j: usize,
        s: usize,
        stencil: Option<&stage::stencil::Stencil>,
    ) -> Result<()> {
        self.samples[s] = Sample::new(&self.epoch, rates, closure, j, stencil)?;
        Ok(())
    }

    pub(super) fn scatter(
        &mut self,
        j: usize,
        [l, r]: [Option<usize>; 2],
        dt: f64,
        registers: &mut [[f64; 6]],
        close: bool,
    ) -> (Conservative, f64) {
        let integral = if close {
            std::mem::take(&mut self.integrals[j])
        } else {
            self.integrals[j]
        };
        // A periodic self image has no cell update. Preserve its face
        // quadrature in the diagnostic just as in the synchronized solver.
        let delta = self.samples[j].correction(integral, dt);
        if l != r {
            for (k, v) in delta.into_iter().enumerate() {
                if let Some(i) = l {
                    registers[i][k] -= v;
                }
                if let Some(i) = r {
                    registers[i][k] += v;
                }
            }
        }
        (delta, integral.volume)
    }
}
// The same ordered 28 doubles serve the native witness and the owner
// migration. Preserve signed zero and the exact operation order.
pub(super) type MetricRow = [f64; 28];

impl MovingMetric {
    pub(super) fn row(&self, i: usize) -> MetricRow {
        let (m, s) = (&self.integrals[i], &self.samples[i]);
        let mut v = [0.; 28];
        v[..3].copy_from_slice(&m.area);
        v[3] = m.volume;
        v[4..7].copy_from_slice(&s.geometry.area);
        v[7] = s.geometry.volume;
        v[8..13].copy_from_slice(&s.average);
        for k in 0..3 {
            v[13 + 5 * k..18 + 5 * k].copy_from_slice(&s.tensor[k]);
        }
        v
    }

    pub(super) fn replace(&mut self, rows: Vec<MetricRow>) {
        self.integrals = rows
            .iter()
            .map(|v| Measure {
                area: v[..3].try_into().unwrap(),
                volume: v[3],
            })
            .collect();
        self.samples = rows
            .iter()
            .map(|v| Sample {
                geometry: Measure {
                    area: v[4..7].try_into().unwrap(),
                    volume: v[7],
                },
                average: v[8..13].try_into().unwrap(),
                tensor: std::array::from_fn(|k| v[13 + 5 * k..18 + 5 * k].try_into().unwrap()),
            })
            .collect();
    }

    pub(super) fn encode(&self, w: &mut mhd_io::Encoder) {
        w.float(self.max_gcl);
        for i in 0..self.samples.len() {
            w.floats(&self.row(i));
        }
    }
}
