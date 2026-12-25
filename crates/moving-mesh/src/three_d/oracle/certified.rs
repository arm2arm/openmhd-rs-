//! Prove the full periodic clip on the ledger owner. The rest of the
//! ranks need only the surviving bisectors and original defining triples.
//! In the local builder, only incident ranks match each pair of polygons.
//! The replicated builder publishes the complete geometry on every rank.
use super::*;
use mhd_io::{Decoder, Encoder, digest, seal, unseal};
use mhd_parallel::{RankTeam, layout::Exchange};
use std::num::NonZeroUsize;

mod drift;
use drift::Drift;
mod local;
mod patch;
mod publish;
pub use local::{LloydCensus3, LloydSchedule3};
pub use patch::LocalSupportedGeometry3;
enum Prepared<T, P = SupportedGeometry3> {
    Product(Box<P>),
    Irregular(T),
}

type Wire<T> = std::result::Result<T, String>;
const FORMAT: u64 = 0x564f_524f_434c_0001;
const PREDICTION: u64 = 0x564f_524f_434c_0002;
const LOCAL_SUPPORT: u64 = 0x564f_524f_434c_0005;
const INCIDENT_SUPPORT: u64 = 0x564f_524f_434c_0006;
const COMPACT_LIMIT: usize = 1 << 10;
const TILE: usize = HalfSpaceOracle3::MAX_GENERATORS;

/// Global counts for an epoch. Bytes count a single copy of each sealed
/// body, excluding the packet transport framing. Products need no clips.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub struct ClipCensus3 {
    pub owners: usize,
    pub candidate_planes: usize,
    pub retained_planes: usize,
    pub bytes: usize,
}

fn mesh<T>(r: Result<T>) -> Wire<T> {
    r.map_err(|e| e.to_string())
}

fn on_team<T: Send>(team: Option<&RankTeam>, f: impl FnOnce() -> T + Send) -> T {
    match team {
        Some(t) => t.install(f),
        None => f(),
    }
}

fn agree<T>(layout: &dyn Exchange, value: Wire<T>) -> Wire<T> {
    layout.agree_bytes(&[u8::from(value.is_ok())])?;
    value
}

fn generation(domain: Domain3, sites: &[Generator3], owners: &[usize]) -> [u8; 32] {
    let mut id = Encoder::new();
    id.u64(FORMAT);
    id.floats(&domain.anchor);
    id.floats(&domain.width);
    for (site, &rank) in sites.iter().zip(owners) {
        id.usize(rank);
        id.u64(site.id.entity().namespace());
        id.u64(site.id.entity().counter());
        id.floats(&site.position);
        for wind in site.winding.0 {
            id.u64(wind as u64);
        }
    }
    digest(&[&id.finish()])
}

/// Three defining planes, each indexed within the retained support.
/// Select the width from the validated plane count on both ends.
fn write_triple(e: &mut Encoder, triple: [i32; 3], compact: bool) {
    if compact {
        let [a, b, c] = triple;
        e.i32(a | (b << 10) | (c << 20));
    } else {
        for index in triple {
            e.i32(index);
        }
    }
}

fn read_triple(d: &mut Decoder<'_>, planes: usize, compact: bool) -> Wire<[usize; 3]> {
    let a = d.i32()? as usize;
    let triple = if compact {
        if a >> 30 != 0 {
            return Err("unused bits in predictive vertex".into());
        }
        [a & 1023, (a >> 10) & 1023, a >> 20]
    } else {
        [a, d.i32()? as usize, d.i32()? as usize]
    };
    if triple.iter().any(|&i| i >= planes) {
        return Err("unavailable vertex plane".into());
    }
    Ok(triple)
}

