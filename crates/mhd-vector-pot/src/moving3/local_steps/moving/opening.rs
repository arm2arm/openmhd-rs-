//! Geometry work before the new velocity-dependent timestep bins exist.
//! Only the invoking thread enters MPI. All ranks retain the same parent.
mod reduced;
use super::*;
use mhd_io::digest;
use parallel::{
    layout::Exchange,
    partition::{Partition, Site},
};

pub(super) struct Plan<'a> {
    layout: &'a dyn Exchange,
    owners: Vec<usize>,
    rank: usize,
    compact: bool,
    owner_proofs: bool,
    local_lloyd: bool,
}

impl<'a> Plan<'a> {
    pub(super) fn new(
        parent: &PeriodicMhd3,
        motion: MeshMotion3,
        ranks: Option<&'a dyn Exchange>,
        placement: Option<&owned::Placement>,
    ) -> Result<Option<Self>> {
        let Some(state) = placement.filter(|p| {
            matches!(
                p.delivery,
                Delivery::Window
                    | Delivery::Fitted
                    | Delivery::Linear
                    | Delivery::Potential
                    | Delivery::Synchronized
                    | Delivery::CompactLloyd
                    | Delivery::OwnerProofs
                    | Delivery::LocalLloyd
            )
        }) else {
            return Ok(None);
        };
        // Plane-constrained motion already has a separable proof. A
        // prescribed product can still deform into an irregular grid.
        if matches!(motion, MeshMotion3::Planes(_)) {
            return Ok(None);
        }
        let layout = ranks.ok_or("missing opening layout")?;
        let g = parent.geometry();
        let domain = g.domain();
        let sites = g
            .cells()
            .iter()
            .map(|c| Site {
                id: c.generator.id.entity(),
                position: c.generator.position,
                weight: 1,
            })
            .collect::<Vec<_>>();
        let cut = Partition::with_curve(
            &sites,
            domain.anchor,
            domain.width,
            layout.rank_count(),
            layout.rank_curve(),
        )?;
        let owners = sites
            .iter()
            .map(|s| cut.owner(s.id))
            .collect::<std::result::Result<Vec<_>, _>>()?;
        Ok(Some(Self {
            layout,
            owners,
            rank: state.rank,
            compact: matches!(
                state.delivery,
                Delivery::CompactLloyd | Delivery::OwnerProofs | Delivery::LocalLloyd
            ),
            owner_proofs: matches!(state.delivery, Delivery::OwnerProofs | Delivery::LocalLloyd),
            local_lloyd: state.delivery == Delivery::LocalLloyd,
        }))
    }

    fn generation(&self, sim: &PeriodicMhd3, dt: f64, budget: usize) -> [u8; 32] {
        let g = sim.geometry();
        let mut e = Encoder::new();
        e.floats(&g.domain().anchor);
        e.floats(&g.domain().width);
        e.float(dt);
        e.usize(budget);
        for (c, &rank) in g.cells().iter().zip(&self.owners) {
            let site = c.generator;
            e.usize(rank);
            e.u64(site.id.entity().namespace());
            e.u64(site.id.entity().counter());
            e.floats(&site.position);
            for n in site.winding.0 {
                e.u64(n as u64);
            }
            e.floats(&sim.velocity[&site.id]);
        }
        digest(&[b"fixed-support-v1", &e.finish()])
    }

