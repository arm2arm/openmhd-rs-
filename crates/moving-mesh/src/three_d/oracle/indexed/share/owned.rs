//! Strictly partitioned periodic geometry for the moving-wave peers.
//! Unlike the reference builder, even a rejected trial may not gather all
//! coordinates or stream all cell measures. Empty ranks participate throughout.
use super::*;
use exchange::*;
use sites::Patch;

mod exchange;
mod faces;
mod sites;

type Published = (Vec<CellGeometry3>, Vec<SharedFace3>, Vec<FaceSupport3>);

fn encoders(team: &Team) -> Vec<Encoder> {
    (0..team.peers.size()).map(|_| Encoder::new()).collect()
}

fn support_bytes(p: &FaceVertexSupports3) -> usize {
    p.capacity() * size_of::<Vec<VertexPlane3>>()
        + p.iter()
            .map(|s| s.capacity() * size_of::<VertexPlane3>())
            .sum::<usize>()
}

impl OwnedGeometry3 {
    /// Collective, including empty ranks. Supply only local generators in
    /// increasing ID order, with disjoint increasing ID ranges by rank.
    /// Use a fresh shared generation on every attempt. No reference fallback.
    /// The halo certifies the owned cells, their incident polygons and all
    /// vertex supports at this instant. Ghost cells supply measures only.
    pub fn build(
        domain: Domain3,
        generation: u64,
        local: &[Generator3],
        peers: Arc<dyn Peers>,
    ) -> Wire<Self> {
        let team = Team::new(peers, domain, generation, local)?;
        let mut stats = OwnedGeometryStats3 {
            owned: local.len(),
            ..Default::default()
        };
        let mut radius =
            0.9 * domain.width.into_iter().fold(0., f64::max) / (team.total as f64).cbrt();
        team.agree_radius(radius)?;
        loop {
            if !radius.is_finite() || radius <= 0. || stats.rounds >= 32 {
                return Err("unavailable owned geometry radius certificate".into());
            }
            stats.rounds += 1;
            let patch = timed(Some(&*team.peers), "owned sites", || {
                Patch::request(&team, local, radius, &mut stats)
            })?;
            let trial = timed(Some(&*team.peers), "owned clip", || {
                patch.clip(&team, &mut stats)
            });
            let trial = match trial {
                Err(GeometryError3::InvalidTopology("indexed vertex outside covering radius")) => {
                    Ok(None)
                }
                other => text(other).map(Some),
            };
            let trial = team.agree("clip", trial)?;
            let mut retry = [f64::from(u8::from(trial.is_none()))];
            team.peers.most(&mut retry)?;
            if retry[0] != 0. {
                radius *= 1.25;
                continue;
            }
            let trial = trial.ok_or("inconsistent radius vote")?;
            let (owned, faces, support) = timed(Some(&*team.peers), "owned faces", || {
                trial.close(&team, &patch, &mut stats)
            })?;
            let cells = timed(Some(&*team.peers), "ghost measures", || {
                patch.measures(&team, &mut stats, owned)
            })?;
            stats.ghosts = cells.len() - stats.owned;
            let epoch = team.agree(
                "epoch",
                NEXT_EPOCH
                    .try_update(AtomicOrdering::SeqCst, AtomicOrdering::SeqCst, |v| {
                        v.checked_add(1)
                    })
                    .map(GeometryEpoch3)
                    .map_err(|_| "geometry epochs exhausted".into()),
            )?;
            let mut mesh = Self {
                domain,
                rank: team.rank,
                generation: team.generation,
                certificate: team.key,
                epoch,
                owners: patch.owners,
                cells,
                faces,
                support,
                stats,
            };
            mesh.stats.retained_bytes = mesh.storage();
            mesh.stats.temporary_bytes = stats.peak_index_bytes
                + stats.peak_clip_bytes
                + stats.peak_exchange_bytes
                + stats.peak_staging_bytes;
            return Ok(mesh);
        }
    }

    /// Build a separate trial. Dropping it rolls back all subscriptions.
    /// Velocities follow the order of owned_cells(), with no ghost rows.
    pub fn drift(
        &self,
        generation: u64,
        velocity: &[Vec3],
        dt: f64,
        peers: Arc<dyn Peers>,
    ) -> Wire<Self> {
        use mhd_parallel::layout::Layout;
        // Never mix a rejected endpoint on one rank with the accepted
        // parent on another, even if they have the same local ID ranges.
        peers::PeerLayout::new(peers.clone()).agree(&self.certificate)?;
        let endpoints = || -> Wire<Vec<_>> {
            if peers.rank() != self.rank
                || generation <= self.generation
                || velocity.len() != self.stats.owned
                || !dt.is_finite()
                || dt <= 0.
                || velocity.iter().flatten().any(|v| !v.is_finite())
            {
                return Err("invalid generation, rank or drift inputs".into());
            }
            self.owned_cells()
                .zip(velocity)
                .map(|((_, c), &v)| {
                    text(crate::three_d::advance::drift(
                        self.domain,
                        c.generator,
                        v,
                        dt,
                    ))
                })
                .collect()
        };
        let local = collective(&*peers, "drift", endpoints())?;
        let mut times = [dt, -dt];
        peers.most(&mut times)?;
        if times[0] != -times[1] {
            return Err("inconsistent drift intervals".into());
        }
        let mut next = Self::build(self.domain, generation, &local, peers)?;
        next.stats.temporary_bytes += local.capacity() * size_of::<Generator3>();
        Ok(next)
    }

    fn storage(&self) -> usize {
        let mut bytes = size_of::<Self>()
            + self.owners.capacity() * size_of::<usize>()
            + self.cells.capacity() * size_of::<CellGeometry3>()
            + self.faces.capacity() * size_of::<SharedFace3>()
            + self.support.capacity() * size_of::<FaceSupport3>();
        for c in &self.cells {
            bytes += size_of::<Tensor3>() + c.incidences.capacity() * size_of::<FaceIncidence3>();
        }
        for (f, s) in self.faces.iter().zip(&self.support) {
            bytes += size_of::<FaceDetails3>()
                + f.polygon.capacity() * size_of::<Vec3>()
                + support_bytes(&s.planes);
            if let Some(fan) = f.local_fan() {
                bytes += size_of::<LocalFaceFan>()
                    + std::mem::size_of_val(&*fan.offsets)
                    + std::mem::size_of_val(&*fan.triangle_areas);
            }
        }
        bytes
    }
}
