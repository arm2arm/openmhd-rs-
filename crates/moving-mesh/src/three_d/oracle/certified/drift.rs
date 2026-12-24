//! Build the clipping index from owned drifts and a certified 2R halo.
//! The existing field and clock consumers still require a complete ordered
//! output. Replay surviving bisectors outside the halo from the immutable
//! path, never from a previous rounded endpoint.
use super::*;
use crate::three_d::advance::{check_velocities, drift};
use mhd_parallel::layout::Layout;
use publish::flux::Assignment;
use publish::{BLOCKS, FLUX, FULL, LOCAL_MOMENTS, OWNED, REPLAY, REPLAY_FLUX, VERTICES};

pub(super) struct Drift<'a> {
    pub(super) path: &'a GeneratorPath3,
    pub(super) velocities: &'a BTreeMap<CellId, Vec3>,
    pub(super) dt: f64,
}

impl Drift<'_> {
    pub(super) fn at(&self, i: usize) -> Wire<Generator3> {
        let g = *self
            .path
            .sites()
            .get(i)
            .ok_or("invalid drift site ordinal")?;
        let w = *self
            .velocities
            .get(&g.id)
            .ok_or("missing generator velocity")?;
        mesh(drift(self.path.domain(), g, w, self.dt))
    }

    fn generation(&self, owners: &[usize], incident: bool) -> Wire<[u8; 32]> {
        let sites = self.path.sites();
        if self.path.domain().boundary != Boundary3::Periodic || owners.len() != sites.len() {
            return Err("invalid periodic drift cut".into());
        }
        check_velocities(sites.iter().map(|g| g.id), self.velocities, self.dt)
            .map_err(|e| e.to_string())?;
        // Discovery binds domain, persistent IDs and rank directory as
        // well. Agreement must cover velocities even outside this halo.
        let mut key = digest(&[
            b"ordered-periodic-drift-v1",
            &self.dt.to_bits().to_le_bytes(),
            &[u8::from(incident)],
        ]);
        for tile in sites.chunks(TILE) {
            let mut stamp = Encoder::new();
            for g in tile {
                stamp.floats(&g.position);
                for w in g.winding.0 {
                    stamp.u64(w as u64);
                }
                stamp.floats(&self.velocities[&g.id]);
            }
            key = digest(&[&key, &stamp.finish()]);
        }
        Ok(key)
    }

    fn index(
        &self,
        key: [u8; 32],
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        wide: bool,
    ) -> Wire<(IndexedPeriodicFaces3, [u8; 32])> {
        let rank = layout.rank();
        let indices: Vec<_> = owners
            .iter()
            .enumerate()
            .filter_map(|(i, &r)| (r == rank).then_some(i))
            .collect();
        let local = agree(
            layout,
            on_team(team, || {
                crate::parallel::map(indices.len(), |j| self.at(indices[j]))
                    .into_iter()
                    .collect::<Wire<Vec<_>>>()
            }),
        )?;
        let domain = self.path.domain();
        let cloud = HalfSpaceOracle3::drift_index(
            domain,
            key,
            self.path.sites(),
            owners,
            &local,
            layout,
            wide,
        )?;
        agree(
            layout,
            on_team(team, || self.verify(&cloud.0.clipping(true))),
        )?;
        Ok(cloud)
    }

    fn verify(&self, work: &OwnerClipping<'_>) -> Wire<()> {
        for (i, g) in work.generators.iter().enumerate() {
            let h = self.at(work.global(i))?;
            if g.id != h.id
                || g.winding != h.winding
                || g.position.map(f64::to_bits) != h.position.map(f64::to_bits)
            {
                return Err("periodic clip site disagrees with generator path".into());
            }
        }
        Ok(())
    }
}

