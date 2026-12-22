//! Preserve the ordered periodic topology independently of the face records.
//! Complete faces are needed for incident polygons and assigned Riemann jobs.
//! Limiter neighbours need only the projected measurements. Off-cut faces
//! need a normal only during ordered area closure or explicit dense export.
use super::{
    Boundary3, FaceKey3, GeometryError3, Image3, SharedFace3, SupportedGeometry3,
    ValidatedGeometry3, Vec3, exact::D, moments, operator_mesh::FaceEndpoints3, oracle,
};
use GeometryError3::InvalidLocalIndex;
use std::{borrow::Cow, sync::OnceLock};
mod export;
pub(super) mod publication;
use publication::Packed;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Kind {
    Full,
    Packed,
    Transport,
    Remote,
}

#[derive(Clone, Copy, Debug)]
struct Entry {
    left: u32,
    right: u32,
    image: [i8; 3],
    kind: Kind,
    slot: u32,
}

#[derive(Clone, Copy, Debug)]
struct Measure {
    area: f64,
    centroid_offset: Vec3,
    // Rescaling may round differently from a dot product of rounded inputs.
    plane_distance: f64,
}

impl From<&SharedFace3> for Measure {
    fn from(f: &SharedFace3) -> Self {
        Self {
            area: f.area,
            centroid_offset: f.centroid_offset,
            plane_distance: f.plane_distance,
        }
    }
}

#[derive(Clone, Debug)]
enum Remote {
    // All non-incident measurements are available until assignment,
    // including slots promoted to full records by the tensor exchange.
    Published,
    // On a single tile the nonincident slots are offsets into the
    // original sealed blocks until flux and transport demand is final.
    Packed(Box<Packed>),
    Stored(Box<[Measure]>),
    Distributed([u8; 32]),
}

#[derive(Clone, Debug)]
pub(super) struct Directory {
    entries: Box<[Entry]>,
    transport: Box<[(Measure, Vec3)]>,
    remote: Remote,
    export: OnceLock<Box<[SharedFace3]>>,
}

impl Entry {
    fn image(self) -> Image3 {
        Image3(self.image.map(i64::from))
    }

    fn key(self, g: &ValidatedGeometry3) -> FaceKey3 {
        let l = g.cells[self.left as usize].generator;
        let r = g.cells[self.right as usize].generator;
        oracle::key(l, r, self.image())
            .expect("validated periodic key")
            .0
    }

    fn normal(self, g: &ValidatedGeometry3) -> Result<Vec3, GeometryError3> {
        let d = oracle::separation(
            g.cells[self.left as usize].generator,
            g.cells[self.right as usize].generator,
            self.image(),
            &g.domain.width.map(D::from_f64),
        )?;
        Ok(moments::normal_and_axis(&d)?.0)
    }

    fn projected(self, g: &ValidatedGeometry3, measure: Measure, normal: Vec3) -> SharedFace3 {
        SharedFace3 {
            key: self.key(g),
            left: self.left,
            right: Some(self.right),
            right_wrapped_image: self.image(),
            area: measure.area,
            normal,
            centroid_offset: measure.centroid_offset,
            plane_distance: measure.plane_distance,
            polygon: Vec::new(),
            detail: None,
        }
    }
}

impl Directory {
    fn row<'a>(
        &self,
        g: &'a ValidatedGeometry3,
        j: usize,
        replay: bool,
    ) -> Result<Cow<'a, SharedFace3>, GeometryError3> {
        let e = *self.entries.get(j).ok_or(InvalidLocalIndex)?;
        let k = e.slot as usize;
        let (measure, normal) = match e.kind {
            Kind::Full => return g.faces.get(k).map(Cow::Borrowed).ok_or(InvalidLocalIndex),
            Kind::Transport => *self.transport.get(k).ok_or(InvalidLocalIndex)?,
            Kind::Packed => {
                let Remote::Packed(tile) = &self.remote else {
                    return Err(InvalidLocalIndex);
                };
                tile.read(g, e)?
            }
            Kind::Remote if replay => match &self.remote {
                Remote::Published | Remote::Packed(_) => return Err(InvalidLocalIndex),
                Remote::Stored(rows) => (rows[k], e.normal(g)?),
                Remote::Distributed(_) => return Ok(Cow::Borrowed(&g.try_faces()?[j])),
            },
            Kind::Remote => return Err(InvalidLocalIndex),
        };
        Ok(Cow::Owned(e.projected(g, measure, normal)))
    }
}

