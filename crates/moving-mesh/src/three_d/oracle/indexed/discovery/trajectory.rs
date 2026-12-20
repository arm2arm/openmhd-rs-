//! A search index for fixed-support certificates of owned cells only.
//! Bin membership is global. The affine trajectories travel only to
//! overlapping searches, including sites needed solely for a vertex tie.
use super::*;

const EXTREME: u64 = 0x4d335452414a0001;
const TRAJECTORIES: u64 = 0x4d335452414a0002;

/// This index cannot certify a halo cell. Its own neighbours may be absent.
pub struct OwnedKineticIndex3 {
    index: KineticPeriodicIndex3,
    owned: BTreeSet<CellId>,
    retained: usize,
}

fn extreme(
    points: impl IntoIterator<Item = Vec3>,
    weigh: &impl Fn(Vec3) -> Result<D>,
    direction: Ordering,
) -> Result<Option<Vec3>> {
    let mut chosen: Option<(D, Vec3)> = None;
    for point in points {
        let x = weigh(point)?;
        if let Some((best, _)) = &chosen {
            if x.cmp(best)? != direction {
                continue;
            }
        }
        chosen = Some((x, point));
    }
    Ok(chosen.map(|(_, v)| v))
}

// Send a real witness instead of rounding a dyadic squared norm to f64.
// Empty ranks take part without contributing an artificial extremum.
fn maximum(
    layout: &impl Layout,
    dir: Directory<'_>,
    key: &[u8; 32],
    binding: &[u8; 32],
    local: Option<Vec3>,
    weigh: &impl Fn(Vec3) -> Result<D>,
) -> Wire<(D, [u8; 32])> {
    let ranks: Vec<_> = (0..layout.ranks().get()).collect();
    let rank = layout.rank();
    let mut w = Encoder::new();
    w.bytes(key);
    w.usize(rank);
    w.bytes(binding);
    w.boolean(local.is_some());
    if let Some(q) = local {
        w.floats(&q);
    }
    let packet = seal(EXTREME, &w.finish());
    let blocks = layout.packets(&ranks, |src| {
        if src != rank {
            return Err("foreign motion witness".into());
        }
        Ok(packet.clone())
    })?;
    let decode = || -> Wire<D> {
        if blocks.len() != ranks.len() || blocks[rank] != packet {
            return Err("incomplete motion witnesses".into());
        }
        let mut active = vec![false; ranks.len()];
        for (_, r) in dir.rows() {
            active[r] = true;
        }
        let mut values = Vec::new();
        for (src, b) in blocks.iter().enumerate() {
            let mut r = Decoder::new(unseal(b, EXTREME)?);
            if r.bytes()? != key
                || r.usize()? != src
                || r.bytes()?.len() != 32
                || r.boolean()? != active[src]
            {
                return Err("wrong motion witness owner or generation".into());
            }
            if active[src] {
                let v = r.floats::<3>()?;
                if !v.iter().all(|x| x.is_finite()) {
                    return Err("invalid motion witness".into());
                }
                values.push(v);
            }
            r.finish()?;
        }
        let winner = mesh(extreme(values, weigh, Ordering::Greater))?.ok_or("no motion witness")?;
        mesh(weigh(winner))
    };
    let value = agree(layout, decode())?;
    let epoch = digest(&blocks.iter().map(Vec::as_slice).collect::<Vec<_>>());
    layout.agree(&epoch)?;
    Ok((value, epoch))
}

