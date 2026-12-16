//! Periodic Lloyd prediction on a fixed ownership cut. The accepted
//! parent is shared. Only owners form trial endpoints and corrections.
use super::*;
use crate::three_d::{Boundary3, LloydCensus3, advance::drift};
use mhd_io::{Encoder, digest};
use mhd_parallel::{RankTeam, reduction::Reductions};

/// Counts describe completed geometry rebuilds. The peak includes imported
/// coordinates, excluding the existing parent and the velocity result.
#[derive(Debug)]
pub struct OwnerLloyd3 {
    pub velocities: BTreeMap<CellId, Vec3>,
    pub rebuilds: Vec<LloydCensus3>,
    pub peak_sites: usize,
    pub retries: usize,
}

fn agree<T>(layout: &impl Reductions, result: Result<T, LloydError3>) -> Result<T, LloydError3> {
    layout
        .agree(&[u8::from(result.is_ok())])
        .map_err(LloydError3::Layout)?;
    result
}

fn generation(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    owners: &[usize],
    layout: &impl Reductions,
    local: bool,
) -> Result<[u8; 32], LloydError3> {
    if local {
        let ids = start
            .cells()
            .iter()
            .zip(owners)
            .filter_map(|(c, &r)| (r == layout.rank()).then_some(&c.generator.id));
        check_flow(ids, flow, dt, config)?;
    } else {
        check_inputs(start, flow, dt, config)?;
    }
    let domain = start.domain();
    if domain.boundary != Boundary3::Periodic
        || layout.rank() >= layout.ranks().get()
        || owners.len() != start.cells().len()
        || owners.iter().any(|&r| r >= layout.ranks().get())
    {
        return Err(LloydError3::Layout("invalid periodic Lloyd cut".into()));
    }
    let mut stamp = Encoder::new();
    stamp.floats(&domain.anchor);
    stamp.floats(&domain.width);
    stamp.float(dt);
    stamp.usize(config.iterations);
    stamp.boolean(config.sound_speed_fraction.is_some());
    if let Some(f) = config.sound_speed_fraction {
        stamp.float(f);
    }
    // Hash the immutable parent in batches. No predicted coordinates enter
    // this agreement or the globally shared directory.
    let tag: &[u8] = if local {
        b"local-flow-lloyd-v1"
    } else {
        b"owner-lloyd-v1"
    };
    let mut key = digest(&[tag, &stamp.finish()]);
    for (tile, cut) in start.cells().chunks(512).zip(owners.chunks(512)) {
        let mut batch = Encoder::new();
        for (c, &r) in tile.iter().zip(cut) {
            let g = c.generator;
            batch.usize(r);
            batch.u64(g.id.entity().namespace());
            batch.u64(g.id.entity().counter());
            batch.floats(&g.position);
            for w in g.winding.0 {
                batch.u64(w as u64);
            }
            if !local {
                let q = flow[&g.id];
                batch.floats(&q.velocity);
                batch.float(q.sound_speed);
            }
        }
        key = digest(&[&key, &batch.finish()]);
    }
    Ok(key)
}

fn on_team<T: Send>(team: Option<&RankTeam>, f: impl FnOnce() -> T + Send) -> T {
    match team {
        Some(t) => t.install(f),
        None => f(),
    }
}

/// Solve the periodic gas-motion predictor using local coordinates for every
/// trial mesh, including the final checked rebuild. Communicate the final
/// velocity map once for restaging on the still-replicated parent. Uses
/// indexed clipping even for products. All ranks enter in the same order.
pub fn predict_owner_lloyd_velocities3<L: Reductions>(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    owners: &[usize],
    layout: &L,
    team: Option<&RankTeam>,
) -> Result<OwnerLloyd3, LloydError3> {
    let epoch = agree(
        layout,
        generation(start, flow, dt, config, owners, layout, false),
    )?;
    layout.agree(&epoch).map_err(LloydError3::Layout)?;
    predict(start, flow, dt, config, owners, layout, team, epoch)
}

/// Like `predict_owner_lloyd_velocities3`, with exactly this rank's gas rows.
/// All ranks agree on the same ownership, sites and final velocity map.
pub fn predict_local_flow_lloyd_velocities3<L: Reductions>(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    owners: &[usize],
    layout: &L,
    team: Option<&RankTeam>,
) -> Result<OwnerLloyd3, LloydError3> {
    let epoch = agree(
        layout,
        generation(start, flow, dt, config, owners, layout, true),
    )?;
    layout.agree(&epoch).map_err(LloydError3::Layout)?;
    // Rank commitments bind the velocities to the predicted geometry even
    // when an owner has no gas. Only these digests are common.
    let mut stamp = Encoder::new();
    stamp.usize(layout.rank());
    for q in flow.values() {
        stamp.floats(&q.velocity);
        stamp.float(q.sound_speed);
    }
    let mine = digest(&[&epoch, &stamp.finish()]);
    let ranks: Vec<_> = (0..layout.ranks().get()).collect();
    let rank = layout.rank();
    let stamps = layout
        .packets(&ranks, |i| {
            if i != rank {
                return Err("wrong local Lloyd producer".into());
            }
            Ok(mine.to_vec())
        })
        .map_err(LloydError3::Layout);
    let stamps = agree(
        layout,
        stamps.and_then(|rows| {
            if rows.len() != ranks.len()
                || rows.iter().any(|r| r.len() != 32)
                || rows[layout.rank()] != mine
            {
                return Err(LloydError3::Layout("invalid Lloyd flow commitments".into()));
            }
            Ok(rows)
        }),
    )?;
    let key = digest(&stamps.iter().map(Vec::as_slice).collect::<Vec<_>>());
    layout.agree(&key).map_err(LloydError3::Layout)?;
    predict(start, flow, dt, config, owners, layout, team, key)
}

