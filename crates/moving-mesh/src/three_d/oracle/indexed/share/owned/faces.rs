//! Right clips travel to the lower-ID rank. Only that rank closes the
//! face. The receiver checks the exact set of keys it requested.
use super::*;
use std::collections::BTreeSet;

pub(super) struct Trial {
    assembly: assembly::PeriodicAssembly,
    sides: Vec<Encoder>,
    wanted: BTreeSet<FaceKey3>,
    costs: Vec<usize>,
}

impl Patch {
    pub fn clip(&self, team: &Team, stats: &mut OwnedGeometryStats3) -> Result<Trial> {
        let work = self.cloud.clipping(true);
        let mut trial = Trial {
            assembly: Default::default(),
            sides: encoders(team),
            wanted: BTreeSet::new(),
            costs: Vec::with_capacity(self.own.len()),
        };
        let batch = NonZeroUsize::new(crate::parallel::team_size().saturating_mul(16)).unwrap();
        let mut largest = 0;
        let (mut widest, mut buffered) = (0, 0);
        let result = crate::parallel::visit_ordered(
            self.own.len(),
            batch,
            NonZeroUsize::MIN,
            |i| {
                let mut piece = OwnerAssembly::default();
                work.append_owner(self.own.start + i, &mut piece)
                    .map(|()| piece)
            },
            |i, computed| {
                let mut piece = computed?;
                trial.costs.push(piece.budget.predicates);
                let mut bytes = 0;
                for side in piece.raw.values().flatten() {
                    let payload = raw_bytes(side);
                    bytes += payload;
                    widest = widest.max(payload);
                }
                largest = largest.max(bytes);
                piece.raw.retain(|&key, rows| {
                    rows.retain(|side| {
                        let Some(left) = side.plane.neighbour.filter(|_| side.plane.sign == -1)
                        else {
                            return true;
                        };
                        if self.own.contains(&left) {
                            return true;
                        }
                        write_side(
                            &mut trial.sides[self.owners[left]],
                            self.global[side.owner],
                            self.global[left],
                            side,
                        );
                        trial.wanted.insert(key);
                        false
                    });
                    !rows.is_empty()
                });
                // Budget boundaries are global even though the sides use local slots.
                trial.assembly.append(
                    self.global[self.own.start + i],
                    piece,
                    work.generators,
                    work.width,
                    work.length,
                )?;
                buffered = buffered.max(trial.assembly.buffered_sides());
                Ok::<_, GeometryError3>(())
            },
        );
        let live = if crate::parallel::team_size() == 1 {
            1
        } else {
            2 * batch.get()
        };
        // Include discarded rounds and both batches of an overlapped commit.
        let scratch = buffered * widest
            + live.min(self.own.len()) * largest
            + trial.costs.capacity() * size_of::<usize>();
        stats.peak_clip_bytes = stats.peak_clip_bytes.max(scratch);
        result?;
        Ok(trial)
    }
}

fn raw_bytes(side: &RawFace) -> usize {
    size_of::<RawFace>()
        + side.points.len() * (size_of::<Point>() + size_of::<Arc<Point>>())
        + side.integral.polygon.capacity() * size_of::<Vec3>()
        + support_bytes(&side.support)
}