fn route(
    cut: &Cut<'_>,
    grid: &Grid,
    cover: &Cover,
    speeds: &BTreeMap<CellId, Vec3>,
    layout: &impl Layout,
) -> Wire<Vec<(usize, Generator3, Vec3)>> {
    let routes = cover.routes(cut.dir, cut.rank, layout.ranks().get(), grid.size);
    let send = || -> Wire<_> {
        let mut packets = cover.outgoing(cut.rank, cut.dir, cut.local, &routes)?;
        for (p, ids) in packets.iter_mut().zip(&routes.send) {
            if ids.is_empty() {
                continue;
            }
            // The embedded coordinate packet binds generation, endpoints
            // and the ordered list of global ordinals to these velocities.
            let mut w = Encoder::new();
            w.bytes(p);
            for &i in ids {
                w.floats(speeds.get(&cut.dir.id(i)).ok_or("missing trajectory")?);
            }
            *p = seal(TRAJECTORIES, &w.finish());
        }
        Ok(packets)
    };
    let out = agree(layout, send())?;
    let mut received = layout.peer_messages(&out)?;
    drop(out);
    let mut speeds = speeds.clone();
    for (p, ids) in received.iter_mut().zip(&routes.receive) {
        if ids.is_empty() {
            continue;
        }
        let mut r = Decoder::new(unseal(p, TRAJECTORIES)?);
        let coordinates = r.bytes()?;
        for &i in ids {
            let v = r.floats::<3>()?;
            if !v.iter().all(|x| x.is_finite()) || speeds.insert(cut.dir.id(i), v).is_some() {
                return Err("invalid incoming trajectory".into());
            }
        }
        r.finish()?;
        *p = coordinates.to_vec();
    }
    cut.collect(grid, cover, &routes, &received)?
        .into_iter()
        .map(|(i, g)| {
            let v = speeds.remove(&g.id).ok_or("unpaired trajectory")?;
            Ok((i, g, v))
        })
        .collect()
}

impl OwnedKineticIndex3 {
    /// Collective. The directory is sorted by stable ID. Each rank supplies
    /// exactly its own rows in that order, even after repartitioning.
    /// The common frame is the velocity of the first ID in the directory.
    pub fn discover(
        domain: Domain3,
        epoch: [u8; 32],
        directory: &[(CellId, usize)],
        local: &[(Generator3, Vec3)],
        frame: Vec3,
        duration: f64,
        layout: &impl Layout,
    ) -> Wire<Self> {
        Self::from_order(
            domain,
            epoch,
            Directory::Pairs(directory),
            local,
            frame,
            duration,
            layout,
        )
    }

    /// Use the accepted cells for stable IDs. Only the local sites and
    /// velocities are supplied to the trajectory exchange. The discovery
    /// and witness packets retain the explicit directory's wire format.
    pub fn discover_on_mesh(
        mesh: &ValidatedGeometry3,
        epoch: [u8; 32],
        owners: &[usize],
        local: &[(Generator3, Vec3)],
        frame: Vec3,
        duration: f64,
        layout: &impl Layout,
    ) -> Wire<Self> {
        Self::from_order(
            mesh.domain(),
            epoch,
            Directory::Accepted(mesh.cells(), owners),
            local,
            frame,
            duration,
            layout,
        )
    }