#[allow(clippy::too_many_arguments)]
fn predict<L: Reductions>(
    start: &ValidatedGeometry3,
    flow: &BTreeMap<CellId, GasMotion3>,
    dt: f64,
    config: LloydConfig3,
    owners: &[usize],
    layout: &L,
    team: Option<&RankTeam>,
    epoch: [u8; 32],
) -> Result<OwnerLloyd3, LloydError3> {
    let directory: Vec<_> = start
        .cells()
        .iter()
        .zip(owners)
        .map(|(c, &r)| (c.generator.id, r))
        .collect();
    let local: Vec<_> = owners
        .iter()
        .enumerate()
        .filter_map(|(i, &r)| (r == layout.rank()).then_some(i))
        .collect();
    let domain = start.domain();
    let gas: Vec<_> = local.iter().map(|&i| flow[&directory[i].0]).collect();
    let mut velocity: Vec<_> = gas.iter().map(|q| q.velocity).collect();
    let endpoints = |w: &[Vec3]| {
        on_team(team, || {
            crate::parallel::map(local.len(), |j| {
                drift(domain, start.cells()[local[j]].generator, w[j], dt)
                    .map_err(LloydError3::Geometry)
            })
            .into_iter()
            .collect::<Result<Vec<_>, _>>()
        })
    };
    let advected = agree(layout, endpoints(&velocity))?;
    let mut rebuilds = Vec::new();
    let mut peak_sites = 0;
    let mut retries = 0;
    let mut key = epoch;
    for iteration in 0..=config.iterations {
        let updated;
        let sites = if iteration == 0 {
            &advected
        } else {
            updated = agree(layout, endpoints(&velocity))?;
            &updated
        };
        key = digest(&[&key, &(iteration as u64).to_le_bytes()]);
        let (geometry, cost, stored, retried) =
            HalfSpaceOracle3::predict_narrow_periodic(domain, key, &directory, sites, layout, team)
                .map_err(LloydError3::Layout)?;
        let same = geometry.rows().iter().map(|(g, _)| g).eq(sites.iter());
        agree(
            layout,
            if same {
                Ok(())
            } else {
                Err(LloydError3::FlowCatalogMismatch)
            },
        )?;
        rebuilds.push(cost);
        peak_sites = peak_sites.max(stored);
        retries += usize::from(retried);
        if iteration == config.iterations {
            break;
        }
        let next = agree(
            layout,
            on_team(team, || {
                crate::parallel::map(local.len(), |j| {
                    correct(
                        domain,
                        sites[j],
                        geometry.rows()[j].1,
                        advected[j],
                        gas[j],
                        dt,
                        config,
                    )
                })
                .into_iter()
                .collect::<Result<Vec<_>, _>>()
            }),
        )?;
        // Ranks with no cells contribute zero. A local fixed point is
        // insufficient because a neighbour can move in the next iteration.
        if layout.sum_words([i64::from(velocity != next)]) == [0] {
            break;
        }
        velocity = next;
    }
    // Bind each result to the agreed iteration and global ordinal. The
    // replicated path and checkpoint format still need all final velocities.
    let rows = layout.packets(owners, |i| {
        let j = local
            .binary_search(&i)
            .map_err(|_| "foreign Lloyd velocity")?;
        let mut row = Encoder::new();
        row.floats(&velocity[j]);
        let mut bytes = row.finish();
        let tag = digest(&[&key, &(i as u64).to_le_bytes(), &bytes]);
        bytes.extend_from_slice(&tag);
        Ok(bytes)
    });
    let rows = agree(layout, rows.map_err(LloydError3::Layout))?;
    let decode = || {
        if rows.len() != directory.len() {
            return Err(LloydError3::FlowCatalogMismatch);
        }
        let mut output = BTreeMap::new();
        for (i, row) in rows.iter().enumerate() {
            if row.len() != 56
                || row[24..] != digest(&[&key, &(i as u64).to_le_bytes(), &row[..24]])
            {
                return Err(LloydError3::Layout("wrong Lloyd velocity".into()));
            }
            let w: Vec3 = std::array::from_fn(|k| {
                f64::from_le_bytes(row[8 * k..8 * k + 8].try_into().unwrap())
            });
            if !w.iter().all(|v| v.is_finite())
                || local
                    .binary_search(&i)
                    .is_ok_and(|j| velocity[j].map(f64::to_bits) != w.map(f64::to_bits))
            {
                return Err(LloydError3::Layout("invalid Lloyd velocity".into()));
            }
            output.insert(directory[i].0, w);
        }
        Ok(output)
    };
    let velocities = agree(layout, decode())?;
    layout
        .agree(&digest(&rows.iter().map(Vec::as_slice).collect::<Vec<_>>()))
        .map_err(LloydError3::Layout)?;
    Ok(OwnerLloyd3 {
        velocities,
        rebuilds,
        peak_sites,
        retries,
    })
}
