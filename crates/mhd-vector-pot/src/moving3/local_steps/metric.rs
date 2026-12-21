//! Space-time geometry for a dyadic window with unchanged face incidence.
//! Advance the volume and oriented area measures on every common tick.
//! Faces have their own integration intervals, so correcting the volume alone
//! would leave a spurious pressure force in a uniform flow on a rotating face.
use super::*;
mod owned;
mod support;
use support::Endpoint;

/// A velocity refresh at identical geometry can keep the closing cut's
/// projection and immutable quadratic map. Every drift rebuilds both.
pub(super) enum Assembly<'a> {
    Drift(f64, Option<FluxJobs>),
    Reopen(
        f64,
        Option<&'a projection::Retained>,
        Option<&'a Arc<SharedFaceCurl3>>,
        Option<&'a stage::stencil::ReopenRoutes>,
    ),
}

/// Only numbers survive the communicator call. The mesh epochs and transport
/// are borrowed for one tick, including after a change of ownership.
pub(super) struct OwnerSweep {
    pub volumes: Vec<f64>,
    pub producers: usize,
    max_gcl: f64,
}

pub(super) struct DriftSupport {
    pub support: SupportedGeometry3,
    pub clipping: ClipCensus3,
    pub sites: usize,
    pub assembly: Option<moving_mesh::three_d::DriftAssembly3>,
    pub jobs: Option<FluxJobs>,
}

#[derive(Clone, Copy)]
pub(super) enum DriftCut {
    Full,
    Vertices,
    Flux(FacePartition),
    Replay(Option<FacePartition>),
    Grouped(FacePartition),
    Owned(FacePartition),
    Streamed(FacePartition, FaceReconstruction3, bool),
}

/// The checked tensor exchange and the magnetic stencil need precisely
/// the same flux producers. Bind this one-use list to the validated geometry
/// and layout. Never serialize it or carry it into the next moving epoch.
pub(super) struct FluxJobs {
    epoch: GeometryEpoch3,
    part: FacePartition,
    indices: Vec<usize>,
}

impl FluxJobs {
    pub(super) fn route(&self, support: &mut SupportedGeometry3) -> Result<()> {
        if self.epoch != support.geometry().epoch() {
            return Err("stale surface assignment".into());
        }
        support.distribute_owner_faces(&self.indices)?;
        Ok(())
    }

    fn new(g: &ValidatedGeometry3, part: FacePartition, jobs: impl Iterator<Item = usize>) -> Self {
        Self {
            epoch: g.epoch(),
            part,
            indices: jobs
                .enumerate()
                .filter_map(|(i, r)| (r == part.rank).then_some(i))
                .collect(),
        }
    }

    fn take(self, g: &ValidatedGeometry3, part: FacePartition) -> Result<Vec<usize>> {
        if self.epoch != g.epoch()
            || self.part.rank != part.rank
            || self.part.size != part.size
            || self.part.curve != part.curve
        {
            return Err("changed flux producer epoch or partition".into());
        }
        Ok(self.indices)
    }
}

