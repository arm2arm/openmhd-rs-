//! Explicit diagnostic export. Only left-cell owners publish. A common
//! generation and the original ordered bit pattern bind every receiver.
//! No MPI call is reachable from a geometry or operator getter.
use super::*;
use mhd_io::{Decoder, Encoder, digest_rows};
use mhd_parallel::layout::Exchange;

pub(super) const HEADER: &[u8] = b"ordered-owner-surfaces-v1";

pub(super) fn seal(faces: &[SharedFace3]) -> [u8; 32] {
    digest_rows(&[HEADER], faces, write_surface)
}

pub(super) fn write_surface(w: &mut Encoder, f: &SharedFace3) {
    w.u64(u64::from(f.left));
    w.u64(u64::from(f.right.expect("validated periodic face")));
    if let FaceKey3::Interior { lo, hi, hi_image } = f.key {
        for id in [lo, hi] {
            w.u64(id.entity().namespace());
            w.u64(id.entity().counter());
        }
        for i in hi_image.0 {
            w.u64(i as u64);
        }
    }
    for i in f.right_wrapped_image.0 {
        w.u64(i as u64);
    }
    w.float(f.area);
    w.floats(&f.centroid_offset);
    w.float(f.plane_distance);
    w.floats(&f.normal);
}

impl Directory {
    fn rebuild(
        &self,
        g: &ValidatedGeometry3,
        key: &[u8; 32],
    ) -> Result<Box<[SharedFace3]>, GeometryError3> {
        let sites: Vec<_> = g.cells.iter().map(|c| c.generator).collect();
        let mut faces = oracle::HalfSpaceOracle3::build_indexed_periodic(g.domain, &sites)?.faces;
        if faces.len() != self.entries.len() || &seal(&faces) != key {
            return Err(GeometryError3::InvalidTopology(
                "indexed export differs from accepted surfaces",
            ));
        }
        for (j, f) in faces.iter_mut().enumerate() {
            match self.entries[j].kind {
                Kind::Full => *f = g.local_face(j)?.clone(),
                _ => {
                    f.detail = None;
                    f.polygon = Vec::new();
                }
            }
        }
        Ok(faces.into_boxed_slice())
    }
}

impl ValidatedGeometry3 {
    /// Borrow the dense view without communication. Before collective
    /// export a distributed epoch requires an independent indexed rebuild.
    /// Propagate resource limits or any mismatch without caching a view.
    pub fn try_faces(&self) -> Result<&[SharedFace3], GeometryError3> {
        let Some(d) = &self.routing else {
            return Ok(&self.faces);
        };
        if d.export.get().is_none() {
            let candidate = match &d.remote {
                Remote::Stored(_) | Remote::Published => (0..d.entries.len())
                    .map(|j| d.row(self, j, true).map(Cow::into_owned))
                    .collect::<Result<_, _>>()?,
                Remote::Packed(tile) => {
                    let rows: Vec<_> = (0..d.entries.len())
                        .map(|j| d.row(self, j, true).map(Cow::into_owned))
                        .collect::<Result<_, _>>()?;
                    if seal(&rows) != tile.expected {
                        return Err(InvalidLocalIndex);
                    }
                    rows.into_boxed_slice()
                }
                Remote::Distributed(key) => d.rebuild(self, key)?,
            };
            // Concurrent readers can publish only equivalent exact views.
            let _ = d.export.set(candidate);
        }
        Ok(d.export.get().expect("verified face export"))
    }

    fn surface_block(
        &self,
        rank: usize,
        owners: &[usize],
        key: &[u8; 32],
    ) -> Result<Vec<u8>, String> {
        let mut w = Encoder::new();
        w.usize(rank);
        w.bytes(key);
        for (j, e) in self.face_endpoints().enumerate() {
            if owners[e.left] == rank {
                let f = self.local_face(j).map_err(|_| "missing left owner face")?;
                f.checked_polygon()
                    .map_err(|_| "missing left owner polygon")?;
                w.usize(j);
                w.float(f.area);
                w.floats(&f.centroid_offset);
                w.float(f.plane_distance);
            }
        }
        Ok(w.finish())
    }

