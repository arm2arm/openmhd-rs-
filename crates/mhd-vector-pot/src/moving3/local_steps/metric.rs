//! Space-time geometry for a dyadic window with unchanged face incidence.
//! Advance the volume and oriented area measures on every common tick.
//! Faces have their own integration intervals, so correcting the volume alone
//! would leave a spurious pressure force in a uniform flow on a rotating face.
use super::*;

/// Only numbers survive the communicator call. The mesh epochs and transport
/// are borrowed for one tick, including after a change of ownership.
pub(super) struct OwnerSweep {
    pub volumes: Vec<f64>,
    pub producers: usize,
    max_gcl: f64,
}

pub(super) trait SweepTransport {
    fn lloyd(
        &self,
        start: &ValidatedGeometry3,
        flow: &BTreeMap<CellId, GasMotion3>,
        dt: f64,
        config: LloydConfig3,
        owners: &[usize],
        team: Option<&parallel::RankTeam>,
    ) -> std::result::Result<OwnerLloyd3, LloydError3>;
    fn supports(
        &self,
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        team: Option<&parallel::RankTeam>,
    ) -> Result<(SupportedGeometry3, ClipCensus3)>;
    fn heun(
        &self,
        start: &Epoch,
        end: &Epoch,
        dt: f64,
        owners: &[usize],
        incident: &stage::routing::Incident,
    ) -> Result<OwnerSweep>;
}

impl<L: parallel::reduction::Reductions> SweepTransport for L {
    fn lloyd(
        &self,
        start: &ValidatedGeometry3,
        flow: &BTreeMap<CellId, GasMotion3>,
        dt: f64,
        config: LloydConfig3,
        owners: &[usize],
        team: Option<&parallel::RankTeam>,
    ) -> std::result::Result<OwnerLloyd3, LloydError3> {
        predict_owner_lloyd_velocities3(start, flow, dt, config, owners, self, team)
    }

    fn supports(
        &self,
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        team: Option<&parallel::RankTeam>,
    ) -> Result<(SupportedGeometry3, ClipCensus3)> {
        HalfSpaceOracle3::build_incident_supported_periodic(domain, sites, owners, self, team)
            .map_err(Into::into)
    }

    fn heun(
        &self,
        start: &Epoch,
        end: &Epoch,
        dt: f64,
        owners: &[usize],
        incident: &stage::routing::Incident,
    ) -> Result<OwnerSweep> {
        let mesh = start.support.geometry();
        let ledger = sweeps::LocalSweeps3::heun_incident(
            mesh,
            start.magnetic.rates.cells_and_faces(),
            end.support.geometry(),
            end.stage_geometry(DepartureSide3::Past)
                .magnetic
                .rates
                .cells_and_faces(),
            dt,
            owners,
            self,
        )?;
        let faces = ledger.faces();
        if faces.len() != incident.ordinals.len() {
            return Err("wrong local sweep count".into());
        }
        let mut volumes = Vec::with_capacity(faces.len());
        for (&j, (key, face)) in incident.ordinals.iter().zip(faces) {
            if mesh.faces()[j].key != *key || ledger.endpoint_faces(key) != Some([Some(j); 2]) {
                return Err("wrong local sweep incidence".into());
            }
            volumes.push(face.raw + face.correction);
        }
        Ok(OwnerSweep {
            volumes,
            producers: ledger.produced().count(),
            max_gcl: ledger.max_corrected_relative_defect,
        })
    }
}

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
    pub(super) fn new(sim: &PeriodicMhd3, indexed: bool, synchronous_planes: bool) -> Result<Self> {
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
    pub(super) fn prepare(
        &self,
        sim: &window::Input<'_>,
        support: SupportedGeometry3,
        targets: Option<MetricOwners<'_>>,
        incident: Option<&stage::routing::Incident>,
    ) -> Result<Epoch> {
        let end =
            Epoch::from_support_for(support, sim.velocity, sim.params.methods, None, targets)?;
        let origin = sim.origin()?;
        if let Some(selected) = end.support.support_ordinals() {
            let faces = &incident.ok_or("no incident support route")?.ordinals;
            if selected != faces.as_slice() {
                return Err("support and flux routes disagree".into());
            }
            origin.check_smooth_successor(&end)?;
            if self.indexed
                && !origin
                    .support
                    .same_incident_vertex_supports(&end.support, faces)?
            {
                return Err("rounded endpoint changed the certified vertex supports".into());
            }
        } else {
            origin.check_path_successor(&end, self.indexed)?;
        }
        let a = self.epoch.support.geometry();
        let b = end.support.geometry();
        if a.faces().len() != b.faces().len() {
            return Err("moving face count changed inside a bin".into());
        }
        for (x, y) in a.faces().iter().zip(b.faces()) {
            if x.key != y.key || x.left != y.left || x.right != y.right {
                return Err("moving face incidence changed inside a bin".into());
            }
        }
        Ok(end)
    }

    pub(super) fn drift(
        &mut self,
        end: Epoch,
        dt: f64,
        incident: Option<&stage::routing::Incident>,
        owned: Option<&OwnerSweep>,
    ) -> Result<()> {
        let a = self.epoch.support.geometry();
        let b = end.support.geometry();
        let shared;
        let defect = if let Some(local) = owned {
            shared = None;
            local.max_gcl
        } else {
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
            let residual = sweep.max_corrected_relative_defect;
            shared = Some(sweep);
            residual
        };
        if !defect.is_finite() || defect > GCL_LIMIT {
            return Err("moving local geometric conservation failure".into());
        }
        self.max_gcl = self.max_gcl.max(defect);
        let mut apply = |s: usize, j: usize| -> Result<()> {
            let x = &a.faces()[j];
            let y = &b.faces()[j];
            let measure = &mut self.integrals[s];
            measure.volume += if let Some(local) = owned {
                local.volumes[s]
            } else {
                let face = shared
                    .as_ref()
                    .and_then(|ledger| ledger.faces().get(&x.key))
                    .ok_or("missing local face sweep")?;
                face.raw + face.correction
            };
            measure.area = axpy(
                axpy(measure.area, 0.5 * dt * x.area, x.normal),
                0.5 * dt * y.area,
                y.normal,
            );
            Ok(())
        };
        if let Some(set) = incident {
            for (s, &j) in set.ordinals.iter().enumerate() {
                apply(s, j)?;
            }
        } else {
            for j in 0..a.faces().len() {
                apply(j, j)?;
            }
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
