//! The owner patch already holds every incident polygon. On a single
//! tile, use packet offsets until demand is known. Across multiple tiles,
//! keep the eager projection so a rank never retains multiple receipts.
use super::*;
use crate::three_d::Tensor3;
use mhd_io::RowDigest;

pub(in crate::three_d) struct Publication {
    entries: Vec<Entry>,
    transport: Vec<(Measure, Vec3)>,
    last: Option<FaceKey3>,
    opening: Option<Box<RowDigest>>,
    packed: Option<Box<Packed>>,
}

#[derive(Clone, Debug)]
pub(in crate::three_d) struct Packed {
    packets: Vec<Vec<u8>>,
    slots: Vec<usize>,
    pub(super) expected: [u8; 32],
}

impl Packed {
    pub(super) fn read(
        &self,
        g: &ValidatedGeometry3,
        e: Entry,
    ) -> Result<(Measure, Vec3), GeometryError3> {
        let slot = *self.slots.get(e.left as usize).ok_or(InvalidLocalIndex)?;
        let bytes = self
            .packets
            .get(slot)
            .and_then(|p| p.get(e.slot as usize..))
            .ok_or(InvalidLocalIndex)?;
        let normal = e.normal(g)?;
        let (area, centroid_offset, plane_distance) =
            Self::read_block_face(bytes, e.right, e.image(), normal)
                .map_err(|_| GeometryError3::InvalidTopology("invalid packed drift face"))?;
        Ok((
            Measure {
                area,
                centroid_offset,
                plane_distance,
            },
            normal,
        ))
    }
}

impl Publication {
    pub(in crate::three_d) fn new(count: usize, incident: usize, defer: bool) -> Self {
        let defer = defer && incident < count;
        Self {
            entries: Vec::with_capacity(count),
            transport: Vec::with_capacity(if defer { 0 } else { count - incident }),
            last: None,
            opening: defer.then(|| Box::new(RowDigest::new(&[export::HEADER]))),
            packed: None,
        }
    }

    // Called after the complete packet set and plane receipt were agreed.
    // The local producer's entire block is incident and can be dropped.
    pub(in crate::three_d) fn retain_tile(
        &mut self,
        mut packets: Vec<Vec<u8>>,
        slots: Vec<usize>,
        own: Option<usize>,
    ) -> Option<[usize; 7]> {
        let expected = self.opening.take()?.finish();
        let original = packets.iter().map(Vec::capacity).sum();
        if let Some(slot) = own {
            packets[slot] = Vec::new();
        }
        let bytes = [
            original,
            packets.iter().map(Vec::capacity).sum(),
            packets.capacity() * size_of::<Vec<u8>>(),
            slots.capacity() * size_of::<usize>(),
            size_of::<Packed>(),
            size_of::<RowDigest>(),
            size_of::<Option<[usize; 7]>>(),
        ];
        self.packed = Some(Box::new(Packed {
            packets,
            slots,
            expected,
        }));
        Some(bytes)
    }

    pub(in crate::three_d) fn len(&self) -> usize {
        self.entries.len()
    }

    pub(in crate::three_d) fn capacities(&self) -> [usize; 2] {
        [self.entries.capacity(), self.transport.capacity()]
    }

    pub(in crate::three_d) fn push(
        &mut self,
        f: &SharedFace3,
        local: Option<usize>,
        offset: usize,
    ) -> Result<(), GeometryError3> {
        if self.last.is_some_and(|key| key >= f.key)
            || f.detail.is_some()
            || !f.polygon.is_empty()
            || f.right_wrapped_image
                .0
                .iter()
                .any(|a| !(-1..=1).contains(a))
            || self.entries.len() >= self.entries.capacity()
        {
            return Err(InvalidLocalIndex);
        }
        let (kind, slot) = match local {
            Some(k) => (Kind::Full, k),
            None if self.opening.is_some() => (Kind::Packed, offset),
            None => {
                let k = self.transport.len();
                if k >= self.transport.capacity() {
                    return Err(InvalidLocalIndex);
                }
                self.transport.push((Measure::from(f), f.normal));
                (Kind::Transport, k)
            }
        };
        self.entries.push(Entry {
            left: f.left,
            right: f.right.ok_or(InvalidLocalIndex)?,
            image: f.right_wrapped_image.0.map(|x| x as i8),
            kind,
            slot: u32::try_from(slot).map_err(|_| InvalidLocalIndex)?,
        });
        if let Some(opening) = &mut self.opening {
            opening.append(|w| export::write_surface(w, f));
        }
        self.last = Some(f.key);
        Ok(())
    }

