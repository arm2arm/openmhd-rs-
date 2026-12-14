//! Prove the full periodic clip on the ledger owner. The rest of the
//! ranks need only the surviving bisectors and original defining triples.
//! All ranks still match the exact polygons and publish the same geometry.
use super::*;
use mhd_io::{Decoder, Encoder, digest, seal, unseal};
use mhd_parallel::{RankTeam, layout::Exchange};
use std::num::NonZeroUsize;

type Wire<T> = std::result::Result<T, String>;
const FORMAT: u64 = 0x564f_524f_434c_0001;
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

impl OwnerClipping<'_> {
    fn certificate(&self, owner: usize, epoch: &[u8; 32]) -> Wire<Vec<u8>> {
        let planes = mesh(self.planes(owner))?;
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
        e.usize(active[6..].iter().filter(|&&b| b).count());
        for (k, i) in (0..planes.len())
            .filter(|&i| i < 6 || active[i])
            .enumerate()
        {
            slots[i] = k;
            if i >= 6 {
                let p = &planes[i];
                let [x, y, z] = p.wrapped_image.0;
                let image = (x + 1) * 9 + (y + 1) * 3 + z + 1;
                e.usize(p.neighbour.ok_or("missing periodic peer")? * 27 + image as usize);
            }
        }
        let index = |i| i32::try_from(slots[i]).map_err(|_| "missing active bisector");
        e.usize(faces.len());
        for f in faces {
            e.i32(index(f.plane)?);
            e.usize(f.vertices.len());
            for v in f.vertices {
                for i in v.defining {
                    e.i32(index(i)?);
                }
            }
        }
        Ok(seal(FORMAT, &e.finish()))
    }

    fn decode_certificate(
        &self,
        owner: usize,
        epoch: &[u8; 32],
        packet: &[u8],
    ) -> Wire<(OwnerAssembly, usize)> {
        let mut d = Decoder::new(unseal(packet, FORMAT)?);
        if d.bytes()? != epoch || d.usize()? != owner {
            return Err("wrong periodic clip epoch or owner".into());
        }
        let original = Budget {
            predicates: d.usize()?,
            planes: d.usize()?,
            contacts: d.usize()?,
        };
        let maximum = self.generators.len() * 27 - 7;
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
        let mut planes = mesh(box_planes(owner, self.generators, self.domain, self.width))?;
        let mut previous = None;
        for _ in 0..count {
            let code = d.usize()?;
            let peer = code / 27;
            let image = Image3([9, 3, 1].map(|stride| ((code / stride) % 3) as i64 - 1));
            if peer >= self.generators.len()
                || previous.is_some_and(|p| p >= code)
                || (peer == owner && image.0.iter().filter(|&&v| v != 0).count() <= 1)
            {
                return Err("invalid periodic bisector order".into());
            }
            previous = Some(code);
            planes.push(mesh(bisector(
                self.generators[owner],
                self.generators[peer],
                peer,
                image,
                self.width,
            ))?);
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
        let mut faces = Vec::with_capacity(n);
        let (mut copies, mut left) = (0, 0);
        for _ in 0..n {
            let plane = index(&mut d)?;
            let size = d.count(12)?;
            if !(3..=256).contains(&size) {
                return Err("invalid polygon vertex count".into());
            }
            copies += size;
            if planes[plane].sign == 1 {
                left += size;
            }
            let mut vertices = Vec::with_capacity(size);
            for _ in 0..size {
                let triple = [index(&mut d)?, index(&mut d)?, index(&mut d)?];
                vertices.push(mesh(clip::intersection(triple, &planes, &mut extra))?);
            }
            faces.push(clip::Polygon { plane, vertices });
        }
        d.finish()?;
        mesh(self.check_cover(&faces))?;
        let mut piece = OwnerAssembly::default();
        mesh(self.finish_owner(owner, &planes, faces, &mut piece))?;
        // validate proved manifold and Euler closure above. The serial
        // predicate ledger visits each distinct vertex once per plane,
        // then each canonical (positive) face vertex once per plane.
        let vertices = copies / 2 + 2 - n;
        let omitted = original.planes - count;
        let mut cost = original;
        let missing = Budget {
            predicates: omitted
                .checked_mul(vertices + left)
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
        let valid = domain.boundary == Boundary3::Periodic
            && sites.len() == owners.len()
            && sites.windows(2).all(|p| p[0].id < p[1].id)
            && owners.iter().all(|&r| r < layout.rank_count().get());
        let epoch = generation(domain, sites, owners);
        layout.agree_bytes(if valid {
            &epoch
        } else {
            b"invalid clip owners"
        })?;
        if !valid {
            return Err("invalid periodic clip ownership".into());
        }
        let product = agree(layout, mesh(Self::try_supported_product(domain, sites)))?;
        if let Some(regular) = product {
            return Ok((regular, ClipCensus3::default()));
        }
        let width = domain.width.map(D::from_f64);
        let cloud = agree(
            layout,
            (sites.len() >= Self::MAX_GENERATORS)
                .then(|| mesh(IndexedPeriodicFaces3::new(domain, sites)))
                .transpose(),
        )?;
        let work = match &cloud {
            Some(cloud) => cloud.clipping(true),
            None => OwnerClipping {
                generators: sites,
                domain,
                width: &width,
                length: domain.width.into_iter().fold(0.0, f64::max),
                motion_bounds: false,
                bins: None,
                supported: true,
            },
        };
        work.assemble_certificates(&epoch, owners, layout, team)
    }
}

impl OwnerClipping<'_> {
    fn assemble_certificates(
        &self,
        epoch: &[u8; 32],
        owners: &[usize],
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
    ) -> Wire<(SupportedGeometry3, ClipCensus3)> {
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
                    |i| self.decode_certificate(start + i, epoch, &packets[i]),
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
                        mesh(state.append(
                            start + i,
                            piece,
                            self.generators,
                            self.width,
                            self.length,
                        ))
                    },
                )
            });
            agree(layout, decoded)?;
        }
        let mut support = Vec::new();
        let geometry = agree(
            layout,
            on_team(team, || {
                mesh(state.finish(self.domain, self.length, Some(&mut support)))
            }),
        )?;
        Ok((
            SupportedGeometry3 {
                geometry,
                support,
                cartesian_product: false,
            },
            report,
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use galaxy_types::EntityId;
    use mhd_parallel::layout::LocalLayout;

    fn fixture() -> (Domain3, Vec<Generator3>) {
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

    fn same(a: &SupportedGeometry3, b: &SupportedGeometry3) {
        let (g, h) = (a.geometry(), b.geometry());
        // Epoch handles are intentionally fresh. Debug prints all
        // binary64 fields round-trip, including signed zeros and local fans.
        assert_eq!(format!("{:?}", g.quality()), format!("{:?}", h.quality()));
        for (x, y) in g.cells().iter().zip(h.cells()) {
            assert_eq!(format!("{x:?}"), format!("{y:?}"));
        }
        assert_eq!(g.cells().len(), h.cells().len());
        assert_eq!(g.faces().len(), h.faces().len());
        for (x, y) in g.faces().iter().zip(h.faces()) {
            assert_eq!(format!("{x:?}"), format!("{y:?}"));
        }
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
        let (indexed, _) = cloud.clipping(true).assemble_certificates(
            &generation(domain, &sites, &owners),
            &owners,
            &layout,
            None,
        )?;
        same(&serial, &indexed);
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