impl HalfSpaceOracle3 {
    /// Clip and pair polygons only on incident ranks. Publish the checked
    /// binary64 metrics for the current global stencil and face schedulers.
    /// No remote exact polygons are reconstructed outside the incident halo.
    pub fn build_paired_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        Self::paired_drift::<FULL>(path, velocities, dt, owners, layout, team, None)
    }

    /// Keep vertex and triangle arrays only on faces touching an owned
    /// cell. The complete scalar metric and incidence catalogue remains
    /// available. Use checked_polygon or oriented_faces to request vertices.
    /// All ranks must select the same protocol, including empty ranks.
    pub fn build_incident_polygon_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        Self::paired_drift::<VERTICES>(path, velocities, dt, owners, layout, team, None)
    }

    /// Keep a face's covariance on both incident owners and the single
    /// designated flux producer. All ranks compute the same producer map
    /// from the ordered first moments, even when a rank owns no cells.
    /// The callback must not perform communication or depend on local data.
    pub fn build_flux_moment_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: impl Fn(&ValidatedGeometry3) -> Wire<Vec<usize>> + Sync,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        Self::paired_drift::<FLUX>(
            path,
            velocities,
            dt,
            owners,
            layout,
            team,
            Some(Assignment::Rows(&producers)),
        )
    }

    /// Reconstruct the translation and unit normal from the immutable
    /// generator path. The sender retains all measured moments and both
    /// incident owners check the reconstructed bits. With a producer map,
    /// route surface covariances only to their consumers. Without a map,
    /// retain all covariances for the synchronized magnetic solve.
    pub fn build_replayed_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: Option<&publish::flux::Producers<'_>>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        if let Some(producers) = producers {
            Self::paired_drift::<REPLAY_FLUX>(
                path,
                velocities,
                dt,
                owners,
                layout,
                team,
                Some(Assignment::Rows(producers)),
            )
        } else {
            Self::paired_drift::<REPLAY>(path, velocities, dt, owners, layout, team, None)
        }
    }

    /// Replay periodic planes with one sealed metric block per contributing
    /// rank per tile. Keep the same global incidence order and restrict face
    /// covariances to incident ranks and flux producers.
    pub fn build_grouped_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: &publish::flux::Producers<'_>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        Self::paired_drift::<BLOCKS>(
            path,
            velocities,
            dt,
            owners,
            layout,
            team,
            Some(Assignment::Rows(producers)),
        )
    }

    /// Keep a complete ordered incidence fan only on the cell's owner.
    /// Other cells expose their checked integral measures and an empty
    /// incidence list. Use CellGeometry3::checked_incidences for traversal.
    /// As in the grouped build, the ordered shared surfaces remain global.
    pub fn build_owner_incidence_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: &publish::flux::Producers<'_>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        Self::paired_drift::<OWNED>(
            path,
            velocities,
            dt,
            owners,
            layout,
            team,
            Some(Assignment::Rows(producers)),
        )
    }

    /// Same owner fans and moment exchange, with one emitted rank for each
    /// face in the validated catalogue. The callback must use the global
    /// face order even on empty ranks. The full rank array is unnecessary.
    pub fn build_streamed_owner_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: &publish::flux::Stream<'_>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        Self::paired_drift::<OWNED>(
            path,
            velocities,
            dt,
            owners,
            layout,
            team,
            Some(Assignment::Stream(producers)),
        )
    }

    /// The limited-linear stage needs every cell volume and centroid,
    /// but only the owner retains the cell's central second moment.
    /// This route preserves the incident fans and the independent face
    /// covariance exchange. Use the complete cell route for average fits.
    pub fn build_local_moment_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: &publish::flux::Stream<'_>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        Self::paired_drift::<LOCAL_MOMENTS>(
            path,
            velocities,
            dt,
            owners,
            layout,
            team,
            Some(Assignment::Stream(producers)),
        )
    }

    /// Stage incident rows and ordered topology until assignment. For
    /// one tile the original blocks supply demanded measurements. Larger
    /// drifts stage compact measurements and release each tile promptly.
    /// The callback uses cell geometry and face endpoints. It must not
    /// request a dense export. Finish with distribute_owner_faces after
    /// checking that this drift admits a restricted operator.
    #[allow(clippy::too_many_arguments)]
    pub fn build_compact_owner_drift_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: &publish::flux::Stream<'_>,
        local_moments: bool,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        let jobs = Some(Assignment::Compact(producers));
        if local_moments {
            Self::paired_drift::<LOCAL_MOMENTS>(path, velocities, dt, owners, layout, team, jobs)
        } else {
            Self::paired_drift::<OWNED>(path, velocities, dt, owners, layout, team, jobs)
        }
    }

    fn paired_drift<const MODE: u8>(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        layout: &impl Layout,
        team: Option<&RankTeam>,
        producers: Option<Assignment<'_>>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        let motion = Drift {
            path,
            velocities,
            dt,
        };
        let stamp = agree(layout, motion.generation(owners, true))?;
        // A different choice changes the collective sequence.
        let review = matches!(
            MODE,
            FLUX | REPLAY | REPLAY_FLUX | BLOCKS | OWNED | LOCAL_MOMENTS
        );
        let compact = matches!(producers, Some(Assignment::Compact(_)));
        layout.agree(&[MODE, u8::from(review), u8::from(compact)])?;
        for wide in [false, true] {
            let key = digest(&[b"paired-drift-v1", &stamp, &[u8::from(wide)]]);
            let (cloud, epoch) = motion.index(key, owners, layout, team, wide)?;
            let work = cloud.clipping(true);
            let Some(paired) = work.paired(&epoch, owners, layout.rank(), layout, team, review)?
            else {
                continue;
            };
            let n = work.generators.len();
            let length = work.length;
            drop(cloud);
            let cut = SupportCut {
                owners,
                rank: layout.rank(),
            };
            let (mut result, cost, mut report) = paired.publish::<MODE, TILE>(
                &motion,
                cut,
                layout,
                team,
                length,
                ((n, wide), compact),
            )?;
            if let Some(assign) = producers {
                report.flux_moments = Some(publish::flux::complete(
                    &mut result.geometry,
                    cut,
                    assign,
                    epoch,
                    layout,
                    team,
                )?);
                if let Some(storage) = &mut report.publication_storage {
                    storage[5] = result.geometry.faces.capacity();
                }
            }
            return Ok((result, cost, report));
        }
        Err("insufficient sites for drift pairing".into())
    }

    /// An irregular periodic endpoint with a rank-local clipping index.
    /// The last count is the number of resident sites in that index.
    /// Only owners clip. Ordered certificate replay reconstructs complete
    /// cell and face metrics, optionally retaining only incident supports.
    pub fn build_drift_supported_periodic(
        path: &GeneratorPath3,
        velocities: &BTreeMap<CellId, Vec3>,
        dt: f64,
        owners: &[usize],
        incident: bool,
        layout: &impl Layout,
        team: Option<&RankTeam>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, usize)> {
        let motion = Drift {
            path,
            velocities,
            dt,
        };
        let key = agree(layout, motion.generation(owners, incident))?;
        let rank = layout.rank();
        let (cloud, epoch) = motion.index(key, owners, layout, team, false)?;
        let work = cloud.clipping(true);
        let mut catalog = Vec::new();
        let cut = incident.then_some(SupportCut { owners, rank });
        let (geometry, counts) = work.assemble_cut(
            &epoch,
            owners,
            layout,
            team,
            Some(&mut catalog),
            ReplaySource {
                cut,
                drift: Some(&motion),
            },
        )?;
        let mut output = SupportedGeometry3 {
            geometry,
            support: catalog,
            cartesian_product: false,
            support_ordinals: None,
            own_faces: None,
        };
        if let Some(cut) = cut {
            Self::retain_incident(&mut output, cut, layout)?;
        }
        Ok((output, counts, work.generators.len()))
    }
}

