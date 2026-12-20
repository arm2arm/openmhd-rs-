//! Open the mixed hierarchy on the preceding closing cut. The schedule can
//! choose new owners after computing the one-sided rates. Only then move
//! the cell records, incident samples and geometry to the new partition.
use super::*;
use crate::auxiliary3::SmoothVelocity3;

const LIMITS: u64 = 0x4d33_4f50_0000_0001;

// Identical sites, states and origin imply the same velocity deposit,
// volume-weighted bulk, magnetic field and quadratic sample identities.
pub(in super::super) struct Reuse {
    keys: Arc<StencilKeys3>,
    matrix: Option<projection::Retained>,
    field: Option<Arc<SharedFaceCurl3>>,
    ids: [u8; 32],
    pub halo: [u8; 32],
    pub routes: Option<Box<stage::stencil::ReopenRoutes>>,
    pub owner_field: bool,
    pub owner_inputs: bool,
    local_tensors: bool,
    pub auxiliary: SmoothVelocity3,
    pub bulk: Vec3,
}

impl Reuse {
    pub(in super::super) fn matrix_key(&self) -> Option<[u8; 32]> {
        self.matrix.as_ref().map(projection::Retained::fingerprint)
    }

    pub(in super::super) fn new(
        sim: &PeriodicMhd3,
        map: &CellMap,
        layout: &dyn Exchange,
        rank: usize,
        work: &mut Work<'_>,
    ) -> Result<Option<Self>> {
        if sim.methods.induction == InductionTransport3::LowDissipationPoint
            || !ScreenedCurl::can_restrict(
                sim.methods.correction,
                sim.geometry().cells().iter().map(|c| c.volume),
            )
        {
            return Ok(None);
        }
        Ok(Some(Self {
            keys: if sim.epoch.magnetic.samples().targets().is_some() {
                if !work.closing_samples.local_curl()
                    || sim.epoch.magnetic.synchronized_rows().is_none()
                {
                    return Err("unqualified local curl at synchronization".into());
                }
                sim.epoch.magnetic.samples().closing_keys(&map.global)?
            } else {
                sim.epoch.magnetic.samples().window_keys(
                    work.closing_samples.first_ring()
                        && sim.methods.magnetic == MagneticReconstruction3::Topological,
                )?
            },
            field: sim
                .epoch
                .magnetic
                .samples()
                .owner_slopes()
                .then(|| Arc::clone(sim.epoch.magnetic.shared_samples())),
            matrix: work
                .compact_columns
                .then(|| projection::Retained::capture(&sim.epoch, &map.global))
                .transpose()?,
            ids: map.ids,
            routes: work.closing_routes.take(),
            owner_field: work.field_key.is_some(),
            owner_inputs: work.field_key.is_some()
                && work.closing_samples != ClosingSamples::Gathered,
            local_tensors: work.closing_samples.local_tensors(),
            halo: match work.gas_halo {
                Some(h) => h,
                None => map.opening_hash(layout, rank, sim)?,
            },
            auxiliary: sim.closure.auxiliary.clone(),
            bulk: sim.closure.bulk,
        }))
    }
}

pub(in super::super) struct Local<'a> {
    pub seed: &'a Seed,
    pub field: &'a [Vec3],
    pub limit: f64,
    pub parent: &'a [u8; 32],
    pub reuse: &'a Reuse,
    pub cells: Vec<CellState3>,
}

pub(in super::super) enum Attempt {
    Mixed(Box<Trial>, f64),
    Retry(f64),
    Common(Option<BTreeMap<CellId, Vec3>>),
}

fn agree<T>(layout: &dyn Exchange, x: Result<T>) -> Result<T> {
    layout.agree_bytes(&[u8::from(x.is_ok())])?;
    x
}

// Every rank already has the same width and cap vector. When all owners
// certify min(cap, width) <= reserve * CFL, the exact inputs to dyadic_work
// are known everywhere. Inspect all limits even after a veto so that an
// invalid row on the same rank still fails the collective.
fn clock_vote(ids: &[usize], limits: &[f64], caps: &[f64], width: f64) -> [i64; 2] {
    if ids.len() != limits.len() || !width.is_finite() || width <= 0. {
        return [1, 0];
    }
    let mut tighter = false;
    for (&i, &limit) in ids.iter().zip(limits) {
        let Some(&cap) = caps.get(i) else {
            return [1, 0];
        };
        if !limit.is_finite() || limit <= 0. || cap.is_nan() || cap <= 0. {
            return [1, 0];
        }
        tighter |= CFL_RESERVE_FACTOR * limit < cap.min(width);
    }
    [0, i64::from(tighter)]
}