    fn check(
        &self,
        sim: &PeriodicMhd3,
        dt: f64,
        budget: usize,
        work: &mut Work<'_>,
    ) -> Result<bool> {
        let cells = sim.geometry().cells();
        if self.owners.len() != cells.len() {
            return Err("path owner count changed".into());
        }
        let epoch = self.generation(sim, dt, budget);
        self.layout.agree_bytes(&epoch)?;
        let Some((index, max_planes)) = work.compute(|| sim.path_index(dt, Some(budget)))? else {
            return Ok(false);
        };
        const TILE: usize = 4096;
        for (tile, owners) in self.owners.chunks(TILE).enumerate() {
            let start = tile * TILE;
            let check =
                |i: usize| index.certifies_fixed_vertex_supports(cells[i].generator.id, max_planes);
            let (event, bytes) = if self.owner_proofs {
                reduced::exchange(self.layout, &epoch, start, owners, check)?
            } else {
                let rows = unanimous(
                    self.layout,
                    self.layout.exchange(owners, &|j| {
                        let i = start + j;
                        Ok(packet(&epoch, i, check(i)))
                    }),
                )?;
                if rows.len() != owners.len() {
                    return Err("incomplete opening proof".into());
                }
                let mut first = None;
                for (j, row) in rows.iter().enumerate() {
                    let i = start + j;
                    if !verify(&epoch, i, row)? {
                        first = Some(i);
                        break;
                    }
                }
                (first, rows.iter().map(Vec::len).sum())
            };
            if let Some(i) = event {
                return Err(NeedsEvent {
                    owner: cells[i].generator.id,
                    width: dt,
                }
                .into());
            }
            if let Some(p) = &mut work.profile {
                p.local_proofs += owners.iter().filter(|&&r| r == self.rank).count();
                p.path_checks += owners.len();
                p.path_bytes += bytes;
            }
        }
        Ok(true)
    }
}

// A receiver-local error must stop all ranks before the next exchange.
fn unanimous(
    layout: &dyn Exchange,
    rows: std::result::Result<Vec<Vec<u8>>, String>,
) -> Result<Vec<Vec<u8>>> {
    let mut witness = Encoder::new();
    if let Ok(rows) = &rows {
        witness.usize(rows.len());
        for row in rows {
            witness.bytes(row);
        }
    }
    layout.agree_bytes(&digest(&[&witness.finish()]))?;
    Ok(rows?)
}

// Encode geometric errors as data. A later cell's failure must not mask
// an earlier cell's negative certificate or trigger an event by itself.
fn packet(
    epoch: &[u8; 32],
    i: usize,
    result: std::result::Result<bool, GeometryError3>,
) -> Vec<u8> {
    let mut row = match result {
        Ok(fixed) => vec![u8::from(fixed)],
        Err(e) => {
            let mut body = vec![2];
            body.extend_from_slice(e.to_string().as_bytes());
            body
        }
    };
    let hash = digest(&[epoch, &(i as u64).to_le_bytes(), &row]);
    row.extend_from_slice(&hash);
    row
}

enum Verdict {
    Fixed,
    Event,
    Error(String),
}

impl Verdict {
    fn fixed(self) -> Result<bool> {
        match self {
            Self::Fixed => Ok(true),
            Self::Event => Ok(false),
            Self::Error(error) => Err(error.into()),
        }
    }
}

fn verify(epoch: &[u8; 32], i: usize, row: &[u8]) -> Result<bool> {
    decode(epoch, i, row)?.fixed()
}

fn decode(epoch: &[u8; 32], i: usize, row: &[u8]) -> Result<Verdict> {
    if row.len() < 33 {
        return Err("truncated path verdict".into());
    }
    let (body, hash) = row.split_at(row.len() - 32);
    if digest(&[epoch, &(i as u64).to_le_bytes(), body]) != hash {
        return Err("incorrect path verdict identity or checksum".into());
    }
    match body {
        [0] => Ok(Verdict::Event),
        [1] => Ok(Verdict::Fixed),
        [2, error @ ..] if !error.is_empty() => {
            Ok(Verdict::Error(std::str::from_utf8(error)?.to_owned()))
        }
        _ => Err("invalid path verdict".into()),
    }
}

fn restage(parent: &PeriodicMhd3, velocity: BTreeMap<CellId, Vec3>) -> Result<PeriodicMhd3> {
    // motion_trial_with already required unsplit periodic total energy.
    // The parent sites and their ordering are immutable. Rebuild all
    // velocity-dependent data, including the incoming and outgoing rates.
    let epoch = Arc::new(Epoch::from_shared_support(
        Arc::clone(&parent.epoch.support),
        &velocity,
        parent.methods,
        None,
        None,
        None,
    )?);
    let field = epoch.magnetic_field(
        parent.model.mean_field,
        parent.state.iter().map(|q| q.potential),
    )?;
    PeriodicMhd3::finish_assembly(
        epoch,
        velocity,
        parent.model,
        parent.methods,
        Some(Continuation {
            time: parent.time,
            origin: parent.origin,
            gauge_offset: parent.gauge_offset,
            initial_totals: parent.initial_totals,
            injected_energy: 0.,
        }),
        parent.state.clone(),
        field,
    )
}