    pub(in crate::three_d) fn install(
        self,
        g: &mut ValidatedGeometry3,
    ) -> Result<(), GeometryError3> {
        if self.opening.is_some()
            || (self.packed.is_none() && self.entries.len() != self.transport.len() + g.faces.len())
            || self
                .packed
                .as_ref()
                .is_some_and(|p| p.slots.len() != g.cells.len() || !self.transport.is_empty())
            || g.domain.boundary != Boundary3::Periodic
            || g.routing.is_some()
        {
            return Err(InvalidLocalIndex);
        }
        g.routing = Some(Box::new(Directory {
            entries: self.entries.into_boxed_slice(),
            transport: self.transport.into_boxed_slice(),
            remote: self.packed.map_or(Remote::Published, Remote::Packed),
            export: OnceLock::new(),
        }));
        Ok(())
    }
}

pub(in crate::three_d) struct Imports(Vec<(Measure, Vec3)>);

impl ValidatedGeometry3 {
    pub(in crate::three_d) fn published(&self) -> bool {
        self.routing
            .as_deref()
            .is_some_and(|d| matches!(d.remote, Remote::Published | Remote::Packed(_)))
    }

    // The independently checked schedule supplies every ordinal at most
    // once. Validate its destination before the final receipt vote.
    pub(in crate::three_d) fn prepare_tensors(
        &self,
        rows: &[(usize, Tensor3)],
    ) -> Result<Imports, GeometryError3> {
        let mut imports = Vec::new();
        if let Some(d) = self.routing.as_deref() {
            if !self.published() || d.export.get().is_some() {
                return Err(InvalidLocalIndex);
            }
            if matches!(d.remote, Remote::Packed(_)) {
                imports.reserve_exact(rows.len());
            }
            for &(j, _) in rows {
                let e = *d.entries.get(j).ok_or(InvalidLocalIndex)?;
                match (&d.remote, e.kind) {
                    (Remote::Packed(tile), Kind::Packed) => imports.push(tile.read(self, e)?),
                    (Remote::Published, Kind::Transport) => {}
                    _ => return Err(InvalidLocalIndex),
                }
            }
        }
        Ok(Imports(imports))
    }

    pub(in crate::three_d) fn install_tensors(
        &mut self,
        rows: Vec<(usize, Tensor3)>,
        imports: Imports,
    ) {
        if self.routing.is_none() {
            for (j, value) in rows {
                self.faces[j].detail = Some(SharedFace3::details(value, None));
            }
            return;
        }
        self.faces.reserve_exact(rows.len());
        for (i, (j, value)) in rows.into_iter().enumerate() {
            let d = self.routing.as_ref().expect("published geometry");
            let e = d.entries[j];
            let (m, normal) = if e.kind == Kind::Packed {
                imports.0[i]
            } else {
                d.transport[e.slot as usize]
            };
            let mut f = e.projected(self, m, normal);
            f.detail = Some(SharedFace3::details(value, None));
            let entry = &mut self.routing.as_mut().expect("published geometry").entries[j];
            entry.slot = self.faces.len() as u32;
            entry.kind = Kind::Full;
            self.faces.push(f);
        }
    }