impl SupportedGeometry3 {
    /// Narrow an already validated owner drift, after tensor delivery. The
    /// two independent ordinal lists must cover exactly the resident details.
    /// No row is moved until every index, image, key and replay is checked.
    pub fn route_owner_faces(&mut self, assigned: &[usize]) -> Result<(), GeometryError3> {
        self.route(assigned, false)
    }

    /// Validate every signed area sum before discarding off-cut payloads.
    /// Use collect_owner_faces to export them from their original owners.
    pub fn distribute_owner_faces(&mut self, assigned: &[usize]) -> Result<(), GeometryError3> {
        self.route(assigned, true)
    }

    fn route(&mut self, assigned: &[usize], distributed: bool) -> Result<(), GeometryError3> {
        let incident = self.support_ordinals.as_deref().ok_or(InvalidLocalIndex)?;
        let g = &mut self.geometry;
        let n = g.face_count();
        let pending = distributed && g.published();
        let valid = |ids: &[usize]| {
            ids.windows(2).all(|p| p[0] < p[1]) && ids.last().is_none_or(|&j| j < n)
        };
        if (g.routing.is_some() && !pending)
            || g.routing.as_ref().is_some_and(|d| d.export.get().is_some())
            || g.domain.boundary != Boundary3::Periodic
            || n > u32::MAX as usize
            || !valid(incident)
            || !valid(assigned)
            || self.support.len() != incident.len()
        {
            return Err(InvalidLocalIndex);
        }
        let mut endpoints = vec![false; g.cells.len()];
        let mut full = 0;
        let mut last = None;
        for j in 0..n {
            let e = g.face_endpoints_at(j);
            let l = e.left;
            let r = e.right.ok_or(InvalidLocalIndex)?;
            let image = e.right_image;
            let local = incident.binary_search(&j).is_ok();
            let needed = local || assigned.binary_search(&j).is_ok();
            if l >= endpoints.len()
                || r >= endpoints.len()
                || image.0.iter().any(|a| !(-1..=1).contains(a))
            {
                return Err(InvalidLocalIndex);
            }
            let (key, sign) = oracle::key(g.cells[l].generator, g.cells[r].generator, image)?;
            if sign != 1 || last.is_some_and(|previous| previous >= key) {
                return Err(InvalidLocalIndex);
            }
            last = Some(key);
            // A packed face has no detail or polygon. Its measurement
            // is replayed exactly once in the ordered closure below.
            if g.routing
                .as_ref()
                .is_some_and(|d| d.entries[j].kind == Kind::Packed)
            {
                if needed {
                    return Err(InvalidLocalIndex);
                }
                continue;
            }
            let f = g.metric_row(j, false)?;
            if f.key != key
                || f.left as usize != l
                || f.right.map(|k| k as usize) != Some(r)
                || f.right_wrapped_image != image
                || f.detail.is_some() != needed
                || if local {
                    f.checked_polygon().is_err()
                } else {
                    !f.polygon.is_empty() || f.local_fan().is_some()
                }
            {
                return Err(InvalidLocalIndex);
            }
            if needed {
                full += 1;
                endpoints[l] = true;
                endpoints[r] = true;
            }
        }
        // Full or nearly full ranks would only gain a second index.
        let dense = n * size_of::<Entry>() + size_of::<Directory>()
            >= (n - full) * (size_of::<SharedFace3>() - size_of::<(Measure, Vec3)>());
        if g.routing
            .as_ref()
            .is_some_and(|d| matches!(d.remote, Remote::Packed(_)))
        {
            return g.finish_packed(&endpoints, dense);
        }
        if dense {
            if pending {
                g.restore_dense();
            }
            return Ok(());
        }
        let seal = if distributed {
            super::operator_mesh::check_streamed_closure(g, |_, _| {})?;
            if pending {
                return g.finish_publication(&endpoints);
            }
            Some(export::seal(&g.faces))
        } else {
            None
        };
        let mut entries = Vec::with_capacity(n);
        let mut transport = Vec::new();
        let mut remote = Vec::new();
        let mut kept = 0;
        for f in &g.faces {
            let right = f.right.ok_or(InvalidLocalIndex)?;
            let mut e = Entry {
                left: f.left,
                right,
                image: f.right_wrapped_image.0.map(|x| x as i8),
                kind: Kind::Full,
                slot: kept,
            };
            if f.detail.is_some() {
                kept += 1;
            } else {
                let m = Measure::from(f);
                if endpoints[f.left as usize] || endpoints[right as usize] {
                    e.kind = Kind::Transport;
                    e.slot = transport.len() as u32;
                    transport.push((m, f.normal));
                } else {
                    // This is the same dyadic separation used by the producer.
                    // Check signed zeros too before discarding the normal.
                    if e.normal(g)?.map(f64::to_bits) != f.normal.map(f64::to_bits) {
                        return Err(InvalidLocalIndex);
                    }
                    e.kind = Kind::Remote;
                    if !distributed {
                        e.slot = remote.len() as u32;
                        remote.push(m);
                    }
                }
            }
            entries.push(e);
        }
        g.faces.retain(|f| f.detail.is_some());
        g.faces.shrink_to_fit();
        g.routing = Some(Box::new(Directory {
            entries: entries.into_boxed_slice(),
            transport: transport.into_boxed_slice(),
            remote: match seal {
                Some(key) => Remote::Distributed(key),
                None => Remote::Stored(remote.into_boxed_slice()),
            },
            export: OnceLock::new(),
        }));
        Ok(())
    }
}