fn count_prediction(p: &mut MovingProfile3, cost: LloydCensus3) {
    p.local_predictions += cost.local_cells;
    p.prediction_clips += cost.global_cells;
    p.prediction_bytes += cost.moment_bytes;
    p.lloyd_cells += cost.local_cells;
    p.lloyd_faces += cost.incident_faces;
    p.lloyd_global_faces += cost.global_faces;
    p.lloyd_imports += cost.imported;
    p.lloyd_received += cost.received;
}

pub(super) fn trial(
    parent: &PeriodicMhd3,
    motion: MeshMotion3,
    dt: f64,
    plan: Option<&Plan<'_>>,
    work: &mut Work<'_>,
) -> Result<PeriodicMhd3> {
    let start = work.start();
    let mut refresh = Duration::ZERO;
    let team = work.team;
    let next = if let Some(plan) = plan {
        let local = plan.owners.iter().filter(|&&r| r == plan.rank).count();
        let profile = &mut work.profile;
        let owner_lloyd =
            work.owner_lloyd && plan.local_lloyd && !parent.epoch.support.is_cartesian_product();
        parent.motion_trial_using(
            motion,
            dt,
            |g, gas, config| {
                if owner_lloyd {
                    let result = work
                        .sweeps
                        .ok_or_else(|| LloydError3::Layout("missing Lloyd transport".into()))?
                        .lloyd(g, gas, dt, config, &plan.owners, team)?;
                    if let Some(p) = profile.as_mut() {
                        p.owner_rebuilds += result.rebuilds.len();
                        p.peak_prediction_sites = p.peak_prediction_sites.max(result.peak_sites);
                        p.prediction_retries += result.retries;
                        for cost in result.rebuilds {
                            count_prediction(p, cost);
                        }
                    }
                    return Ok(result.velocities);
                }
                predict_lloyd_velocities3(g, gas, dt, config, |domain, sites| {
                    if plan.local_lloyd {
                        let (centroids, cost) = HalfSpaceOracle3::predict_local_periodic(
                            domain,
                            sites,
                            &plan.owners,
                            plan.rank,
                            plan.layout,
                            team,
                        )
                        .map_err(LloydError3::Layout)?;
                        if let Some(p) = profile.as_mut() {
                            count_prediction(p, cost);
                        }
                        return Ok(centroids);
                    }
                    let (geometry, cost) = if plan.compact {
                        HalfSpaceOracle3::predict_owned_periodic(
                            domain,
                            sites,
                            &plan.owners,
                            plan.layout,
                            team,
                        )
                    } else {
                        HalfSpaceOracle3::build_supported_owned_periodic(
                            domain,
                            sites,
                            &plan.owners,
                            plan.layout,
                            team,
                        )
                        .map(|(support, cost)| (support.geometry().clone(), cost))
                    }
                    .map_err(LloydError3::Layout)?;
                    if let Some(p) = profile.as_mut() {
                        if cost.owners > 0 {
                            p.local_predictions += local;
                            p.prediction_clips += cost.owners;
                            p.prediction_bytes += cost.bytes;
                            p.lloyd_cells += geometry.cells().len();
                            p.lloyd_faces += geometry.faces().len();
                            p.lloyd_global_faces += geometry.faces().len();
                        }
                    }
                    Ok(LloydCentroids3::from(&geometry))
                })
            },
            |velocity| {
                let stamp = start.map(|_| Instant::now());
                let state = super::super::work::on_team(team, || restage(parent, velocity));
                if let Some(stamp) = stamp {
                    refresh = stamp.elapsed();
                }
                state
            },
        )
    } else if start.is_some() {
        work.compute(|| {
            parent.motion_trial_with(
                motion,
                dt,
                |domain, sites| Ok(Epoch::support_at(domain, sites)?.geometry().into()),
                |velocity| {
                    let stamp = Instant::now();
                    let state = parent.restage_motion(velocity);
                    refresh = stamp.elapsed();
                    state
                },
            )
        })
    } else {
        work.compute(|| parent.motion_trial(motion, dt))
    };
    work.finish(start, |p, t| {
        p.motion += t - refresh;
        p.restaging += refresh;
    });
    next
}