pub(super) enum LloydFlow<'a> {
    Replicated(&'a BTreeMap<CellId, GasMotion3>),
    Local(&'a BTreeMap<CellId, GasMotion3>),
}

pub(super) trait SweepTransport {
    /// Count ranks reporting malformed inputs or a tighter local CFL bound.
    fn clock_votes(&self, votes: [i64; 2]) -> [i64; 2];
    // The writer subtracts the delivered packet digests from the producers'
    // contributions. Column zero also counts failed decodes.
    fn sum_lloyd_delivery(&self, local: [i64; 17]) -> [i64; 17];
    fn reopen(
        &self,
        h: &mut Hierarchy,
        metric: &mut MovingMetric,
        old: &[usize],
        next: &CellMap,
        closing: Option<&CellMap>,
    ) -> Result<()>;
    fn motion_cells(
        &self,
        rates: &mut PrescribedPolygonRates3,
        plan: parallel::halo::PeerPlan<'_>,
    ) -> Result<[usize; 2]>;
    fn lloyd(
        &self,
        start: &ValidatedGeometry3,
        flow: LloydFlow<'_>,
        dt: f64,
        config: LloydConfig3,
        owners: &[usize],
        team: Option<&parallel::RankTeam>,
    ) -> std::result::Result<OwnerLloyd3, LloydError3>;
    fn drift_supports(
        &self,
        path: &GeneratorPath3,
        velocity: &BTreeMap<CellId, Vec3>,
        elapsed: f64,
        owners: &[usize],
        cut: DriftCut,
        team: Option<&parallel::RankTeam>,
    ) -> Result<DriftSupport>;
    fn supports(
        &self,
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        team: Option<&parallel::RankTeam>,
    ) -> Result<(SupportedGeometry3, ClipCensus3)>;
    fn heun(
        &self,
        start: &MovingMetric,
        end: &Epoch,
        dt: f64,
        owners: &[usize],
        incident: &stage::routing::Incident,
    ) -> Result<OwnerSweep>;
}

impl<L: parallel::reduction::Reductions> SweepTransport for L {
    fn clock_votes(&self, votes: [i64; 2]) -> [i64; 2] {
        self.sum_words(votes)
    }
    fn sum_lloyd_delivery(&self, local: [i64; 17]) -> [i64; 17] {
        self.sum_words(local)
    }
    fn reopen(
        &self,
        h: &mut Hierarchy,
        metric: &mut MovingMetric,
        old: &[usize],
        next: &CellMap,
        closing: Option<&CellMap>,
    ) -> Result<()> {
        if let Some(map) = closing {
            map.open_cells(self, h, next)?;
        }
        next.install_opening(self, h, metric, old)
    }
    fn motion_cells(
        &self,
        rates: &mut PrescribedPolygonRates3,
        plan: parallel::halo::PeerPlan<'_>,
    ) -> Result<[usize; 2]> {
        rates.exchange_cells(plan, self).map_err(Into::into)
    }
    fn lloyd(
        &self,
        start: &ValidatedGeometry3,
        flow: LloydFlow<'_>,
        dt: f64,
        config: LloydConfig3,
        owners: &[usize],
        team: Option<&parallel::RankTeam>,
    ) -> std::result::Result<OwnerLloyd3, LloydError3> {
        match flow {
            LloydFlow::Local(rows) => {
                predict_local_flow_lloyd_velocities3(start, rows, dt, config, owners, self, team)
            }
            LloydFlow::Replicated(rows) => {
                predict_owner_lloyd_velocities3(start, rows, dt, config, owners, self, team)
            }
        }
    }

    fn drift_supports(
        &self,
        path: &GeneratorPath3,
        velocity: &BTreeMap<CellId, Vec3>,
        elapsed: f64,
        owners: &[usize],
        cut: DriftCut,
        team: Option<&parallel::RankTeam>,
    ) -> Result<DriftSupport> {
        if !matches!(cut, DriftCut::Full) {
            // The assignment callback can run on a Rayon worker. It is
            // invoked once, after the successful narrow or wide clip.
            let local = std::sync::OnceLock::new();
            let (support, clipping, stats) =
                if let DriftCut::Streamed(part, reconstruction, compact) = cut {
                    let assign = |g: &ValidatedGeometry3, emit: &mut dyn FnMut(usize)| {
                        let jobs = stage::distributed::moment_assignments(g, part.size, part.curve)
                            .map_err(|e| e.to_string())?;
                        local
                            .set(FluxJobs::new(g, part, jobs.inspect(|&r| emit(r))))
                            .map_err(|_| "duplicate flux assignment".to_owned())
                    };
                    let local_moments = reconstruction == FaceReconstruction3::LimitedLinear;
                    if compact {
                        HalfSpaceOracle3::build_compact_owner_drift_periodic(
                            path,
                            velocity,
                            elapsed,
                            owners,
                            self,
                            team,
                            &assign,
                            local_moments,
                        )?
                    } else if local_moments {
                        HalfSpaceOracle3::build_local_moment_drift_periodic(
                            path, velocity, elapsed, owners, self, team, &assign,
                        )?
                    } else {
                        HalfSpaceOracle3::build_streamed_owner_drift_periodic(
                            path, velocity, elapsed, owners, self, team, &assign,
                        )?
                    }
                } else if let DriftCut::Grouped(part) | DriftCut::Owned(part) = cut {
                    let assign = |g: &ValidatedGeometry3| {
                        stage::distributed::moment_owners(g, part.size, part.curve)
                            .map_err(|e| e.to_string())
                    };
                    if matches!(cut, DriftCut::Owned(..)) {
                        HalfSpaceOracle3::build_owner_incidence_drift_periodic(
                            path, velocity, elapsed, owners, self, team, &assign,
                        )?
                    } else {
                        HalfSpaceOracle3::build_grouped_drift_periodic(
                            path, velocity, elapsed, owners, self, team, &assign,
                        )?
                    }
                } else if let DriftCut::Replay(part) = cut {
                    let assign = |g: &ValidatedGeometry3| {
                        let part = part.ok_or("missing replay producer partition")?;
                        stage::distributed::moment_owners(g, part.size, part.curve)
                            .map_err(|e| e.to_string())
                    };
                    HalfSpaceOracle3::build_replayed_drift_periodic(
                        path,
                        velocity,
                        elapsed,
                        owners,
                        self,
                        team,
                        if part.is_some() { Some(&assign) } else { None },
                    )?
                } else if let DriftCut::Flux(part) = cut {
                    HalfSpaceOracle3::build_flux_moment_drift_periodic(
                        path,
                        velocity,
                        elapsed,
                        owners,
                        self,
                        team,
                        |g| {
                            stage::distributed::moment_owners(g, part.size, part.curve)
                                .map_err(|e| e.to_string())
                        },
                    )?
                } else {
                    HalfSpaceOracle3::build_incident_polygon_drift_periodic(
                        path, velocity, elapsed, owners, self, team,
                    )?
                };
            return Ok(DriftSupport {
                support,
                clipping,
                sites: stats.indexed_sites,
                assembly: Some(stats),
                jobs: local.into_inner(),
            });
        }
        let (support, clipping, sites) = HalfSpaceOracle3::build_drift_supported_periodic(
            path, velocity, elapsed, owners, false, self, team,
        )?;
        Ok(DriftSupport {
            support,
            clipping,
            sites,
            assembly: None,
            jobs: None,
        })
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
        start: &MovingMetric,
        end: &Epoch,
        dt: f64,
        owners: &[usize],
        incident: &stage::routing::Incident,
    ) -> Result<OwnerSweep> {
        let mesh = end.support.geometry();
        let new = end
            .stage_geometry(DepartureSide3::Past)
            .magnetic
            .rates
            .cells_and_faces();
        let ledger = match &start.epoch {
            Endpoint::Live(old) => sweeps::LocalSweeps3::heun_incident(
                old.support.geometry(),
                old.magnetic.rates.cells_and_faces(),
                mesh,
                new,
                dt,
                owners,
                self,
            )?,
            Endpoint::Retained(old) => {
                sweeps::LocalSweeps3::heun_retained(old, &end.support, new, dt, owners, self)?
            }
        };
        let faces = ledger.faces();
        if faces.len() != incident.ordinals.len() {
            return Err("wrong local sweep count".into());
        }
        let mut volumes = Vec::with_capacity(faces.len());
        for (&j, (key, face)) in incident.ordinals.iter().zip(faces) {
            if mesh.face_key_at(j) != *key || ledger.endpoint_faces(key) != Some([Some(j); 2]) {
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
        let f = g.local_face(j)?;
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
    epoch: Endpoint,
    indexed: bool,
    pub(super) synchronous_planes: bool,
    integrals: Vec<Measure>,
    samples: Vec<Sample>,
    pub(super) max_gcl: f64,
}

impl MovingMetric {
    pub(super) fn new(sim: &PeriodicMhd3, indexed: bool, synchronous_planes: bool) -> Result<Self> {
        Self::opening(
            &sim.epoch,
            &sim.staged,
            &sim.closure,
            None,
            indexed,
            synchronous_planes,
        )
    }

    pub(super) fn opening(
        epoch: &Arc<Epoch>,
        staged: &Rates,
        closure: &Closure,
        stencil: Option<&stage::stencil::Stencil>,
        indexed: bool,
        synchronous_planes: bool,
    ) -> Result<Self> {
        let incident = epoch.support.support_ordinals();
        let n = incident.map_or(epoch.support.geometry().face_count(), <[usize]>::len);
        let samples = (0..n)
            .map(|s| {
                Sample::new(
                    epoch,
                    staged,
                    closure,
                    incident.map_or(s, |ids| ids[s]),
                    stencil,
                )
            })
            .collect::<Result<_>>()?;
        Ok(Self {
            epoch: Endpoint::Live(Arc::clone(epoch)),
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
        support: Arc<SupportedGeometry3>,
        targets: Option<MetricOwners<'_>>,
        incident: Option<&stage::routing::Incident>,
        ready: Option<RoutedGeometry>,
    ) -> Result<Epoch> {
        let end = Epoch::from_shared_support(
            support,
            sim.velocity,
            sim.params.methods,
            None,
            targets,
            ready,
        )?;
        let origin = sim.origin()?;
        let b = end.support.geometry();
        if let Some(selected) = end.support.support_ordinals() {
            if selected
                != incident
                    .ok_or("no incident support route")?
                    .ordinals
                    .as_slice()
            {
                return Err("support and flux routes disagree".into());
            }
        }
        match &self.epoch {
            Endpoint::Live(previous) => {
                previous.check_smooth_successor(&end, Some(origin))?;
                let a = previous.support.geometry();
                if a.face_count() != b.face_count()
                    || a.face_endpoints()
                        .zip(b.face_endpoints())
                        .any(|(x, y)| x.left != y.left || x.right != y.right)
                {
                    return Err("moving face incidence changed inside a bin".into());
                }
                if self.indexed {
                    let same = match end.support.support_ordinals() {
                        Some(ids) => previous
                            .support
                            .same_incident_vertex_supports(&end.support, ids)?,
                        None => previous
                            .support
                            .same_periodic_vertex_supports(&end.support)?,
                    };
                    if !same {
                        return Err("rounded endpoint changed the certified vertex supports".into());
                    }
                }
            }
            Endpoint::Retained(_) => {
                // The collective Heun ledger checks the previous face keys,
                // lifted vertices and incidence before using any measure.
                origin.check(&end)?;
            }
        }
        Ok(end)
    }

    /// A dense mixed-clock tick can keep the live geometry on a stationary
    /// path. Still integrate this tick's oriented areas and swept volumes.
    pub(super) fn drift_if_stationary(
        &mut self,
        sim: &window::Input<'_>,
        elapsed: f64,
        dt: f64,
    ) -> Result<bool> {
        if self.indexed || sim.velocity.values().any(|&v| v != [0.; 3]) {
            return Ok(false);
        }
        let origin = sim.origin()?;
        let previous = self.epoch.live()?;
        let sites = origin.path.endpoints(sim.velocity, elapsed)?;
        if !previous.same_generators(&sites) {
            return Ok(false);
        }
        origin.check(previous)?;
        self.drift(Arc::clone(previous), dt, None, None)?;
        Ok(true)
    }

    pub(super) fn drift(
        &mut self,
        end: Arc<Epoch>,
        dt: f64,
        incident: Option<&stage::routing::Incident>,
        owned: Option<&OwnerSweep>,
    ) -> Result<()> {
        let b = end.support.geometry();
        let previous = &self.epoch;
        let shared;
        let defect = if let Some(local) = owned {
            shared = None;
            local.max_gcl
        } else {
            let epoch = previous.live()?;
            let sweep = SharedSweeps3::heun(
                epoch.support.geometry(),
                epoch.magnetic.rates.cells_and_faces(),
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
            let y = b.local_face(j)?;
            let (area, normal) = match previous {
                Endpoint::Live(old) => {
                    let x = old.support.geometry().local_face(j)?;
                    (x.area, x.normal)
                }
                Endpoint::Retained(old) => old.measure(s, j)?,
            };
            let measure = &mut self.integrals[s];
            measure.volume += if let Some(local) = owned {
                local.volumes[s]
            } else {
                let face = shared
                    .as_ref()
                    .and_then(|ledger| ledger.faces().get(&y.key))
                    .ok_or("missing local face sweep")?;
                face.raw + face.correction
            };
            measure.area = axpy(
                axpy(measure.area, 0.5 * dt * area, normal),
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
            for j in 0..b.face_count() {
                apply(j, j)?;
            }
        }
        self.epoch = Endpoint::Live(end);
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
        let sample = Sample::new(self.live()?, rates, closure, j, stencil)?;
        self.samples[s] = sample;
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

#[cfg(test)]
mod producer_tests {
    use super::*;
    use parallel::partition::Curve;

    #[test]
    fn flux_jobs_follow_one_geometry_and_curve_cut() -> Result<()> {
        let first = moving_tests::cloud(true, false)?;
        let other = moving_tests::cloud(true, false)?;
        let g = first.geometry();
        let base = FacePartition {
            rank: 0,
            size: NonZeroUsize::new(4).unwrap(),
            curve: Curve::PeanoHilbert,
        };
        let all = stage::distributed::moment_owners(g, base.size, base.curve)?;
        let mut joined = vec![None; g.faces().len()];
        for rank in 0..4 {
            let part = FacePartition { rank, ..base };
            let local = FluxJobs::new(g, part, all.iter().copied()).take(g, part)?;
            assert!(local.windows(2).all(|p| p[0] < p[1]));
            for j in local {
                assert!(joined[j].replace(rank).is_none());
            }
        }
        assert!(joined.into_iter().eq(all.iter().copied().map(Some)));
        let get = || FluxJobs::new(g, base, all.iter().copied());
        assert!(get().take(other.geometry(), base).is_err());
        assert!(get().take(g, FacePartition { rank: 1, ..base }).is_err());
        assert!(
            get()
                .take(
                    g,
                    FacePartition {
                        size: NonZeroUsize::MIN,
                        ..base
                    }
                )
                .is_err()
        );
        assert!(
            get()
                .take(
                    g,
                    FacePartition {
                        curve: Curve::Morton,
                        ..base
                    }
                )
                .is_err()
        );
        let empty = vec![1; g.faces().len()];
        assert!(
            FluxJobs::new(g, base, empty.into_iter())
                .take(g, base)?
                .is_empty()
        );
        Ok(())
    }
}