    // A nearly full rank keeps the normal dense representation. Imported
    // moments arrived in peer order, so restore canonical key order in place.
    pub(super) fn restore_dense(&mut self) {
        let d = self.routing.take().expect("published geometry");
        self.faces.reserve_exact(d.entries.len() - self.faces.len());
        for e in &d.entries {
            if e.kind == Kind::Transport {
                let (m, normal) = d.transport[e.slot as usize];
                self.faces.push(e.projected(self, m, normal));
            }
        }
        self.faces.sort_unstable_by_key(|f| f.key);
        self.faces.shrink_to_fit();
    }

    pub(super) fn finish_packed(
        &mut self,
        endpoints: &[bool],
        dense: bool,
    ) -> Result<(), GeometryError3> {
        let wanted = |e: &Entry| dense || endpoints[e.left as usize] || endpoints[e.right as usize];
        let d = self.routing.as_ref().ok_or(InvalidLocalIndex)?;
        let Remote::Packed(tile) = &d.remote else {
            return Err(InvalidLocalIndex);
        };
        let keep = d
            .entries
            .iter()
            .filter(|e| e.kind == Kind::Packed && wanted(e))
            .count();
        let mut transport = Vec::with_capacity(keep);
        let mut seal = RowDigest::new(&[export::HEADER]);
        super::super::operator_mesh::check_streamed_closure(self, |j, f| {
            let e = &d.entries[j];
            if e.kind == Kind::Packed && wanted(e) {
                transport.push((Measure::from(f), f.normal));
            }
            seal.append(|w| export::write_surface(w, f));
        })?;
        // Includes every original normal (signed zeros too), every distance
        // escape, and the same lifted keys in the same canonical order.
        let key = seal.finish();
        if key != tile.expected || transport.len() != keep {
            return Err(GeometryError3::InvalidTopology(
                "packed surface replay mismatch",
            ));
        }
        let d = self.routing.as_mut().expect("packed geometry");
        let mut next = 0;
        for e in &mut d.entries {
            if e.kind == Kind::Packed {
                if wanted(e) {
                    e.kind = Kind::Transport;
                    e.slot = next;
                    next += 1;
                } else {
                    e.kind = Kind::Remote;
                    e.slot = 0;
                }
            }
        }
        d.transport = transport.into_boxed_slice();
        d.remote = Remote::Distributed(key);
        if dense {
            self.restore_dense();
        } else {
            self.faces.shrink_to_fit();
        }
        Ok(())
    }

    pub(super) fn finish_publication(&mut self, endpoints: &[bool]) -> Result<(), GeometryError3> {
        let wanted = |e: &Entry| endpoints[e.left as usize] || endpoints[e.right as usize];
        let d = self.routing.as_ref().ok_or(InvalidLocalIndex)?;
        let mut seal = RowDigest::new(&[export::HEADER]);
        for (j, e) in d.entries.iter().enumerate() {
            let face = d.row(self, j, false)?;
            if e.kind == Kind::Transport
                && !wanted(e)
                && e.normal(self)?.map(f64::to_bits) != face.normal.map(f64::to_bits)
            {
                return Err(InvalidLocalIndex);
            }
            seal.append(|w| export::write_surface(w, &face));
        }
        let key = seal.finish();

        // No fallible checks below. Original transport slots increase in
        // ordinal order, possibly with holes where tensors were promoted.
        let d = self.routing.as_mut().expect("published geometry");
        let mut transport = std::mem::take(&mut d.transport).into_vec();
        let mut kept = 0;
        for e in &mut d.entries {
            if e.kind == Kind::Transport {
                if wanted(e) {
                    debug_assert!(kept <= e.slot as usize);
                    transport[kept] = transport[e.slot as usize];
                    e.slot = kept as u32;
                    kept += 1;
                } else {
                    e.kind = Kind::Remote;
                    e.slot = 0;
                }
            }
        }
        transport.truncate(kept);
        d.transport = transport.into_boxed_slice();
        d.remote = Remote::Distributed(key);
        self.faces.shrink_to_fit();
        Ok(())
    }
}

