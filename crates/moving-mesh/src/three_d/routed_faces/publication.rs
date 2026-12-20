//! Between paired discovery and final flux assignment every rank still
//! needs the ordered measurements. The owner patch already holds all
//! incident polygons. Project the rest directly into the transport array.
use super::*;
use crate::three_d::Tensor3;
use mhd_io::RowDigest;

pub(in crate::three_d) struct Publication {
    entries: Vec<Entry>,
    transport: Vec<(Measure, Vec3)>,
    last: Option<FaceKey3>,
}

impl Publication {
    pub(in crate::three_d) fn new(count: usize, incident: usize) -> Self {
        Self {
            entries: Vec::with_capacity(count),
            transport: Vec::with_capacity(count - incident),
            last: None,
        }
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
        self.last = Some(f.key);
        Ok(())
    }

    pub(in crate::three_d) fn install(
        self,
        g: &mut ValidatedGeometry3,
    ) -> Result<(), GeometryError3> {
        if self.entries.len() != self.transport.len() + g.faces.len()
            || g.domain.boundary != Boundary3::Periodic
            || g.routing.is_some()
        {
            return Err(InvalidLocalIndex);
        }
        g.routing = Some(Box::new(Directory {
            entries: self.entries.into_boxed_slice(),
            transport: self.transport.into_boxed_slice(),
            remote: Remote::Published,
            export: OnceLock::new(),
        }));
        Ok(())
    }
}

impl ValidatedGeometry3 {
    pub(in crate::three_d) fn published(&self) -> bool {
        self.routing
            .as_deref()
            .is_some_and(|d| matches!(d.remote, Remote::Published))
    }

    // The independently checked schedule supplies every ordinal at most
    // once. Validate its destination before the final receipt vote.
    pub(in crate::three_d) fn accepts_tensors(&self, rows: &[(usize, Tensor3)]) -> bool {
        self.routing.as_deref().is_none_or(|d| {
            matches!(d.remote, Remote::Published)
                && d.export.get().is_none()
                && rows
                    .iter()
                    .all(|&(j, _)| d.entries.get(j).is_some_and(|e| e.kind == Kind::Transport))
        })
    }

    pub(in crate::three_d) fn install_tensors(&mut self, rows: Vec<(usize, Tensor3)>) {
        if self.routing.is_none() {
            for (j, value) in rows {
                self.faces[j].detail = Some(SharedFace3::details(value, None));
            }
            return;
        }
        self.faces.reserve_exact(rows.len());
        for (j, value) in rows {
            let d = self.routing.as_ref().expect("published geometry");
            let e = d.entries[j];
            let (m, normal) = d.transport[e.slot as usize];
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
        if !d.transport.is_empty() {
            self.faces.sort_unstable_by_key(|f| f.key);
        }
        self.faces.shrink_to_fit();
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
    let g = &mut support.geometry;
    let n = g.face_count();
    let mut staging = Publication::new(n, 0);
    for mut f in std::mem::take(&mut g.faces) {
        f.detail = None;
        f.polygon = Vec::new();
        staging.push(&f, None)?;
        assert!(staging.push(&f, None).is_err());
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
    Ok(())
}