#[cfg(test)]
mod tests {
    use super::super::tests::{fixture, same_cells_and_faces};
    use super::*;
    use mhd_parallel::layout::LocalLayout;

    #[test]
    fn drift_replays_wrapped_nonsimple_supports() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let path = GeneratorPath3::new(start.geometry());
        let w = sites.iter().map(|g| (g.id, [2.25, -1.5, 0.875])).collect();
        let end = path.endpoints(&w, 1.).map_err(|e| e.to_string())?;
        let full = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &end))?;
        assert!(
            full.support
                .iter()
                .flat_map(|f| &f.planes)
                .any(|p| p.len() > 3)
        );
        for incident in [false, true] {
            let (got, cost, stored) = HalfSpaceOracle3::build_drift_supported_periodic(
                &path, &w, 1., &[0; 8], incident, &layout, None,
            )?;
            assert_eq!(stored, sites.len());
            assert_eq!(cost.owners, sites.len());
            same_cells_and_faces(full.geometry(), got.geometry());
            assert_eq!(got.support_ordinals().is_some(), incident);
            assert!(
                full.support
                    .iter()
                    .map(|s| &s.planes)
                    .eq(got.support.iter().map(|s| &s.planes))
            );
        }
        Ok(())
    }

    #[test]
    fn drift_binds_velocity_epoch_and_rejects_bad_inputs() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let path = GeneratorPath3::new(start.geometry());
        let mut w: BTreeMap<_, _> = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let run = |v: &BTreeMap<_, _>, dt, owners: &[usize]| {
            HalfSpaceOracle3::build_drift_supported_periodic(
                &path, v, dt, owners, false, &layout, None,
            )
        };
        let before = Drift {
            path: &path,
            velocities: &w,
            dt: 1.,
        };
        let stamp = before.generation(&[0; 8], false)?;
        assert_ne!(stamp, before.generation(&[0; 8], true)?);
        assert!(before.at(sites.len()).is_err());
        assert!(run(&w, 1., &[0; 7]).is_err());
        assert!(run(&w, 1., &[1; 8]).is_err());
        assert!(run(&w, 0., &[0; 8]).is_err());
        w.insert(sites[7].id, [1., 0., 0.]);
        let changed = Drift {
            path: &path,
            velocities: &w,
            dt: 1.,
        };
        assert_ne!(stamp, changed.generation(&[0; 8], false)?);
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        assert!(changed.verify(&cloud.clipping(true)).is_err());
        w.insert(sites[7].id, [f64::NAN; 3]);
        assert!(run(&w, 1., &[0; 8]).is_err());
        w.remove(&sites[0].id);
        assert!(run(&w, 1., &[0; 8]).is_err());
        Ok(())
    }
}