fn publish(key: &[u8; 32], rank: usize, limits: &[f64]) -> Vec<u8> {
    let mut w = Encoder::new();
    w.bytes(key);
    w.usize(rank);
    for &u in limits {
        w.float(u);
    }
    seal(LIMITS, &w.finish())
}

fn unpack(key: &[u8; 32], owners: &[usize], packets: &[Vec<u8>]) -> Result<Vec<f64>> {
    let mut readers = Vec::with_capacity(packets.len());
    for (r, wire) in packets.iter().enumerate() {
        let mut reader = Decoder::new(unseal(wire, LIMITS)?);
        if reader.bytes()? != key || reader.usize()? != r {
            return Err("wrong Lloyd opening clock".into());
        }
        readers.push(reader);
    }
    let mut limits = Vec::with_capacity(owners.len());
    for &owner in owners {
        let v = readers
            .get_mut(owner)
            .ok_or("missing Lloyd clock producer")?
            .float()?;
        if !v.is_finite() || v <= 0. {
            return Err("invalid Lloyd opening limit".into());
        }
        limits.push(v);
    }
    for r in readers {
        r.finish()?;
    }
    Ok(limits)
}

impl Local<'_> {
    fn flow(
        &self,
        previous: &Previous<'_>,
        motion: MeshMotion3,
        dt: f64,
    ) -> Result<(BTreeMap<CellId, GasMotion3>, LloydConfig3)> {
        let g = self.seed.support.geometry();
        motion.check_interval(self.seed.time, dt)?;
        let MeshMotion3::Fluid(config) = motion else {
            return Err("missing fluid motion".into());
        };
        let n = if self.reuse.owner_field {
            self.cells.len()
        } else {
            g.cells().len()
        };
        if self.field.len() != n || previous.ids.len() != self.cells.len() {
            return Err("wrong opening state size".into());
        }
        let eos = self.seed.params.model.eos;
        let mut gas = BTreeMap::new();
        for (k, (&i, s)) in previous.ids.iter().zip(&self.cells).enumerate() {
            let c = &g.cells()[i];
            let field = if self.reuse.owner_field {
                self.field[k]
            } else {
                self.field[i]
            };
            let q = eos.recover(s.conserved.map(|x| x / c.volume), field)?;
            gas.insert(c.generator.id, fluid_motion::gas_motion(eos, &q));
        }
        Ok((gas, config))
    }

    pub(in super::super) fn attempt(
        &self,
        plan: &Plan<'_>,
        run: &MovingSteps3,
        width: f64,
        placement: &owned::Placement,
        work: &mut Work<'_>,
    ) -> Result<(Attempt, usize)> {
        let start = work.start();
        let layout = plan.layout;
        let previous = plan
            .previous
            .as_ref()
            .ok_or("missing previous stencil owners")?;
        let peers = previous.transport;
        let parent = self.seed;
        let g = parent.support.geometry();
        let (gas, config, keys) = agree(
            layout,
            (|| -> Result<_> {
                let (gas, config) = self.flow(previous, run.motion, width)?;
                let keys = if work.closing_samples.first_ring() {
                    self.reuse.keys.first_ring()?
                } else {
                    Arc::clone(&self.reuse.keys)
                };
                Ok((gas, config, keys))
            })(),
        )?;
        let velocity = run_prediction(
            previous.cells,
            g,
            metric::LloydFlow::Local(&gas),
            width,
            config,
            work,
        )?;
        drop(gas);
        work.finish(start, |p, t| p.motion += t);
        let stage = work.start();
        let params = parent.params;
        let ids = &previous.ids;
        let map = CellMap::previous(self.reuse.ids, previous.cells, ids)?;
        let targets = MetricOwners {
            ids,
            parent: Some(&keys),
            assembly: Some(FacePartition {
                rank: plan.rank,
                size: layout.rank_count(),
                curve: layout.rank_curve(),
            }),
            owner_columns: true,
            local_linear: true,
            synchronized: false,
        };
        let route = stage::routing::Route {
            transport: peers,
            cells: previous.cells,
            incident: &previous.faces,
            tick: 0,
            lloyd_close: false,
            writer_cells: None,
            stencil: None,
            screen: None,
        };
        let ready = RoutedGeometry::prepare(
            work,
            &parent.support,
            &velocity,
            params.methods.correction,
            targets,
            &route,
            metric::Assembly::Reopen(
                parent.time,
                self.reuse.matrix.as_ref(),
                self.reuse.field.as_ref(),
                self.reuse.routes.as_deref(),
            ),
        )?;
        let epoch = Arc::new(agree(
            layout,
            work.compute(|| {
                Epoch::from_shared_support(
                    Arc::clone(&parent.support),
                    &velocity,
                    params.methods,
                    None,
                    Some(targets),
                    Some(ready),
                )
            }),
        )?);
        let (stencil, shadow, closure) = map.opening_halos(
            peers,
            &epoch,
            &self.cells,
            &params.model,
            self.field,
            self.reuse,
        )?;
        let system = projection::Partitioned::new(
            &epoch.screen,
            Some(epoch.magnetic.samples()),
            peers,
            previous.cells,
            ids,
            0,
        )?;
        let route = stage::routing::Route {
            stencil: Some(&stencil),
            screen: Some(&system),
            ..route
        };
        let (staged, shared) = agree(
            layout,
            epoch
                .stage_geometry(DepartureSide3::Future)
                .rates_scheduled::<false>(
                    &shadow,
                    &closure,
                    &params.model,
                    &velocity,
                    params.methods.induction,
                    None,
                    Some(layout),
                    None,
                    Some(route),
                    None,
                    |_, _| {},
                )
                .and_then(|staged| {
                    // Reuse the stage vote. A mismatched ring must fail on
                    // every rank before anyone enters the clock reduction.
                    let faces = work
                        .closing_samples
                        .first_ring()
                        .then(|| ClockFaces::opening(&epoch, &keys))
                        .transpose()?;
                    Ok((staged, faces))
                }),
        )?;
        drop(shadow);
        let solves = staged.riemann_solves;
        // The limiter still uses the complete graph. The checkpoint and
        // collective setter bind the caps. Bind the current parent and
        // attempted width here, including when a retry changes the width.
        let key = digest(&[
            b"opening-cfl-v1",
            self.parent,
            &width.to_bits().to_le_bytes(),
        ]);
        let certified = if work.cap_clock {
            let transport = work.sweeps.ok_or("missing Lloyd clock transport")?;
            layout.agree_bytes(&key)?;
            let vote = if run.cell_caps.len() == previous.cells.len() {
                clock_vote(ids, &staged.cell_timestep_limits, &run.cell_caps, width)
            } else {
                [1, 0]
            };
            let [invalid, tighter] = transport.clock_votes(vote);
            if invalid != 0 {
                return Err("invalid Lloyd opening limit or ceiling".into());
            }
            tighter == 0
        } else {
            false
        };
        let faces = shared.unwrap_or_else(|| ClockFaces::dense(&epoch));
        let (schedule, bytes) = if certified {
            (
                Schedule::from_bounds(&epoch, run.cell_caps.iter().copied(), width, faces),
                0,
            )
        } else {
            let ranks: Vec<_> = (0..layout.rank_count().get()).collect();
            let own = publish(&key, plan.rank, &staged.cell_timestep_limits);
            let wires = unanimous(layout, layout.exchange(&ranks, &|_| Ok(own.clone())))?;
            let valid = wires.len() == ranks.len() && wires[plan.rank] == own;
            layout.agree_bytes(&[u8::from(valid)])?;
            if !valid {
                return Err("changed Lloyd clock block".into());
            }
            let limits = unpack(&key, previous.cells, &wires)?;
            let bytes = wires.iter().map(Vec::len).sum::<usize>() - own.len();
            (
                Schedule::from_limits(&epoch, &limits, &run.cell_caps, width, faces),
                bytes,
            )
        };
        if let Some(p) = &mut work.profile {
            p.clock_caps_certified = work.cap_clock.then_some(certified);
            p.magnetic_inputs = stencil.input_counts();
            p.reopening_slopes = staged.limited_slopes;
            p.reopened_routes = self.reuse.routes.as_ref().map(|r| r.inventory());
            p.reopening_sample_work = epoch.magnetic.sample_work();
            p.reused_fits = self
                .reuse
                .field
                .as_ref()
                .filter(|field| Arc::ptr_eq(field, epoch.magnetic.shared_samples()))
                .map(|field| field.fit_count());
            p.reopened_incidences = Some(epoch.magnetic.samples().mesh().incidence_storage());
            p.reopened_operator_faces = Some(epoch.magnetic.samples().mesh().face_storage());
            p.reopened_operator_cells = Some(epoch.magnetic.samples().mesh().cell_storage());
            p.opening_rows = Some([
                previous.cells.len(),
                ids.len(),
                stencil.gas.len(),
                stencil.a.len(),
                bytes,
            ]);
        }
        work.finish(stage, |p, t| p.restaging += t);
        let Some(schedule) = schedule else {
            return Ok((Attempt::Retry(width * 0.5), solves));
        };
        if !schedule.mixed() {
            return Ok((
                if schedule.finest == 0 {
                    // The common step needs all covariances. Keep the
                    // already selected velocity for a single dense rebuild.
                    Attempt::Common(self.reuse.local_tensors.then_some(velocity))
                } else {
                    Attempt::Retry(width / f64::from(1u32 << schedule.finest))
                },
                solves,
            ));
        }
        let proof = work.start();
        let indexed = plan.check_path(g, &velocity, width, run.budget, work)?;
        work.finish(proof, |p, t| p.path_proof += t);
        let metric = agree(
            layout,
            work.compute(|| {
                MovingMetric::opening(&epoch, &staged, &closure, Some(&stencil), indexed, false)
            }),
        )?;
        let (projected, solve) = system.correction(&staged.defect, 1.)?;
        let valid = projected.len() == ids.len()
            && staged.raw.len() == ids.len()
            && staged.chi.len() == ids.len()
            && staged.face_rows.len() == previous.faces.ordinals.len();
        layout.agree_bytes(&[u8::from(valid)])?;
        if !valid {
            return Err("incomplete distributed opening rates".into());
        }
        let h = Hierarchy {
            width,
            clock: DyadicClock3::new(parent.time, width, 1.)?,
            tick: 0,
            face_cursor: vec![0; staged.face_rows.len()],
            face_sample: (0..staged.face_rows.len())
                .map(|j| FaceSample::at(&staged, j, 0))
                .collect(),
            schedule,
            cells: self.cells.clone(),
            pending: vec![[0.; 6]; ids.len()],
            entropy: Vec::new(),
            shocked: vec![false; ids.len()],
            injected: 0.,
            source_entropy: 0.,
            potential_rate: staged
                .raw
                .iter()
                .zip(projected)
                .map(|(&a, p)| add(a, p))
                .collect(),
            cleaning_rate: staged.chi,
            origin: parent.origin,
            bulk: closure.bulk,
        };
        let origin = PathStart {
            path: GeneratorPath3::new(g),
            cartesian: false,
            keys,
            smooth_cutoff: epoch.magnetic.has_smooth_sample_cutoff(),
        };
        let mut trial = Trial {
            start: window::Start::owned(params, origin, velocity),
            h,
            metric,
            map: Some(map),
        };
        trial.distribute(placement, layout, Some(previous.cells), work)?;
        if let Some(profile) = &mut work.profile {
            profile.reopened_routing = Some(g.surface_routing());
        }
        Ok((Attempt::Mixed(Box::new(trial), solve.true_residual), solves))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn owner_clock_observes_exact_boundaries_and_empty_owners() {
        let caps = [f64::INFINITY, 0.5, 0.875];
        assert_eq!(clock_vote(&[], &[], &caps, 1.), [0, 0]);
        assert_eq!(clock_vote(&[0, 2], &[2., 1.], &caps, 1.), [0, 0]);
        let below = f64::from_bits(1_f64.to_bits() - 1);
        assert_eq!(clock_vote(&[2], &[below], &caps, 1.), [0, 1]);
        assert_eq!(clock_vote(&[0], &[1.], &caps, 1.), [0, 1]);
        assert_eq!(clock_vote(&[0], &[1.], &caps, 0.5), [0, 0]);
        assert_eq!(clock_vote(&[0], &[], &caps, 1.), [1, 0]);
        assert_eq!(clock_vote(&[3], &[1.], &caps, 1.), [1, 0]);
        for bad in [0., -1., f64::NAN, f64::INFINITY] {
            assert_eq!(clock_vote(&[0, 2], &[1., bad], &caps, 1.), [1, 0]);
            assert_eq!(clock_vote(&[0], &[1.], &caps, bad), [1, 0]);
        }
    }

    #[test]
    fn opening_clock_checks_generation_order_width_count_and_empty_ranks() -> Result<()> {
        let key = digest(&[b"trial"]);
        let owners = [0, 2, 2, 0];
        let mut rows = vec![
            publish(&key, 0, &[1., 4.]),
            publish(&key, 1, &[]),
            publish(&key, 2, &[2., 3.]),
        ];
        assert_eq!(unpack(&key, &owners, &rows)?, [1., 2., 3., 4.]);
        assert!(unpack(&[0; 32], &owners, &rows).is_err());
        assert!(unpack(&key, &owners, &rows[..2]).is_err());
        rows.swap(0, 2);
        assert!(unpack(&key, &owners, &rows).is_err());
        rows.swap(0, 2);
        for values in [&[0.][..], &[2., f64::NAN], &[2., 3., 4.], &[2., -1.]] {
            rows[2] = publish(&key, 2, values);
            assert!(unpack(&key, &owners, &rows).is_err());
        }
        rows[2] = publish(&key, 2, &[2., 3.]);
        rows[2][37] ^= 1;
        assert!(unpack(&key, &owners, &rows).is_err());
        Ok(())
    }
}