    fn decode_surfaces(
        &self,
        owners: &[usize],
        key: &[u8; 32],
        expected: &[u8; 32],
        packets: &[Vec<u8>],
    ) -> Result<Option<Box<[SharedFace3]>>, String> {
        let mut streams = Vec::with_capacity(packets.len());
        for (rank, packet) in packets.iter().enumerate() {
            let mut r = Decoder::new(packet);
            if r.usize()? != rank || r.bytes()? != key {
                return Err("wrong surface source or generation".into());
            }
            streams.push(r);
        }
        let mut gathered = self
            .routing
            .as_ref()
            .map(|_| Vec::with_capacity(self.face_count()));
        for (j, e) in self.face_endpoints().enumerate() {
            let r = &mut streams[owners[e.left]];
            if r.usize()? != j {
                return Err("missing or repeated surface".into());
            }
            let m = Measure {
                area: r.float()?,
                centroid_offset: r.floats()?,
                plane_distance: r.float()?,
            };
            if let Some(d) = &self.routing {
                let entry = d.entries[j];
                if entry.kind == Kind::Remote {
                    let normal = entry.normal(self).map_err(|_| "invalid face replay")?;
                    gathered
                        .as_mut()
                        .expect("routed")
                        .push(entry.projected(self, m, normal));
                    continue;
                }
            }
            let local = self
                .metric_row(j, false)
                .map_err(|_| "missing resident surface")?;
            if m.area.to_bits() != local.area.to_bits()
                || m.centroid_offset.map(f64::to_bits) != local.centroid_offset.map(f64::to_bits)
                || m.plane_distance.to_bits() != local.plane_distance.to_bits()
            {
                return Err("changed incident or transport surface".into());
            }
            if let Some(out) = &mut gathered {
                out.push(local.into_owned());
            }
        }
        for r in streams {
            r.finish()?;
        }
        if let Some(out) = &gathered {
            if &seal(out) != expected {
                return Err("changed off-cut surfaces".into());
            }
        }
        Ok(gathered.map(Vec::into_boxed_slice))
    }

    /// Collective diagnostic for an accepted distributed cut. All ranks
    /// including dense fallbacks participate, even on repeated requests.
    /// Never change the export cache before every rank verifies all rows.
    pub fn collect_owner_faces(
        &self,
        layout: &dyn Exchange,
        rank: usize,
        owners: &[usize],
        generation: &[u8; 32],
    ) -> Result<(), String> {
        let size = layout.rank_count().get();
        let prepared = (|| -> Result<_, String> {
            if rank >= size
                || owners.len() != self.cells.len()
                || owners.iter().any(|&r| r >= size)
                || self.domain.boundary != Boundary3::Periodic
            {
                return Err("invalid periodic surface owners".into());
            }
            let expected = match self.routing.as_deref().map(|d| &d.remote) {
                Some(Remote::Distributed(key)) => *key,
                Some(Remote::Stored(_) | Remote::Published | Remote::Packed(_)) => {
                    return Err("already stored owner surface route".into());
                }
                None => seal(&self.faces),
            };
            let key = digest_rows(
                &[b"collect-owner-surfaces-v1", generation, &expected],
                owners,
                |w, &owner| w.usize(owner),
            );
            Ok((expected, key, self.surface_block(rank, owners, &key)?))
        })();
        layout.agree_bytes(&[u8::from(prepared.is_ok())])?;
        let (expected, key, block) = prepared?;
        layout.agree_bytes(&key)?;
        let ranks: Vec<_> = (0..size).collect();
        let candidate = layout
            .exchange(&ranks, &|_| Ok(block.clone()))
            .and_then(|packets| {
                if packets.len() != size {
                    return Err("missing surface producer".into());
                }
                self.decode_surfaces(owners, &key, &expected, &packets)
            });
        layout.agree_bytes(&[u8::from(candidate.is_ok())])?;
        if let Some(rows) = candidate? {
            let _ = self.routing.as_ref().expect("routed").export.set(rows);
        }
        Ok(())
    }
}