impl OwnerClipping<'_> {
    fn order(&self) -> Option<&indexed::SiteOrder> {
        self.bins.and_then(|b| b.order.as_ref())
    }

    fn global(&self, slot: usize) -> usize {
        self.order().map_or(slot, |o| o.global[slot])
    }

    fn slot(&self, global: usize) -> Wire<usize> {
        match self.order() {
            Some(order) => order
                .global
                .binary_search(&global)
                .map_err(|_| "missing periodic site in clip halo".into()),
            None if global < self.generators.len() => Ok(global),
            None => Err("invalid periodic site ordinal".into()),
        }
    }

    fn format(&self) -> u64 {
        if self.supported { FORMAT } else { PREDICTION }
    }

    fn certificate(&self, owner: usize, epoch: &[u8; 32]) -> Wire<Vec<u8>> {
        let planes = mesh(self.planes(self.slot(owner)?))?;
        let mut budget = Budget::default();
        let mut faces = mesh(self.clip(&planes, &mut budget))?;
        mesh(self.check_cover(&faces))?;
        faces.sort_by_key(|p| (planes[p.plane].key, planes[p.plane].sign));
        let mut e = Encoder::new();
        e.bytes(epoch);
        e.usize(owner);
        // Keep the original clipping cost separate from validation. The
        // receiver charges the same validation cost as finish_owner.
        e.usize(budget.predicates);
        e.usize(budget.planes);
        e.usize(budget.contacts);
        let signs = mesh(clip::validate(&faces, &planes, &mut budget))?;
        let active = signs.contacts();
        // Keep the six normalized self planes at their original indices.
        let mut slots = vec![usize::MAX; planes.len()];
        let count = active[6..].iter().filter(|&&b| b).count();
        e.usize(count);
        let compact = !self.supported && count + 6 <= COMPACT_LIMIT;
        for (k, i) in (0..planes.len())
            .filter(|&i| i < 6 || active[i])
            .enumerate()
        {
            slots[i] = k;
            if i >= 6 {
                let p = &planes[i];
                let [x, y, z] = p.wrapped_image.0;
                let image = (x + 1) * 9 + (y + 1) * 3 + z + 1;
                let peer = p.neighbour.ok_or("missing periodic peer")?;
                e.usize(self.global(peer) * 27 + image as usize);
            }
        }
        let index = |i| i32::try_from(slots[i]).map_err(|_| "missing active bisector");
        e.usize(faces.len());
        for f in faces {
            e.i32(index(f.plane)?);
            e.usize(f.vertices.len());
            for v in f.vertices {
                let [a, b, c] = v.defining;
                write_triple(&mut e, [index(a)?, index(b)?, index(c)?], compact);
            }
        }
        Ok(seal(self.format(), &e.finish()))
    }

    fn decode_certificate(
        &self,
        owner: usize,
        epoch: &[u8; 32],
        packet: &[u8],
    ) -> Wire<(OwnerAssembly, usize)> {
        self.decode_for_cut(owner, epoch, packet, None)
    }

    fn decode_for_cut(
        &self,
        owner: usize,
        epoch: &[u8; 32],
        packet: &[u8],
        cut: Option<SupportCut<'_>>,
    ) -> Wire<(OwnerAssembly, usize)> {
        self.decode_from(owner, epoch, packet, cut, |i| {
            let slot = self.slot(i)?;
            Ok((slot, self.generators[slot]))
        })
    }

    fn decode_from(
        &self,
        owner: usize,
        epoch: &[u8; 32],
        packet: &[u8],
        cut: Option<SupportCut<'_>>,
        pick: impl Fn(usize) -> Wire<(usize, Generator3)>,
    ) -> Wire<(OwnerAssembly, usize)> {
        let mut d = Decoder::new(unseal(packet, self.format())?);
        if d.bytes()? != epoch || d.usize()? != owner {
            return Err("wrong periodic clip epoch or owner".into());
        }
        let (owner, generator) = pick(owner)?;
        let original = Budget {
            predicates: d.usize()?,
            planes: d.usize()?,
            contacts: d.usize()?,
        };
        // A remote producer has a different compact view. Its original
        // cost includes inactive planes, which need not be sent.
        let maximum = self.order().map_or(self.generators.len(), |o| o.total) * 27 - 7;
        if original.planes > maximum
            || original.contacts > original.planes
            || (self.bins.is_none() && original.planes != maximum)
            || !Budget::default().can_append(&original)
        {
            return Err("invalid periodic clipping cost".into());
        }
        let count = d.count(8)?;
        if count > original.planes {
            return Err("excess periodic planes".into());
        }
        let mut planes = mesh(box_planes_for(owner, generator, self.domain, self.width))?;
        let mut previous = None;
        for _ in 0..count {
            let code = d.usize()?;
            let (peer, other) = pick(code / 27)?;
            let image = Image3([9, 3, 1].map(|stride| ((code / stride) % 3) as i64 - 1));
            if previous.is_some_and(|p| p >= code)
                || (peer == owner && image.0.iter().filter(|&&v| v != 0).count() <= 1)
            {
                return Err("invalid periodic bisector order".into());
            }
            previous = Some(code);
            planes.push(mesh(bisector(generator, other, peer, image, self.width))?);
        }
        let mut extra = Budget::default();
        let n = d.count(12)?;
        if !(4..=clip::MAX_FACES).contains(&n) {
            return Err("invalid clipped face count".into());
        }
        let index = |d: &mut Decoder<'_>| -> Wire<usize> {
            let k = d.i32()? as usize;
            if k >= planes.len() {
                return Err("unavailable clipping plane".into());
            }
            Ok(k)
        };
        let compact = !self.supported && planes.len() <= COMPACT_LIMIT;
        let mut faces = Vec::with_capacity(n);
        let (mut copies, mut left) = (0, 0);
        for _ in 0..n {
            let plane = index(&mut d)?;
            let size = d.count(if compact { 4 } else { 12 })?;
            if !(3..=256).contains(&size) {
                return Err("invalid polygon vertex count".into());
            }
            copies += size;
            if planes[plane].sign == 1 {
                left += size;
            }
            let mut vertices = Vec::with_capacity(size);
            for _ in 0..size {
                let triple = read_triple(&mut d, planes.len(), compact)?;
                vertices.push(mesh(clip::intersection(triple, &planes, &mut extra))?);
            }
            faces.push(clip::Polygon { plane, vertices });
        }
        d.finish()?;
        mesh(self.check_cover(&faces))?;
        let mut piece = OwnerAssembly::default();
        mesh(self.finish_owner_for(owner, generator, &planes, faces, &mut piece, cut))?;
        // validate proved manifold and Euler closure above. The serial
        // predicate ledger visits each distinct vertex once per plane,
        // then each canonical (positive) face vertex once per plane.
        let vertices = copies / 2 + 2 - n;
        let omitted = original.planes - count;
        // A temporary prediction needs no derivative supports. Preserve
        // the supported builder's predicate limit, including all six box
        // planes, even when skipping that last support inventory.
        let left_planes = if self.supported {
            omitted
        } else {
            original.planes + 6
        };
        let mut cost = original;
        let missing = Budget {
            predicates: omitted
                .checked_mul(vertices)
                .and_then(|n| n.checked_add(left_planes.checked_mul(left)?))
                .ok_or("periodic clip work overflow")?,
            ..Default::default()
        };
        for part in [piece.budget, missing] {
            if !cost.can_append(&part) {
                return Err("periodic clip predicate limit".into());
            }
            cost.append(part);
        }
        piece.budget = cost;
        Ok((piece, planes.len()))
    }
}