impl ValidatedGeometry3 {
    /// Complete ordered view. Call try_faces to handle indexed-oracle
    /// resource limits on a distributed epoch before collective export.
    pub fn faces(&self) -> &[SharedFace3] {
        self.try_faces()
            .expect("face export unavailable; use collect_owner_faces or try_faces")
    }

    pub(super) fn verified_surface_closure(&self) -> bool {
        self.routing
            .as_deref()
            .is_some_and(|d| matches!(d.remote, Remote::Distributed(_)))
    }

    pub fn face_count(&self) -> usize {
        self.routing
            .as_ref()
            .map_or(self.faces.len(), |d| d.entries.len())
    }

    /// Access a full local record by global ordinal. An endpoint or a
    /// transport-only projection cannot substitute for a local face.
    pub fn local_face(&self, j: usize) -> Result<&SharedFace3, GeometryError3> {
        let k = match &self.routing {
            None => j,
            Some(d) => {
                d.entries
                    .get(j)
                    .filter(|e| e.kind == Kind::Full)
                    .ok_or(InvalidLocalIndex)?
                    .slot as usize
            }
        };
        self.faces.get(k).ok_or(InvalidLocalIndex)
    }

    pub(super) fn metric_row(
        &self,
        j: usize,
        replay: bool,
    ) -> Result<Cow<'_, SharedFace3>, GeometryError3> {
        match &self.routing {
            Some(d) => d.row(self, j, replay),
            None => self.local_face(j).map(Cow::Borrowed),
        }
    }

    pub fn face_endpoints_at(&self, j: usize) -> FaceEndpoints3 {
        if let Some(d) = &self.routing {
            let e = d.entries[j];
            FaceEndpoints3 {
                left: e.left as usize,
                right: Some(e.right as usize),
                right_image: e.image(),
            }
        } else {
            let f = &self.faces[j];
            FaceEndpoints3 {
                left: f.left as usize,
                right: f.right.map(|i| i as usize),
                right_image: f.right_wrapped_image,
            }
        }
    }

    pub fn face_endpoints(&self) -> impl ExactSizeIterator<Item = FaceEndpoints3> + '_ {
        (0..self.face_count()).map(|j| self.face_endpoints_at(j))
    }

    pub fn face_key_at(&self, j: usize) -> FaceKey3 {
        self.routing
            .as_ref()
            .map_or_else(|| self.faces[j].key, |d| d.entries[j].key(self))
    }

    pub fn face_keys(&self) -> impl ExactSizeIterator<Item = FaceKey3> + '_ {
        (0..self.face_count()).map(|j| self.face_key_at(j))
    }

    pub fn face_ordinal(&self, key: FaceKey3) -> Option<usize> {
        match &self.routing {
            Some(d) => d.entries.binary_search_by_key(&key, |e| e.key(self)).ok(),
            None => self.faces.binary_search_by_key(&key, |f| f.key).ok(),
        }
    }

    /// Directory count and width, full records, transport and remote
    /// counts and widths, fixed overhead and explicit export count.
    pub fn surface_routing(&self) -> [usize; 9] {
        let d = self.routing.as_deref();
        [
            d.map_or(0, |d| d.entries.len()),
            size_of::<Entry>(),
            self.faces.len(),
            d.map_or(0, |d| match d.remote {
                Remote::Published => d.entries.len() - self.faces.len(),
                _ => d.transport.len(),
            }),
            size_of::<(Measure, Vec3)>(),
            d.map_or(0, |d| {
                if matches!(d.remote, Remote::Published) {
                    0
                } else {
                    d.entries.len() - self.faces.len() - d.transport.len()
                }
            }),
            if self.verified_surface_closure() {
                0
            } else {
                size_of::<Measure>()
            },
            size_of::<Option<Box<Directory>>>() + d.map_or(0, std::mem::size_of_val),
            d.and_then(|d| d.export.get()).map_or(0, |all| all.len()),
        ]
    }
}