#[test]
fn staged_self_images_reject_a_changed_signed_zero_before_disposal() -> Result<(), GeometryError3> {
    use crate::three_d::{Domain3, Generator3};
    use galaxy_types::{CellId, EntityId};
    let domain = Domain3 {
        anchor: [0.; 3],
        width: [1.; 3],
        boundary: Boundary3::Periodic,
    };
    let site = Generator3 {
        id: CellId::new(EntityId::new(1, 1)),
        position: [0.5; 3],
        winding: Image3::ZERO,
    };
    let mut support = oracle::HalfSpaceOracle3::build_supported_periodic(domain, &[site])?;
    support.support.clear();
    support.support_ordinals = Some(Vec::new().into());
    let n = support.geometry.face_count();
    let mut deferred = SupportedGeometry3 {
        geometry: support.geometry.clone(),
        support: Vec::new(),
        support_ordinals: support.support_ordinals.clone(),
        own_faces: None,
        cartesian_product: false,
    };
    let g = &mut support.geometry;
    let mut staging = Publication::new(n, 0, false);
    for mut f in std::mem::take(&mut g.faces) {
        f.detail = None;
        f.polygon = Vec::new();
        staging.push(&f, None, 0)?;
        assert!(staging.push(&f, None, 0).is_err());
    }
    staging.install(g)?;
    let normal = &mut g.routing.as_mut().unwrap().transport[0].1;
    let k = normal.iter().position(|&x| x == 0.).unwrap();
    normal[k] = -normal[k];
    assert!(support.distribute_owner_faces(&[]).is_err());
    let g = &mut support.geometry;
    assert!(g.published());
    assert_eq!(g.surface_routing()[3], n);
    let normal = &mut g.routing.as_mut().unwrap().transport[0].1;
    normal[k] = -normal[k];
    support.distribute_owner_faces(&[])?;
    assert_eq!(support.geometry.surface_routing()[5], n);
    assert!(
        support
            .geometry
            .routing
            .as_ref()
            .unwrap()
            .transport
            .is_empty()
    );
    assert_eq!(support.geometry.faces.capacity(), 0);

    // Exercise the alternate path on the same self pairs. A changed sign
    // on an omitted zero leaves closure unchanged. The opening seal must
    // still detect it. Invalid offsets must fail without consuming a tile.
    let g = &mut deferred.geometry;
    let mut staging = Publication::new(n, 0, true);
    let mut packet = Vec::new();
    let surfaces = std::mem::take(&mut g.faces);
    let expected = export::seal(&surfaces);
    for (j, mut f) in surfaces.into_iter().enumerate() {
        f.detail = None;
        f.polygon = Vec::new();
        if j == 0 {
            f.normal[k] = -f.normal[k];
        }
        staging.push(&f, None, packet.len())?;
        let mut row = mhd_io::Encoder::new();
        let [x, y, z] = f.right_wrapped_image.0;
        row.u64(((x + 1) * 9 + (y + 1) * 3 + z + 1) as u64);
        row.float(f.area);
        row.floats(&f.centroid_offset);
        row.boolean(true);
        row.float(f.plane_distance);
        packet.extend(row.finish());
    }
    let _ = staging.retain_tile(vec![packet], vec![0], None);
    staging.install(g)?;
    assert!(g.try_faces().is_err());
    assert_eq!(g.surface_routing()[8], 0);
    assert!(deferred.distribute_owner_faces(&[]).is_err());
    let d = deferred.geometry.routing.as_mut().unwrap();
    let Remote::Packed(tile) = &mut d.remote else {
        panic!("missing packet after rejection")
    };
    tile.expected = expected;
    d.entries[0].slot = u32::MAX;
    assert!(
        deferred
            .geometry
            .prepare_tensors(&[(0, [[0.; 3]; 3])])
            .is_err()
    );
    assert!(deferred.distribute_owner_faces(&[]).is_err());
    assert!(deferred.geometry.published());
    deferred.geometry.routing.as_mut().unwrap().entries[0].slot = 0;
    deferred.distribute_owner_faces(&[])?;
    assert!(deferred.geometry.verified_surface_closure());
    assert_eq!(
        deferred.geometry.surface_routing(),
        support.geometry.surface_routing()
    );
    Ok(())
}