impl HalfSpaceOracle3 {
    /// Complete face and cell metrics for mixed clocks, with the exact
    /// vertex catalogue stored only on incident ranks. The full clipping
    /// and pair checks, budget and order are identical to the dense path.
    /// The separate generation prevents a mixed full/incident collective.
    pub fn build_incident_supported_periodic<L: mhd_parallel::layout::Layout>(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        layout: &L,
        team: Option<&RankTeam>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3)> {
        let cut = SupportCut {
            owners,
            rank: layout.rank(),
        };
        let mut catalog = Vec::new();
        let assembled = Self::with_product(
            domain,
            sites,
            owners,
            layout,
            INCIDENT_SUPPORT,
            |_| {
                if cut.rank < layout.ranks().get() {
                    Self::product_with_support(domain, sites, Some(cut))
                } else {
                    Err(GeometryError3::InvalidLocalIndex)
                }
            },
            |work, epoch| {
                work.assemble_cut(
                    epoch,
                    owners,
                    layout,
                    team,
                    Some(&mut catalog),
                    ReplaySource {
                        cut: Some(cut),
                        drift: None,
                    },
                )
            },
        )?;
        let (mut output, counts) = match assembled {
            Prepared::Product(s) => (*s, ClipCensus3::default()),
            Prepared::Irregular((geometry, counts)) => (
                SupportedGeometry3 {
                    geometry,
                    support: catalog,
                    cartesian_product: false,
                    support_ordinals: None,
                    own_faces: None,
                },
                counts,
            ),
        };
        Self::retain_incident(&mut output, cut, layout)?;
        Ok((output, counts))
    }