pub(super) fn certify(
    sim: &PeriodicMhd3,
    dt: f64,
    budget: usize,
    plan: Option<&Plan<'_>>,
    work: &mut Work<'_>,
) -> Result<bool> {
    let start = work.start();
    let indexed = match plan {
        Some(plan) => plan.check(sim, dt, budget, work),
        None => work.compute(|| sim.check_smooth_interval(dt, Some(budget))),
    };
    work.finish(start, |p, t| p.path_proof += t);
    indexed
}

#[cfg(test)]
mod tests {
    use super::super::super::moving_tests::cloud;
    use super::*;
    use parallel::layout::LocalLayout;

    #[test]
    fn path_packets_bind_generation_ordinal_and_outcome() {
        let epoch = [4; 32];
        let mut bytes = packet(&epoch, 0, Ok(true));
        assert_eq!(bytes.len(), 33);
        assert!(verify(&epoch, 0, &bytes).unwrap());
        assert!(verify(&epoch, 1, &bytes).is_err());
        assert!(verify(&[5; 32], 0, &bytes).is_err());
        assert!(verify(&epoch, 0, &bytes[..32]).is_err());
        bytes[0] = 0;
        assert!(verify(&epoch, 0, &bytes).is_err());
        assert!(!verify(&epoch, 0, &packet(&epoch, 0, Ok(false))).unwrap());
        let error = packet(&epoch, 0, Err(GeometryError3::ResourceLimit("test")));
        assert!(!verify(&epoch, 0, &error).unwrap_err().is::<NeedsEvent>());
    }

    #[test]
    fn first_event_and_inadequate_image_budget_match_the_serial_proof() -> Result<()> {
        // Break a degenerate Cartesian support at t=0. Only the path
        // predicates consume this probe velocity, never a fluid stage.
        let mut sim = cloud(false, false)?;
        let first = sim.geometry().cells()[0].generator.id;
        sim.velocity.get_mut(&first).unwrap()[0] += 0.125;
        let dt = 2_f64.powi(-20);
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        for owner_proofs in [false, true] {
            let plan = Plan {
                layout: &layout,
                owners: vec![0; 64],
                rank: 0,
                compact: false,
                local_lloyd: false,
                owner_proofs,
            };
            for budget in [0, 100_000] {
                let a = sim.check_smooth_interval(dt, Some(budget)).unwrap_err();
                let b = plan
                    .check(&sim, dt, budget, &mut Work::default())
                    .unwrap_err();
                assert_eq!(a.to_string(), b.to_string());
                assert_eq!(b.is::<NeedsEvent>(), budget != 0);
                if let Some(event) = b.downcast_ref::<NeedsEvent>() {
                    assert_eq!((event.owner, event.width), (first, dt));
                }
            }
        }
        Ok(())
    }

    #[test]
    fn restaging_shares_only_the_fixed_parent_support() -> Result<()> {
        let parent = cloud(false, true)?;
        let input = parent.checkpoint_bytes(&[])?;
        let mut velocity = parent.velocity.clone();
        for v in velocity.values_mut() {
            v[2] += 0.125;
        }
        let reference = parent.restage_motion(velocity.clone())?;
        let trial = restage(&parent, velocity)?;
        assert!(Arc::ptr_eq(&parent.epoch.support, &trial.epoch.support));
        assert!(!Arc::ptr_eq(&parent.epoch, &trial.epoch));
        assert_eq!(
            trial.checkpoint_bytes(&[])?,
            reference.checkpoint_bytes(&[])?
        );
        assert_eq!(parent.checkpoint_bytes(&[])?, input);
        Ok(())
    }
}
