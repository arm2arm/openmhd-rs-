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
    fn new(epoch: &Epoch, rates: &Rates, closure: &Closure, j: usize) -> Result<Self> {
        let g = epoch.support.geometry();
        let f = &g.faces()[j];
        let volume = epoch
            .magnetic
            .rates
            .cells_and_faces()
            .face(g.face_ref(j)?)?
            .volume_flux;
        let l = f.left as usize;
        let r = f.right.ok_or("moving face lacks periodic neighbour")? as usize;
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
            .map(|j| Sample::new(&sim.epoch, &sim.staged, &sim.closure, j))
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

    pub(super) fn drift(&mut self, sim: &PeriodicMhd3, elapsed: f64, dt: f64) -> Result<()> {
        // Always materialize from the same lifted initial cloud, so the
        // endpoint and winding are independent of intermediate tick count.
        let sites = generator_endpoints3(sim.geometry(), &sim.velocity, elapsed)?;
        let end = Epoch::new(sim.geometry().domain(), &sites, &sim.velocity, sim.methods)?;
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
        for ((x, y), measure) in a.faces().iter().zip(b.faces()).zip(&mut self.integrals) {
            if x.key != y.key || x.left != y.left || x.right != y.right {
                return Err("moving face incidence changed inside a bin".into());
            }
            let face = sweep
                .faces()
                .get(&x.key)
                .ok_or("missing local face sweep")?;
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

    pub(super) fn sample(&mut self, rates: &Rates, closure: &Closure, j: usize) -> Result<()> {
        self.samples[j] = Sample::new(&self.epoch, rates, closure, j)?;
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
impl MovingMetric {
    pub(super) fn encode(&self, w: &mut mhd_io::Encoder) {
        w.float(self.max_gcl);
        for (m, s) in self.integrals.iter().zip(&self.samples) {
            w.floats(&m.area);
            w.float(m.volume);
            w.floats(&s.geometry.area);
            w.float(s.geometry.volume);
            w.floats(&s.average);
            for row in &s.tensor {
                w.floats(row);
            }
        }
    }
}