    fn retain_incident(
        output: &mut SupportedGeometry3,
        cut: SupportCut<'_>,
        layout: &dyn Exchange,
    ) -> Wire<()> {
        let filtered = (|| -> Wire<Vec<usize>> {
            let faces = output.geometry.faces();
            if faces.len() != output.support.len() {
                return Err("incomplete vertex support catalogue".into());
            }
            let mut ids = Vec::new();
            for (j, (f, s)) in faces.iter().zip(&output.support).enumerate() {
                let right = f.right.ok_or("missing periodic support neighbour")? as usize;
                if cut.incident(f.left as usize, right) {
                    if s.planes.len() != f.polygon.len() || s.planes.is_empty() {
                        return Err("missing incident vertex support".into());
                    }
                    ids.push(j);
                } else if !s.planes.is_empty() {
                    return Err("unexpected remote vertex support".into());
                }
            }
            Ok(ids)
        })();
        let ids = agree(layout, filtered)?;
        output.support.retain(|f| !f.planes.is_empty());
        output.support.shrink_to_fit();
        output.support_ordinals = Some(ids.into());
        Ok(())
    }

    /// Build a supported moving epoch in increasing permanent-ID order.
    /// Each entry of owners names the clipping rank for the corresponding
    /// generator. The team runs CPU work only. Exchange is always called
    /// from the caller's thread, including on ranks with no local cells.
    pub fn build_supported_owned_periodic(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3)> {
        let mut support = Vec::new();
        let (geometry, cartesian_product, report) =
            Self::build_owned(domain, sites, owners, layout, team, Some(&mut support))?;
        Ok((
            SupportedGeometry3 {
                geometry,
                support,
                support_ordinals: None,
                own_faces: None,
                cartesian_product,
            },
            report,
        ))
    }

    /// Temporary predictive Lloyd tessellation with full polygon and
    /// closure checks. No derivative support is exposed or required.
    pub fn predict_owned_periodic(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
    ) -> Wire<(ValidatedGeometry3, ClipCensus3)> {
        let (geometry, _, report) = Self::build_owned(domain, sites, owners, layout, team, None)?;
        Ok((geometry, report))
    }

    fn build_owned(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        mut catalog: Option<&mut Vec<FaceSupport3>>,
    ) -> Wire<(ValidatedGeometry3, bool, ClipCensus3)> {
        let format = if catalog.is_some() {
            FORMAT
        } else {
            PREDICTION
        };
        // A product already has the support catalogue. Only irregular
        // geometry needs the caller's catalogue during clipping.
        let result = Self::with_clipping(domain, sites, owners, layout, format, |work, epoch| {
            work.assemble_certificates(epoch, owners, layout, team, catalog.as_deref_mut())
        })?;
        match result {
            Prepared::Product(regular) => {
                if let Some(output) = catalog {
                    *output = regular.support;
                }
                Ok((regular.geometry, true, ClipCensus3::default()))
            }
            Prepared::Irregular((geometry, report)) => Ok((geometry, false, report)),
        }
    }