impl Trial {
    pub fn close(
        mut self,
        team: &Team,
        patch: &Patch,
        stats: &mut OwnedGeometryStats3,
    ) -> Wire<Published> {
        let work = patch.cloud.clipping(true);
        let mut remote = 0;
        team.exchange(SIDES, stats, self.sides, |src, d, len| {
            let mut sides = Vec::new();
            while d.consumed().len() < len {
                let side = read_side(
                    d,
                    &work,
                    |i| patch.slot(i),
                    |right, left| patch.owners[right] == src && patch.own.contains(&left),
                )?;
                sides.push(side);
            }
            remote = remote.max(sides.iter().map(|(_, s)| raw_bytes(s)).sum::<usize>());
            text(self.assembly.append_sides(sides, work.generators))
        })?;
        stats.peak_clip_bytes += remote;
        let (mut cells, mut closed, mut quality) =
            team.agree("reciprocal polygons", text(self.assembly.into_parts()))?;
        stats.produced_faces = closed.len();
        let mut out = encoders(team);
        let mut export = || -> Wire<()> {
            for face in &closed {
                let (left, right, _) = ends(&face.face)?;
                if !patch.own.contains(&left) {
                    return Err("non-owner face producer".into());
                }
                if patch.own.contains(&right) {
                    continue;
                }
                let w = &mut out[patch.owners[right]];
                write_mapped(w, face, |i| patch.ordinal(i))?;
                write_mapped_polygon(w, face, |i| patch.ordinal(i));
            }
            Ok(())
        };
        team.agree("face producers", export())?;
        team.exchange(FACES, stats, out, |src, d, len| {
            while d.consumed().len() < len {
                let mut row = read_closed(d, work.generators, |i| patch.slot(i))?;
                let (left, right, image) = ends(&row.face)?;
                let mut p = read_polygon(d)?;
                if patch.owners[left] != src
                    || !patch.own.contains(&right)
                    || !self.wanted.remove(&row.face.key)
                    || p.key != (patch.global[left], patch.global[right], image)
                    || p.corners.len() < 3
                    || p.planes.len() != p.corners.len()
                {
                    return Err("unrequested or inconsistent incident polygon".into());
                }
                for plane in p.planes.iter_mut().flatten() {
                    plane.neighbour = patch.slot(plane.neighbour as usize)? as u32;
                }
                row.face.detail = Some(SharedFace3::details(
                    text(row.face.covariance())?,
                    p.local_fan,
                ));
                row.face.polygon = p.corners;
                row.support.planes = p.planes;
                closed.push(row);
            }
            Ok(())
        })?;
        team.agree(
            "incident faces",
            if self.wanted.is_empty() && cells.len() == patch.own.len() {
                Ok(())
            } else {
                Err("missing incident geometry".into())
            },
        )?;
        closed.sort_unstable_by_key(|row| row.face.key);
        stats.peak_staging_bytes = cells.capacity() * size_of::<CellGeometry3>()
            + closed.capacity() * size_of::<ClosedFace>();
        let mut faces = Vec::with_capacity(closed.len());
        let mut support = Vec::with_capacity(closed.len());
        let publish = || -> Result<()> {
            for row in closed {
                row.publish_to(
                    |i, inc| {
                        if patch.own.contains(&i) {
                            cells[i - patch.own.start].incidences.push(inc)
                        }
                    },
                    &mut faces,
                    Some(&mut support),
                )?;
            }
            validate_shared(&mut cells, &faces, work.length, &mut quality)
        };
        team.agree("owned closure", text(publish()))?;
        // Carry the compensated sum and the unfinished 512-cell tile across
        // rank cuts without collecting a global table of owner summaries.
        let [v, c, _, bad] = peers::ordered(&*team.peers, [0.; 4], |[v, c, mut cost, mut bad]| {
            let mut total = Sum::from_parts([v, c]);
            for ((j, cell), predicates) in
                team.ranges[team.rank].clone().zip(&cells).zip(self.costs)
            {
                if j.is_multiple_of(TILE) {
                    cost = 0.
                }
                cost += predicates as f64;
                if cost > clip::MAX_PREDICATES as f64 {
                    bad = 1.
                }
                total.add(cell.volume);
            }
            let [v, c] = total.parts();
            [v, c, cost, bad]
        })?;
        let expected = team.domain.width.into_iter().product::<f64>();
        let residual = ((v + c) / expected - 1.).abs();
        team.agree(
            "domain closure",
            if bad == 0. && residual.is_finite() && residual <= 1e-10 {
                Ok(())
            } else {
                Err(format!("tile overflow {bad}, volume residual {residual}"))
            },
        )?;
        Ok((cells, faces, support))
    }
}