    fn from_order(
        domain: Domain3,
        epoch: [u8; 32],
        directory: Directory<'_>,
        local: &[(Generator3, Vec3)],
        frame: Vec3,
        duration: f64,
        layout: &impl Layout,
    ) -> Wire<Self> {
        let rank = layout.rank();
        let sites: Vec<_> = local.iter().map(|r| r.0).collect();
        let mut data = Encoder::new();
        data.floats(&frame);
        data.float(duration);
        let key = digest(&[b"trajectory-discovery-v1", &epoch, &data.finish()]);
        let (grid, mut cover, rounds) =
            HalfSpaceOracle3::occupied_cover(domain, key, directory, &sites, layout, false)?;
        let cut = Cut {
            domain,
            dir: directory,
            rank,
            local: &sites,
        };
        let speeds: BTreeMap<_, _> = local.iter().map(|(g, v)| (g.id, *v)).collect();
        let finite = frame
            .iter()
            .chain(speeds.values().flatten())
            .all(|v| v.is_finite());
        agree(
            layout,
            if duration.is_finite()
                && duration > 0.
                && finite
                && (directory.owner(0) != rank || speeds.get(&directory.id(0)) == Some(&frame))
            {
                Ok(())
            } else {
                Err("invalid trajectory frame, velocity or duration".into())
            },
        )?;
        let speed = |v: Vec3| {
            let q = vector_sub(&v.map(D::from_f64), &frame.map(D::from_f64))?;
            exact_dot(&q, &q)
        };
        let fastest = agree(
            layout,
            mesh(extreme(speeds.values().copied(), &speed, Ordering::Greater)),
        )?;
        let mut bind = Encoder::new();
        for v in speeds.values() {
            bind.floats(v);
        }
        let (squared, key) = maximum(
            layout,
            directory,
            &cover.key,
            &digest(&[&bind.finish()]),
            fastest,
            &speed,
        )?;
        cover.key = key;
        let bounds = || {
            let t = D::from_f64(duration);
            let motion = t.mul(&t)?.mul(&squared)?;
            // The rounded-up bin radii are safe for routing. Fetch all
            // broad images so the resource caps and counts match as well.
            let limit = KineticPeriodicIndex3::broad_limit(&cover.radius_squared, &motion)?;
            let offsets = candidate_offsets(grid.size, &grid.width, &limit, MAX_CANDIDATE_IMAGES)?;
            Ok((motion, offsets))
        };
        let (motion, offsets) = agree(layout, mesh(bounds()))?;
        cover.offsets = offsets;
        let rows = agree(layout, route(&cut, &grid, &cover, &speeds, layout))?;
        let point_cost = |v: Vec3| {
            let p = v.map(D::from_f64);
            let address = [
                interval(&grid.edges[0], &p[0])? as i64,
                interval(&grid.edges[1], &p[1])? as i64,
                interval(&grid.edges[2], &p[2])? as i64,
            ];
            corner_radius(&p, address, &grid.edges)
        };
        let local_radius = || -> Wire<_> {
            // Every bin with a local generator has every co-occupant in
            // this halo. Recompute its minimum corner radius exactly.
            let bins: BTreeSet<_> = rows
                .iter()
                .filter(|(i, _, _)| directory.owner(*i) == rank)
                .map(|(i, _, _)| cover.tags[*i] as usize / 256)
                .collect();
            let mut best = Vec::with_capacity(bins.len());
            for bin in bins {
                let mut points = Vec::new();
                for &i in &cover.bins[bin] {
                    let k = rows
                        .binary_search_by_key(&i, |r| r.0)
                        .map_err(|_| "missing bin witness")?;
                    points.push(rows[k].1.position);
                }
                best.push(
                    mesh(extreme(points, &point_cost, Ordering::Less))?
                        .ok_or("empty trajectory bin")?,
                );
            }
            mesh(extreme(best, &point_cost, Ordering::Greater))
        };
        let witness = agree(layout, local_radius())?;
        let (radius_squared, generation) =
            maximum(layout, directory, &key, &key, witness, &point_cost)?;
        let build = || -> Wire<Self> {
            if mesh(radius_squared.cmp(&cover.radius_squared))? == Ordering::Greater {
                return Err("trajectory cover exceeds routing bound".into());
            }
            let retained = rows.len();
            let mut sites = Vec::with_capacity(retained);
            let mut velocities = Vec::with_capacity(retained);
            for (i, g, v) in rows {
                if mesh(mesh(speed(v))?.cmp(&squared))? == Ordering::Greater {
                    return Err("trajectory exceeds motion bound".into());
                }
                sites.push((i, g));
                velocities.push(v);
            }
            let patch = PeriodicSitePatch3 {
                sites,
                size: grid.size as usize,
                rounds,
                radius_squared,
                generation,
            };
            let cloud = mesh(patch.into_index(domain, directory.len()))?;
            let index = mesh(KineticPeriodicIndex3::from_bins(
                domain,
                cloud.sites,
                velocities,
                duration,
                cloud.bins,
                motion,
            ))?;
            Ok(Self {
                index,
                owned: speeds.into_keys().collect(),
                retained,
            })
        };
        agree(layout, build())
    }

    /// Number of real trajectories in this rank's index, including owners.
    pub fn retained(&self) -> usize {
        self.retained
    }

    pub fn certify_tight_path(
        &self,
        owner: CellId,
        max_planes: usize,
    ) -> Result<(bool, [usize; 2])> {
        if !self.owned.contains(&owner) {
            return Err(GeometryError3::InvalidTopology("foreign trajectory owner"));
        }
        self.index.certify_tight_path(owner, max_planes)
    }
}

#[cfg(test)]
mod tests;