    fn with_clipping<T>(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        layout: &dyn Exchange,
        format: u64,
        compute: impl FnOnce(&OwnerClipping<'_>, &[u8; 32]) -> Wire<T>,
    ) -> Wire<Prepared<T>> {
        Self::with_product(
            domain,
            sites,
            owners,
            layout,
            format,
            |_| Self::try_supported_product(domain, sites),
            compute,
        )
    }

    fn with_product<T, P>(
        domain: Domain3,
        sites: &[Generator3],
        owners: &[usize],
        layout: &dyn Exchange,
        format: u64,
        product: impl FnOnce(&[u8; 32]) -> Result<Option<P>>,
        compute: impl FnOnce(&OwnerClipping<'_>, &[u8; 32]) -> Wire<T>,
    ) -> Wire<Prepared<T, P>> {
        let supported = matches!(format, FORMAT | LOCAL_SUPPORT | INCIDENT_SUPPORT);
        let valid = domain.boundary == Boundary3::Periodic
            && sites.len() == owners.len()
            && sites.windows(2).all(|p| p[0].id < p[1].id)
            && owners.iter().all(|&r| r < layout.rank_count().get());
        let epoch = generation(domain, sites, owners);
        let epoch = if format == FORMAT {
            epoch
        } else {
            digest(&[&format.to_le_bytes(), &epoch])
        };
        layout.agree_bytes(if valid {
            &epoch
        } else {
            b"invalid clip owners"
        })?;
        if !valid {
            return Err("invalid periodic clip ownership".into());
        }
        let product = agree(layout, mesh(product(&epoch)))?;
        if let Some(regular) = product {
            return Ok(Prepared::Product(Box::new(regular)));
        }
        let width = domain.width.map(D::from_f64);
        let cloud = agree(
            layout,
            (sites.len() >= Self::MAX_GENERATORS)
                .then(|| mesh(IndexedPeriodicFaces3::new(domain, sites)))
                .transpose(),
        )?;
        let work = match &cloud {
            Some(cloud) => cloud.clipping(supported),
            None => OwnerClipping {
                generators: sites,
                domain,
                width: &width,
                length: domain.width.into_iter().fold(0.0, f64::max),
                motion_bounds: false,
                bins: None,
                supported,
            },
        };
        compute(&work, &epoch).map(Prepared::Irregular)
    }
}

#[derive(Default)]
struct ReplaySource<'a> {
    cut: Option<SupportCut<'a>>,
    drift: Option<&'a Drift<'a>>,
}

impl OwnerClipping<'_> {
    fn assemble_certificates(
        &self,
        epoch: &[u8; 32],
        owners: &[usize],
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        catalog: Option<&mut Vec<FaceSupport3>>,
    ) -> Wire<(ValidatedGeometry3, ClipCensus3)> {
        self.assemble_cut(
            epoch,
            owners,
            layout,
            team,
            catalog,
            ReplaySource::default(),
        )
    }
    fn assemble_cut(
        &self,
        epoch: &[u8; 32],
        owners: &[usize],
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        catalog: Option<&mut Vec<FaceSupport3>>,
        source: ReplaySource<'_>,
    ) -> Wire<(ValidatedGeometry3, ClipCensus3)> {
        let mut state = assembly::PeriodicAssembly::default();
        let mut report = ClipCensus3::default();
        let mut vertices = 0;
        for (tile, placement) in owners.chunks(TILE).enumerate() {
            let start = tile * TILE;
            let packets = agree(
                layout,
                layout.exchange(placement, &|i| self.certificate(start + i, epoch)),
            )?;
            let decoded = on_team(team, || -> Wire<()> {
                if packets.len() != placement.len() {
                    return Err("incomplete periodic certificate tile".into());
                }
                let batch =
                    NonZeroUsize::new(crate::parallel::team_size().saturating_mul(4)).unwrap();
                crate::parallel::visit_ordered(
                    packets.len(),
                    batch,
                    NonZeroUsize::MIN,
                    |i| match source.drift {
                        Some(path) => {
                            self.decode_from(start + i, epoch, &packets[i], source.cut, |j| {
                                let order = self.order().ok_or("missing drift directory")?;
                                let g = match order.global.binary_search(&j) {
                                    Ok(i) => self.generators[i],
                                    Err(_) => path.at(j)?,
                                };
                                Ok((j, g))
                            })
                        }
                        None => self.decode_for_cut(start + i, epoch, &packets[i], source.cut),
                    },
                    |i, value| -> Wire<()> {
                        let (piece, kept) = value?;
                        if self.bins.is_none() {
                            vertices += piece.retained_vertices;
                            if vertices > MAX_RAW_VERTICES {
                                return Err("retained raw vertex limit".into());
                            }
                        }
                        report.owners += 1;
                        report.bytes += packets[i].len();
                        report.retained_planes += kept;
                        report.candidate_planes += piece.budget.planes + 6;
                        mesh(state.append_with_sites(
                            start + i,
                            piece,
                            source.drift.is_none().then_some(self.generators),
                            self.width,
                            self.length,
                        ))
                    },
                )
            });
            agree(layout, decoded)?;
        }
        let geometry = agree(
            layout,
            on_team(team, || {
                mesh(state.finish(self.domain, self.length, catalog))
            }),
        )?;
        Ok((geometry, report))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;
    use mhd_parallel::layout::LocalLayout;

    pub(super) fn fixture() -> (Domain3, Vec<Generator3>) {
        let domain = Domain3 {
            anchor: [0.; 3],
            width: [1.; 3],
            boundary: Boundary3::Periodic,
        };
        // Offset parallel rows so this is not a Cartesian product. The
        // repeated z layers retain exact, non-simple Voronoi vertices.
        let sites = (0..8)
            .map(|i| Generator3 {
                id: CellId::new(EntityId::new(54, i)),
                position: [
                    0.125 + (i % 2) as f64 * 0.5 + ((i / 2) % 2) as f64 / 32.,
                    0.25 + ((i / 2) % 2) as f64 * 0.5,
                    0.25 + (i / 4) as f64 * 0.5,
                ],
                winding: Image3([i as i64 % 2, -1, 0]),
            })
            .collect();
        (domain, sites)
    }

    fn same_geometry(g: &ValidatedGeometry3, h: &ValidatedGeometry3) {
        // Epoch handles are intentionally fresh. Debug prints all
        // binary64 fields round-trip, including signed zeros and local fans.
        assert_eq!(format!("{:?}", g.quality()), format!("{:?}", h.quality()));
        same_cells_and_faces(g, h);
    }

    pub(super) fn same_cells_and_faces(g: &ValidatedGeometry3, h: &ValidatedGeometry3) {
        for (x, y) in g.cells().iter().zip(h.cells()) {
            assert_eq!(format!("{x:?}"), format!("{y:?}"));
        }
        assert_eq!(g.cells().len(), h.cells().len());
        assert_eq!(g.faces().len(), h.faces().len());
        for (x, y) in g.faces().iter().zip(h.faces()) {
            assert_eq!(format!("{x:?}"), format!("{y:?}"));
        }
    }

    fn same(a: &SupportedGeometry3, b: &SupportedGeometry3) {
        same_geometry(a.geometry(), b.geometry());
        assert!(
            a.support
                .iter()
                .flat_map(|f| &f.planes)
                .any(|p| p.len() > 3)
        );
        assert!(
            a.support
                .iter()
                .map(|f| &f.planes)
                .eq(b.support.iter().map(|f| &f.planes))
        );
    }

    // Model a completed allgather with two owners and an empty third
    // rank. Real transport and rank changes are exercised by the MPI driver.
    struct Replay(usize);
    impl mhd_parallel::layout::Layout for Replay {
        fn rank(&self) -> usize {
            self.0
        }
        fn ranks(&self) -> NonZeroUsize {
            NonZeroUsize::new(3).unwrap()
        }
        fn packets<F>(&self, owners: &[usize], compute: F) -> Wire<Vec<Vec<u8>>>
        where
            F: Fn(usize) -> Wire<Vec<u8>> + Send + Sync,
        {
            (0..owners.len()).map(compute).collect()
        }
    }

    #[test]
    fn restricted_supports_match_both_periodic_builders_and_reject_missing_faces() -> Wire<()> {
        for product in [false, true] {
            let (domain, mut sites) = fixture();
            if product {
                for (i, s) in sites.iter_mut().enumerate() {
                    s.position[0] = 0.125 + (i % 2) as f64 * 0.5;
                }
            }
            let w: BTreeMap<_, _> = sites
                .iter()
                .map(|s| {
                    (
                        s.id,
                        [0.25, -0.5, if product { s.position[2] } else { 0.125 }],
                    )
                })
                .collect();
            let owners = [0, 0, 0, 0, 1, 1, 1, 1];
            let (full, total) = HalfSpaceOracle3::build_supported_owned_periodic(
                domain,
                &sites,
                &owners,
                &Replay(0),
                None,
            )?;
            let baseline = mesh(PrescribedPolygonRates3::build(&full, &w))?;
            assert!(PrescribedPolygonRates3::build_incident(&full, &w).is_err());
            for rank in 0..3 {
                let (local, count) = HalfSpaceOracle3::build_incident_supported_periodic(
                    domain,
                    &sites,
                    &owners,
                    &Replay(rank),
                    None,
                )?;
                same_geometry(full.geometry(), local.geometry());
                assert_eq!(total, count);
                let ids: Vec<_> = full
                    .geometry()
                    .faces()
                    .iter()
                    .enumerate()
                    .filter_map(|(j, f)| {
                        (owners[f.left as usize] == rank
                            || owners[f.right.unwrap() as usize] == rank)
                            .then_some(j)
                    })
                    .collect();
                assert_eq!(local.support_ordinals(), Some(ids.as_slice()));
                assert_eq!(local.stored_supports(), ids.len());
                assert_eq!(ids.is_empty(), rank == 2);
                assert!(ids.len() < full.stored_supports());
                assert!(mesh(full.same_incident_vertex_supports(&local, &ids))?);
                assert!(
                    full.same_incident_vertex_supports(&local, &[usize::MAX])
                        .is_err()
                );
                assert!(full.same_periodic_vertex_supports(&local).is_err());
                assert!(PrescribedPolygonRates3::build(&local, &w).is_err());
                let rates = mesh(PrescribedPolygonRates3::build_incident(&local, &w))?;
                assert_eq!(rates.stored_polygon_rates(), ids.len());
                for j in 0..full.stored_supports() {
                    let old = mesh(full.geometry().face_ref(j))?;
                    let here = mesh(local.geometry().face_ref(j))?;
                    assert!(local.vertex_supports(old).is_err());
                    assert!(rates.face(old).is_err());
                    if ids.contains(&j) {
                        assert_eq!(
                            mesh(full.vertex_supports(old))?,
                            mesh(local.vertex_supports(here))?
                        );
                        assert_eq!(
                            format!("{:?}", mesh(baseline.face(old))?),
                            format!("{:?}", mesh(rates.face(here))?)
                        );
                    } else {
                        assert!(local.vertex_supports(here).is_err());
                        assert!(rates.face(here).is_err());
                    }
                }
            }
            assert!(
                HalfSpaceOracle3::build_incident_supported_periodic(
                    domain,
                    &sites,
                    &owners,
                    &Replay(3),
                    None
                )
                .is_err()
            );
            assert!(
                HalfSpaceOracle3::build_incident_supported_periodic(
                    domain,
                    &sites,
                    &owners[..7],
                    &Replay(0),
                    None
                )
                .is_err()
            );
        }
        Ok(())
    }

    #[test]
    fn exact_owner_supports_include_nonfacet_contacts_and_periodic_images() -> Wire<()> {
        let (domain, sites) = fixture();
        let owners = [0; 8];
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        let team = RankTeam::new(layout.0)?;
        let serial = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let (owned, counts) = HalfSpaceOracle3::build_supported_owned_periodic(
            domain,
            &sites,
            &owners,
            &layout,
            Some(&team),
        )?;
        same(&serial, &owned);
        assert_eq!(counts.owners, sites.len());
        assert_eq!(counts.candidate_planes, 8 * (8 * 27 - 1));
        assert!(counts.retained_planes < counts.candidate_planes && counts.bytes > 0);
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let serial = mesh(HalfSpaceOracle3::build_supported_indexed_periodic(
            domain, &sites,
        ))?;
        let mut support = Vec::new();
        let (geometry, _) = cloud.clipping(true).assemble_certificates(
            &generation(domain, &sites, &owners),
            &owners,
            &layout,
            None,
            Some(&mut support),
        )?;
        let indexed = SupportedGeometry3 {
            geometry,
            support,
            support_ordinals: None,
            own_faces: None,
            cartesian_product: false,
        };
        same(&serial, &indexed);
        Ok(())
    }

    #[test]
    fn prediction_reproduces_contact_geometry_and_cost() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::new(2).unwrap());
        let team = RankTeam::new(layout.0)?;
        let owners = [0; 8];
        let (full, total) = HalfSpaceOracle3::build_supported_owned_periodic(
            domain,
            &sites,
            &owners,
            &layout,
            Some(&team),
        )?;
        let (prediction, cost) = HalfSpaceOracle3::predict_owned_periodic(
            domain,
            &sites,
            &owners,
            &layout,
            Some(&team),
        )?;
        same_geometry(full.geometry(), &prediction);
        assert!(cost.bytes < total.bytes);
        assert_eq!(
            ClipCensus3 {
                bytes: total.bytes,
                ..cost
            },
            total
        );
        let epoch = generation(domain, &sites, &owners);
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let light = cloud.clipping(false);
        let regular = cloud.clipping(true);
        // Indexed clipping prunes the candidate set, so its work ledger
        // must be checked against the indexed supported build.
        let (indexed, reduced) =
            light.assemble_certificates(&epoch, &owners, &layout, None, None)?;
        let mut support = Vec::new();
        let (supported, original) =
            regular.assemble_certificates(&epoch, &owners, &layout, None, Some(&mut support))?;
        same_geometry(&supported, &indexed);
        assert!(reduced.bytes < original.bytes);
        assert_eq!(
            ClipCensus3 {
                bytes: original.bytes,
                ..reduced
            },
            original
        );
        same_cells_and_faces(&prediction, &indexed);
        let packet = light.certificate(0, &epoch)?;
        let (a, _) = light.decode_certificate(0, &epoch, &packet)?;
        let packet_full = regular.certificate(0, &epoch)?;
        let (b, _) = regular.decode_certificate(0, &epoch, &packet_full)?;
        assert_eq!(a.budget.predicates, b.budget.predicates);
        assert_eq!(a.budget.planes, b.budget.planes);
        assert_eq!(a.budget.contacts, b.budget.contacts);
        assert!(regular.decode_certificate(0, &epoch, &packet).is_err());
        assert!(light.decode_certificate(0, &epoch, &packet_full).is_err());
        assert!(light.decode_certificate(1, &epoch, &packet).is_err());
        assert!(light.decode_certificate(0, &[0; 32], &packet).is_err());
        assert!(
            HalfSpaceOracle3::predict_owned_periodic(domain, &sites, &[1; 8], &layout, None)
                .is_err()
        );
        Ok(())
    }

    #[test]
    fn prediction_keeps_product_fast_path() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let (full, _) = HalfSpaceOracle3::build_supported_owned_periodic(
            domain,
            &sites[..1],
            &[0],
            &layout,
            None,
        )?;
        let (prediction, cost) =
            HalfSpaceOracle3::predict_owned_periodic(domain, &sites[..1], &[0], &layout, None)?;
        assert!(full.cartesian_product);
        same_geometry(full.geometry(), &prediction);
        assert_eq!(cost, ClipCensus3::default());
        Ok(())
    }

    #[test]
    fn prediction_codec_checks_plane_width_and_padding() -> Wire<()> {
        for (n, width) in [(1024, 4), (1025, 12)] {
            let triple = [0, 511, n - 1];
            let compact = n <= COMPACT_LIMIT;
            let mut e = Encoder::new();
            write_triple(&mut e, triple.map(|k| i32::try_from(k).unwrap()), compact);
            let block = e.finish();
            assert_eq!(block.len(), width);
            let mut d = Decoder::new(&block);
            assert_eq!(read_triple(&mut d, n, compact)?, triple);
            d.finish()?;
            assert!(read_triple(&mut Decoder::new(&block), n - 1, compact).is_err());
            assert!(read_triple(&mut Decoder::new(&block[1..]), n, compact).is_err());
        }
        for word in [1i32 << 30, i32::MIN] {
            assert!(
                read_triple(&mut Decoder::new(&word.to_le_bytes()), COMPACT_LIMIT, true).is_err()
            );
        }
        Ok(())
    }

    #[test]
    fn reject_damaged_stale_or_reassigned_certificates() -> Wire<()> {
        let (domain, mut sites) = fixture();
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let clip = cloud.clipping(true);
        let owners = [0; 8];
        let epoch = generation(domain, &sites, &owners);
        let mut bytes = clip.certificate(0, &epoch)?;
        let decode = |e, i, data: &[u8]| clip.decode_certificate(i, &e, data);
        decode(epoch, 0, &bytes)?;
        assert!(decode(epoch, 1, &bytes).is_err());
        assert!(decode(generation(domain, &sites, &[1; 8]), 0, &bytes).is_err());
        sites[4].winding.0[1] += 1;
        assert!(decode(generation(domain, &sites, &owners), 0, &bytes).is_err());
        let mut body = unseal(&bytes, FORMAT)?.to_vec();
        body[80..88].copy_from_slice(&u64::MAX.to_le_bytes());
        assert!(decode(epoch, 0, &seal(FORMAT, &body)).is_err());
        bytes[80] ^= 1;
        assert!(decode(epoch, 0, &bytes).is_err());
        sites.swap(0, 1);
        let layout = LocalLayout(NonZeroUsize::MIN);
        assert!(
            HalfSpaceOracle3::build_supported_owned_periodic(
                domain, &sites, &owners, &layout, None
            )
            .is_err()
        );
        Ok(())
    }
}
