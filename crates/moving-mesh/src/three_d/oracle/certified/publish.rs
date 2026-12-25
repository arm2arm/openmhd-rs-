//! Publish ordered drift metrics from paired owner patches.
//! Receivers decode measured binary64 quantities, never exact clipping
//! certificates for cells outside the incident halo. Publication is tiled
//! in permanent ID order and does not change the local incidence order.
use super::*;
use crate::three_d::routed_faces::publication::Publication;
use std::sync::OnceLock;

mod blocks;
pub(super) mod flux;
mod incident;
mod owned;

pub(super) const FULL: u8 = 0;
pub(super) const VERTICES: u8 = 1;
pub(super) const FLUX: u8 = 2;
pub(super) const REPLAY: u8 = 3;
pub(super) const REPLAY_FLUX: u8 = 4;
pub(super) const BLOCKS: u8 = 5;
pub(super) const OWNED: u8 = 6;
pub(super) const LOCAL_MOMENTS: u8 = 7;

fn owner_fans(mode: u8) -> bool {
    matches!(mode, OWNED | LOCAL_MOMENTS)
}

fn grouped(mode: u8) -> bool {
    matches!(mode, BLOCKS | OWNED | LOCAL_MOMENTS)
}

fn replay(mode: u8) -> bool {
    matches!(mode, REPLAY | REPLAY_FLUX | BLOCKS | OWNED | LOCAL_MOMENTS)
}

fn flux_only(mode: u8) -> bool {
    matches!(mode, FLUX | REPLAY_FLUX | BLOCKS | OWNED | LOCAL_MOMENTS)
}

fn tag(mode: u8) -> u64 {
    match mode {
        FULL => METRICS,
        VERTICES => INCIDENT_METRICS,
        FLUX => 0x564f_524f_434c_0009,
        REPLAY => 0x564f_524f_434c_000c,
        REPLAY_FLUX => 0x564f_524f_434c_000d,
        BLOCKS => 0x564f_524f_434c_000e,
        OWNED => 0x564f_524f_434c_000f,
        LOCAL_MOMENTS => 0x564f_524f_434c_0010,
        _ => unreachable!("invalid internal face protocol"),
    }
}

const METRICS: u64 = 0x564f_524f_434c_0007;
const INCIDENT_METRICS: u64 = 0x564f_524f_434c_0008;

#[derive(Default)]
pub(super) struct Charge {
    kept: usize,
    bytes: usize,
    work: Budget,
    closure: Vec3,
}

impl Charge {
    pub(super) fn new(piece: &OwnerAssembly, kept: usize, bytes: usize) -> Self {
        let q = &piece.quality;
        Self {
            kept,
            bytes,
            work: piece.budget.clone(),
            closure: [
                q.maximum_normal_closure,
                q.maximum_affine_closure,
                q.maximum_centroid_closure,
            ],
        }
    }

    fn write(&self, out: &mut Encoder) {
        out.usize(self.kept);
        out.usize(self.bytes);
        out.usize(self.work.predicates);
        out.usize(self.work.contacts);
        out.usize(self.work.planes);
        out.floats(&self.closure);
    }
}

fn vector(input: &mut Decoder<'_>) -> Wire<Vec3> {
    let v: Vec3 = input.floats()?;
    if v.iter().any(|x| !x.is_finite()) {
        return Err("nonfinite endpoint vector".into());
    }
    Ok(v)
}

fn tensor(input: &mut Decoder<'_>) -> Wire<Tensor3> {
    Ok([vector(input)?, vector(input)?, vector(input)?])
}

fn positive(input: &mut Decoder<'_>) -> Wire<f64> {
    let v = input.float()?;
    if !v.is_finite() || v <= 0. {
        return Err("invalid positive endpoint measure".into());
    }
    Ok(v)
}

fn face_record<const MODE: u8>(face: &SharedFace3, translation: Vec3) -> Wire<Vec<u8>> {
    let mut out = Encoder::new();
    write_face::<MODE>(&mut out, face, translation)?;
    Ok(out.finish())
}

fn write_face<const MODE: u8>(
    out: &mut Encoder,
    face: &SharedFace3,
    translation: Vec3,
) -> Wire<()> {
    let right = face.right.ok_or("nonperiodic drift face")?;
    if MODE != FULL {
        incident::write_pair(out, right, face.right_wrapped_image)?;
    } else {
        out.usize(right as usize);
        for image in face.right_wrapped_image.0 {
            out.u64(image as u64);
        }
    }
    if !replay(MODE) {
        out.floats(&translation);
    }
    out.float(face.area);
    if !replay(MODE) {
        out.floats(&face.normal);
    }
    out.floats(&face.centroid_offset);
    if grouped(MODE) {
        // A non-unit domain may round after rescaling the integral. The
        // physical centroid and normal alone need not reproduce that bit.
        let d = moments::dot(face.centroid_offset, face.normal);
        let explicit = d.to_bits() != face.plane_distance.to_bits();
        out.boolean(explicit);
        if explicit {
            out.float(face.plane_distance);
        }
    } else {
        out.float(face.plane_distance);
    }
    if MODE != FULL {
        if !flux_only(MODE) {
            incident::write_tensor(out, &mesh(face.covariance())?);
        }
        return Ok(());
    }
    for row in &mesh(face.covariance())? {
        out.floats(row);
    }
    out.usize(face.polygon.len());
    for x in &face.polygon {
        out.floats(x);
    }
    out.boolean(face.local_fan().is_some());
    if let Some(fan) = face.local_fan() {
        for p in &fan.offsets {
            out.floats(p);
        }
        out.floats(&fan.centroid);
        for &a in &fan.triangle_areas {
            out.float(a);
        }
    }
    Ok(())
}

fn read_distance(
    input: &mut Decoder<'_>,
    packed: bool,
    centroid: Vec3,
    normal: Vec3,
) -> Wire<(f64, bool)> {
    let explicit = !packed || input.boolean()?;
    let distance = if explicit {
        positive(input)?
    } else {
        let d = moments::dot(centroid, normal);
        if !d.is_finite() || d <= 0. {
            return Err("invalid replayed plane distance".into());
        }
        d
    };
    Ok((distance, explicit))
}

fn read_face<const MODE: u8>(
    input: &mut Decoder<'_>,
    motion: &Drift<'_>,
    left: usize,
    site: Generator3,
) -> Wire<(SharedFace3, Vec3, bool)> {
    let (right, image) = if MODE != FULL {
        incident::read_pair(input)?
    } else {
        (
            input.usize()?,
            Image3([
                input.u64()? as i64,
                input.u64()? as i64,
                input.u64()? as i64,
            ]),
        )
    };
    if image.0.iter().any(|k| !(-1..=1).contains(k)) {
        return Err("drift image range".into());
    }
    let neighbour = motion.at(right)?;
    let (key, sign) = mesh(key(site, neighbour, image))?;
    if sign != 1 {
        return Err("reversed drift producer".into());
    }
    let (translation, area, normal) = if replay(MODE) {
        // Use the lifted drift at this endpoint, including the transmitted
        // wrapped image. A nearest-image rule would lose periodic self pairs.
        let width = motion.path.domain().width.map(D::from_f64);
        let delta = mesh(separation(site, neighbour, image, &width))?;
        let (normal, _) = mesh(moments::normal_and_axis(&delta))?;
        (
            mesh(assembly::chart_translation(delta))?,
            positive(input)?,
            normal,
        )
    } else {
        (vector(input)?, positive(input)?, vector(input)?)
    };
    let centroid_offset = vector(input)?;
    let (plane_distance, explicit) = read_distance(input, grouped(MODE), centroid_offset, normal)?;
    let covariance = match MODE {
        FLUX | REPLAY_FLUX | BLOCKS | OWNED | LOCAL_MOMENTS => None,
        VERTICES | REPLAY => Some(incident::read_tensor(input)?),
        _ => Some(tensor(input)?),
    };
    let n = if MODE != FULL { 0 } else { input.count(24)? };
    if MODE == FULL && !(3..=256).contains(&n) {
        return Err("drift polygon size".into());
    }
    let polygon = (0..n).map(|_| vector(input)).collect::<Wire<Vec<_>>>()?;
    let local_fan = if MODE == FULL && input.boolean()? {
        Some(moments::LocalFaceFan {
            offsets: (0..n).map(|_| vector(input)).collect::<Wire<_>>()?,
            centroid: vector(input)?,
            triangle_areas: (2..n).map(|_| positive(input)).collect::<Wire<_>>()?,
        })
    } else {
        None
    };
    Ok((
        SharedFace3 {
            key,
            left: left as u32,
            right: Some(right as u32),
            right_wrapped_image: image,
            area,
            normal,
            centroid_offset,
            plane_distance,
            polygon,
            detail: covariance.map(|tensor| SharedFace3::details(tensor, local_fan)),
        },
        translation,
        explicit,
    ))
}

impl patch::Paired {
    fn record<const MODE: u8>(&self, index: usize) -> Wire<Vec<u8>> {
        let p = &self.patch;
        let s = p
            .indices
            .binary_search(&index)
            .map_err(|_| "not a local drift owner")?;
        let mut out = Encoder::new();
        out.bytes(&p.generation);
        out.usize(index);
        self.charges[s].write(&mut out);
        self.write_cell::<MODE>(&mut out, index, s)?;
        Ok(seal(tag(MODE), &out.finish()))
    }

    fn write_cell<const MODE: u8>(&self, out: &mut Encoder, index: usize, s: usize) -> Wire<()> {
        let p = &self.patch;
        let cell = &p.cells[s];
        out.float(cell.volume);
        out.floats(&cell.centroid_offset);
        if MODE != FULL {
            if MODE != LOCAL_MOMENTS {
                incident::write_tensor(out, &mesh(cell.central_second_moment())?);
            }
            out.float(cell.bounding_radius);
            if owner_fans(MODE) {
                out.float(cell.surface_area);
                out.float(cell.minimum_generator_face_distance);
            }
        } else {
            for row in &mesh(cell.central_second_moment())? {
                out.floats(row);
            }
        }
        // FaceKey3 orders interior faces by low ID, high ID and lifted
        // image. A periodic self-pair appears twice but has one positive side.
        let positive = cell.incidences.iter().filter(|r| r.sign == 1);
        let count = positive.clone().count();
        if grouped(MODE) {
            // The compact row stores the global ordinal in the high word
            // of the face count. Detect even a swap of equal-sized rows.
            let left = u32::try_from(index).map_err(|_| "drift index overflow")?;
            let n = u32::try_from(count).map_err(|_| "drift face count overflow")?;
            out.u64((u64::from(left) << 32) | u64::from(n));
        } else {
            out.usize(count);
        }
        for inc in positive {
            let j = inc.face as usize;
            if p.faces[j].left as usize != index {
                return Err("drift left owner".into());
            }
            if grouped(MODE) {
                write_face::<MODE>(out, &p.faces[j], p.support.translations[j])?;
            } else {
                out.bytes(&face_record::<MODE>(
                    &p.faces[j],
                    p.support.translations[j],
                )?);
            }
        }
        Ok(())
    }
}

struct Inventory<const MODE: u8> {
    cells: Vec<CellGeometry3>,
    faces: Vec<SharedFace3>,
    publication: Option<Publication>,
    incidence: Vec<Vec<FaceIncidence3>>,
    incident: Vec<usize>,
    planes: Option<Encoder>,
    quality: GeometryQuality3,
    cost: ClipCensus3,
    report: DriftAssembly3,
}

impl<const MODE: u8> Inventory<MODE> {
    #[cfg(test)]
    fn new(pair: &patch::Paired, index: (usize, bool)) -> Self {
        Self::prepare(pair, index, false, TILE)
    }

    fn prepare(pair: &patch::Paired, index: (usize, bool), compact: bool, tile: usize) -> Self {
        let c = pair.cost;
        Self {
            cells: Vec::with_capacity(c.global_cells),
            faces: if compact {
                Vec::new()
            } else {
                Vec::with_capacity(c.global_faces)
            },
            publication: compact.then(|| {
                Publication::new(c.global_faces, c.incident_faces, c.global_cells <= tile)
            }),
            incidence: if owner_fans(MODE) {
                Vec::new()
            } else {
                vec![Vec::new(); c.global_cells]
            },
            incident: Vec::with_capacity(c.incident_faces),
            planes: replay(MODE).then(Encoder::new),
            quality: GeometryQuality3::default(),
            cost: ClipCensus3::default(),
            report: DriftAssembly3 {
                indexed_sites: index.0,
                wide_retry: index.1,
                owned_cells: c.local_cells,
                incident_faces: c.incident_faces,
                imported_clips: c.imported,
                certificate_bytes: c.received,
                local_clip_bytes: pair.charges.iter().map(|charge| charge.bytes).sum(),
                moment_bytes: c.moment_bytes,
                clip_review: pair.review,
                metric_blocks: grouped(MODE).then_some([0; 4]),
                ..Default::default()
            },
        }
    }

    fn measure_packet(&mut self, local: bool, bytes: usize) {
        if local {
            self.report.published_bytes += bytes;
        } else {
            self.report.imported_bytes += bytes;
        }
        if let Some(count) = &mut self.report.metric_blocks {
            count[usize::from(!local)] += 1;
        }
    }

    fn charge(&mut self, input: &mut Decoder<'_>, cells: usize) -> Wire<()> {
        let quality = &mut self.quality;
        for total in [
            &mut self.cost.retained_planes,
            &mut self.cost.bytes,
            &mut quality.predicate_operations,
            &mut quality.certified_contact_planes,
            &mut quality.clipping_planes,
        ] {
            *total = total
                .checked_add(input.usize()?)
                .ok_or("drift cost overflow")?;
        }
        let [normal, affine, centroid] = vector(input)?;
        quality.maximum_normal_closure = quality.maximum_normal_closure.max(normal);
        quality.maximum_affine_closure = quality.maximum_affine_closure.max(affine);
        quality.maximum_centroid_closure = quality.maximum_centroid_closure.max(centroid);
        self.cost.owners += cells;
        self.cost.candidate_planes = quality
            .clipping_planes
            .checked_add(6 * self.cost.owners)
            .ok_or("drift plane count")?;
        Ok(())
    }

    fn append(
        &mut self,
        packet: &[u8],
        motion: &Drift<'_>,
        patch: &LocalSupportedGeometry3,
        cut: SupportCut<'_>,
    ) -> Wire<()> {
        let index = self.cells.len();
        let tag = tag(MODE);
        let mut input = Decoder::new(unseal(packet, tag)?);
        if input.bytes()? != patch.generation || input.usize()? != index {
            return Err("wrong drift publication generation or owner".into());
        }
        self.charge(&mut input, 1)?;
        self.measure_packet(
            *cut.owners.get(index).ok_or("drift owner index")? == cut.rank,
            packet.len(),
        );
        self.append_cell(&mut input, motion, patch, cut, 0)?;
        input.finish()
    }

    fn append_cell(
        &mut self,
        input: &mut Decoder<'_>,
        motion: &Drift<'_>,
        patch: &LocalSupportedGeometry3,
        cut: SupportCut<'_>,
        base: usize,
    ) -> Wire<()> {
        let index = self.cells.len();
        let generator = motion.at(index)?;
        let local = *cut.owners.get(index).ok_or("drift owner index")? == cut.rank;
        self.cells.push(CellGeometry3 {
            generator,
            volume: positive(input)?,
            centroid_offset: vector(input)?,
            central_second_moment: match MODE {
                LOCAL_MOMENTS => None,
                FULL => Some(Box::new(tensor(input)?)),
                _ => Some(Box::new(incident::read_tensor(input)?)),
            },
            // The producer has already checked these against the complete fan.
            bounding_radius: if MODE != FULL { positive(input)? } else { 0. },
            surface_area: if owner_fans(MODE) {
                positive(input)?
            } else {
                0.
            },
            minimum_generator_face_distance: if owner_fans(MODE) {
                positive(input)?
            } else {
                0.
            },
            incidences: Vec::new(),
        });
        let count = if grouped(MODE) {
            let code = input.u64()?;
            if (code >> 32) as usize != index {
                return Err("out-of-order drift cell".into());
            }
            code as u32 as usize
        } else {
            input.count(8)?
        };
        if count > clip::MAX_FACES {
            return Err("excess drift faces".into());
        }
        if local {
            self.report.published_faces += count;
        }
        for _ in 0..count {
            let offset = base + input.consumed().len();
            let raw = if grouped(MODE) {
                None
            } else {
                Some(input.bytes()?)
            };
            let (face, right_translation, explicit) = match raw {
                None => read_face::<MODE>(input, motion, index, generator)?,
                Some(bytes) => {
                    let mut row = Decoder::new(bytes);
                    let face = read_face::<MODE>(&mut row, motion, index, generator)?;
                    row.finish()?;
                    face
                }
            };
            if let Some(count) = &mut self.report.metric_blocks {
                count[2 + usize::from(!local)] += usize::from(explicit);
            }
            if self.faces.last().is_some_and(|f| f.key >= face.key) {
                return Err("duplicate or unordered paired face".into());
            }
            let right = face.right.ok_or("drift face without right owner")? as usize;
            let local = cut.incident(index, right).then_some(self.incident.len());
            if let Some(s) = local {
                let expected = patch.faces.get(s).ok_or("extra incident drift face")?;
                // Independently check both omitted vectors on both incident
                // owners, including signed zeros. Other ranks agree on the
                // ordered reconstruction below before publishing any rows.
                if !face.same_surface(expected)
                    || right_translation.map(f64::to_bits)
                        != patch.support.translations[s].map(f64::to_bits)
                    || match raw {
                        Some(bytes) => {
                            bytes != face_record::<MODE>(expected, patch.support.translations[s])?
                        }
                        None => false,
                    }
                {
                    return Err("paired drift face differs on its incident owner".into());
                }
                self.incident.push(
                    self.publication
                        .as_ref()
                        .map_or(self.faces.len(), Publication::len),
                );
            }
            if let Some(planes) = &mut self.planes {
                planes.floats(&right_translation);
                planes.floats(&face.normal);
                if grouped(MODE) {
                    planes.float(face.plane_distance);
                }
                self.report.replayed_planes += 1;
            }
            if owner_fans(MODE) {
                // Both incident owners verified this face above. Reuse their
                // existing sides after the final global face index is known.
                if let Some(rows) = &mut self.publication {
                    mesh(rows.push(&face, local, offset))?;
                } else {
                    u32::try_from(self.faces.len()).map_err(|_| "drift face overflow")?;
                    self.faces.push(face);
                }
                continue;
            }
            let closed = assembly::ClosedFace {
                face,
                right_translation,
                support: FaceSupport3 { planes: Vec::new() },
            };
            mesh(closed.publish_to(|i, row| self.incidence[i].push(row), &mut self.faces, None))?;
        }
        Ok(())
    }

    fn finish(
        mut self,
        pair: patch::Paired,
        length: f64,
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        let mut patch = pair.patch;
        if self.cells.len() != pair.cost.global_cells
            || self
                .publication
                .as_ref()
                .map_or(self.faces.len(), Publication::len)
                != pair.cost.global_faces
            || self.incident.len() != patch.faces.len()
            || self.incident.len() != patch.support.planes.len()
        {
            return Err("incomplete drift metric inventory".into());
        }
        if owner_fans(MODE) {
            self.report.owner_cell_moments = owned::adopt::<MODE>(
                &mut self.cells,
                &mut patch,
                &self.incident,
                self.publication.is_none().then_some(&self.faces),
            )?;
            if self
                .report
                .owner_cell_moments
                .is_some_and(|[n, _]| n != self.report.owned_cells)
            {
                return Err("wrong number of local cell moments".into());
            }
        } else {
            for (c, rows) in self.cells.iter_mut().zip(self.incidence) {
                c.incidences = rows;
            }
        }
        let mut storage = [0, 0, 0, std::mem::size_of::<FaceIncidence3>()];
        for cell in &self.cells {
            storage[0] += usize::from(!cell.incidences.is_empty());
            storage[1] += cell.incidences.len();
            storage[2] += cell.incidences.capacity();
        }
        self.report.incidence_storage = storage;
        if let Some(rows) = &self.publication {
            let [entries, transport] = rows.capacities();
            self.report.publication_storage = Some([
                patch.faces.capacity(),
                self.faces.capacity(),
                entries,
                transport,
                size_of::<Option<Publication>>(),
                0,
            ]);
            self.faces = patch.faces;
        } else if MODE != FULL {
            // Ordered metric equality and mutual fan digests have already
            // been checked. Move the owned polygons, avoiding a second copy.
            for (&j, source) in self.incident.iter().zip(patch.faces) {
                let target = &mut self.faces[j];
                if flux_only(MODE) {
                    if !target.same_surface(&source) || source.detail.is_none() {
                        return Err("unmatched incident surface".into());
                    }
                } else if !target.same_metrics(&source) {
                    return Err("unmatched incident face metrics".into());
                }
                target.polygon = source.polygon;
                target.detail = source.detail;
            }
        }
        self.report.resident_polygons = if MODE != FULL {
            self.incident.len()
        } else {
            self.faces.len()
        };
        let mut geometry = if owner_fans(MODE) {
            mesh(publish_checked_cells(
                patch.domain,
                self.cells,
                self.faces,
                self.quality,
            ))?
        } else {
            mesh(publish_metrics(
                patch.domain,
                self.cells,
                self.faces,
                length,
                self.quality,
                MODE != FULL,
            ))?
        };
        if let Some(rows) = self.publication {
            mesh(rows.install(&mut geometry))?;
        }
        Ok((
            SupportedGeometry3 {
                geometry,
                support: patch.support.planes,
                support_ordinals: Some(self.incident.into()),
                own_faces: None,
                cartesian_product: false,
            },
            self.cost,
            self.report,
        ))
    }
}

impl patch::Paired {
    pub(super) fn publish<const MODE: u8, const CELLS_PER_TILE: usize>(
        self,
        motion: &Drift<'_>,
        cut: SupportCut<'_>,
        layout: &dyn Exchange,
        team: Option<&RankTeam>,
        length: f64,
        (index, compact): ((usize, bool), bool),
    ) -> Wire<(SupportedGeometry3, ClipCensus3, DriftAssembly3)> {
        let owners = cut.owners;
        agree(
            layout,
            if self.charges.len() == self.patch.cells.len()
                && self.patch.site_count == owners.len()
                && (MODE != LOCAL_MOMENTS || owned::same_owners(&self.patch.indices, cut))
                && self.cost.global_cells == owners.len()
                && (!compact
                    || (owner_fans(MODE)
                        && self.cost.global_faces <= u32::MAX as usize
                        && self.cost.global_faces >= self.cost.incident_faces
                        && self.cost.incident_faces == self.patch.faces.len()))
                && self.patch.support.translations.len() == self.patch.faces.len()
            {
                Ok(())
            } else {
                Err("invalid owner patch".into())
            },
        )?;
        let mut state = Inventory::<MODE>::prepare(&self, index, compact, CELLS_PER_TILE);
        if MODE != FULL {
            state.report.polygon_check_bytes = incident::compare(&self.patch, cut, layout, team)?;
        }
        for (tile, placement) in owners.chunks(CELLS_PER_TILE).enumerate() {
            let start = tile * CELLS_PER_TILE;
            let grouped = grouped(MODE).then(|| blocks::Tile::new(start, placement));
            let placement = grouped
                .as_ref()
                .map_or(placement, |tile| tile.ranks.as_slice());
            let pins: Vec<OnceLock<[u8; 32]>> =
                (0..placement.len()).map(|_| OnceLock::new()).collect();
            let packets = agree(
                layout,
                layout.exchange(placement, &|slot| {
                    let pin = pins.get(slot).ok_or("bad paired publication slot")?;
                    let packet = if let Some(group) = &grouped {
                        group.record::<MODE>(&self, cut.rank, slot)?
                    } else {
                        self.record::<MODE>(start + slot)?
                    };
                    pin.set(digest(&[&packet]))
                        .map_err(|_| "duplicate drift producer")?;
                    Ok(packet)
                }),
            )?;
            // Require every original producer to recognize its own bytes.
            // Every receiver agrees on the same ordered tile before decoding.
            let stamp = agree(
                layout,
                (|| -> Wire<_> {
                    if packets.len() != placement.len() {
                        return Err("missing paired metric block".into());
                    }
                    let mut hashes = Encoder::new();
                    for ((packet, pin), &owner) in packets.iter().zip(pins).zip(placement) {
                        let hash = digest(&[packet]);
                        if pin.into_inner() != (owner == cut.rank).then_some(hash) {
                            return Err("drift producer mismatch".into());
                        }
                        hashes.bytes(&hash);
                    }
                    Ok(digest(&[&hashes.finish()]))
                })(),
            )?;
            layout.agree_bytes(&stamp)?;
            let decoded = on_team(team, || -> Wire<()> {
                if let Some(group) = &grouped {
                    return group.decode(&mut state, &packets, motion, &self.patch, cut);
                }
                for packet in &packets {
                    state.append(packet, motion, &self.patch, cut)?;
                }
                Ok(())
            });
            if let Some(planes) = &mut state.planes {
                // Bind the recovered vectors to this exact ordered set of
                // owner packets in the existing tile acceptance collective.
                let mut receipt = [0; 33];
                if decoded.is_ok() {
                    receipt[0] = 1;
                    receipt[1..]
                        .copy_from_slice(&digest(&[&stamp, &std::mem::take(planes).finish()]));
                }
                layout.agree_bytes(&receipt)?;
                decoded?;
            } else {
                agree(layout, decoded)?;
            }
            if let (Some(rows), Some(group)) = (&mut state.publication, grouped) {
                let own = group.ranks.iter().position(|&r| r == cut.rank);
                state.report.deferred_publication = rows.retain_tile(packets, group.slots, own);
            }
        }
        agree(layout, on_team(team, || state.finish(self, length)))
    }
}

#[cfg(test)]
mod tests {
    use super::super::tests::{fixture, same_cells_and_faces};
    use super::*;
    use mhd_parallel::layout::LocalLayout;

    #[test]
    fn accepted_surface_storage_tracks_full_and_remote_charts() -> Wire<()> {
        let (domain, mut sites) = fixture();
        // Split a repeated layer to produce both narrow and ordinary faces.
        sites[0].position[2] += 1. / 1_048_576.;
        let supported = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let geometry = supported.geometry();
        let path = GeneratorPath3::new(geometry);
        let velocities = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let motion = Drift {
            path: &path,
            velocities: &velocities,
            dt: 0.25,
        };
        let [n, cap, _, tensors, fans, detail, header, polygons, arrays] =
            geometry.surface_storage();
        assert_eq!(n, tensors);
        assert!(cap >= n && fans > 0 && fans < n);
        assert!(detail >= size_of::<Tensor3>() && header == size_of::<moments::LocalFaceFan>());
        assert!(polygons >= 72 * n && arrays >= 80 * fans);
        for face in geometry.faces() {
            let left = face.left as usize;
            let site = geometry.cells()[left].generator;
            // Full records preserve all chart words, even when the rounded
            // vertices alone would give different integration weights.
            let bytes = face_record::<FULL>(face, [0.; 3])?;
            let (full, _, _) = read_face::<FULL>(&mut Decoder::new(&bytes), &motion, left, site)?;
            assert_eq!(bytes, face_record::<FULL>(&full, [0.; 3])?);
            assert!(face.same_metrics(&full));
            assert_eq!(
                mesh(face.central_third_moments())?.map(f64::to_bits),
                mesh(full.central_third_moments())?.map(f64::to_bits),
            );
            let bytes = face_record::<FLUX>(face, [0.; 3])?;
            let (mut remote, _, _) =
                read_face::<FLUX>(&mut Decoder::new(&bytes), &motion, left, site)?;
            assert!(face.same_surface(&remote));
            assert!(!face.same_metrics(&remote));
            assert!(remote.covariance().is_err() && remote.local_fan().is_none());
            assert!(remote.checked_polygon().is_err());
            remote.detail = Some(SharedFace3::details(mesh(face.covariance())?, None));
            assert!(face.same_metrics(&remote));
            assert!(remote.local_fan().is_none() && remote.central_third_moments().is_err());
        }
        Ok(())
    }

    #[test]
    fn published_drift_matches_complete_clip_and_periodic_self_pairs() -> Wire<()> {
        let (domain, mut sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        for n in [8, 1] {
            sites.truncate(n);
            let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
            let path = GeneratorPath3::new(start.geometry());
            let v = sites.iter().map(|g| (g.id, [2.25, -1.5, 0.875])).collect();
            let owners = vec![0; n];
            let (full, cost, _) = HalfSpaceOracle3::build_drift_supported_periodic(
                &path, &v, 1., &owners, true, &layout, None,
            )?;
            let (got, observed, audit) = HalfSpaceOracle3::build_paired_drift_periodic(
                &path, &v, 1., &owners, &layout, None,
            )?;
            let (local, local_cost, local_audit) =
                HalfSpaceOracle3::build_incident_polygon_drift_periodic(
                    &path, &v, 1., &owners, &layout, None,
                )?;
            same_cells_and_faces(full.geometry(), local.geometry());
            assert_eq!(local_cost, cost);
            assert_eq!(local.support_counts(), full.support_counts());
            assert_eq!(local_audit.resident_polygons, full.geometry().faces().len());
            assert_eq!(local_audit.polygon_check_bytes, 0);
            assert!(local_audit.published_bytes < audit.published_bytes);
            let (flux, flux_cost, flux_audit) = HalfSpaceOracle3::build_flux_moment_drift_periodic(
                &path,
                &v,
                1.,
                &owners,
                &layout,
                None,
                |g| Ok(vec![0; g.faces().len()]),
            )?;
            same_cells_and_faces(full.geometry(), flux.geometry());
            for geometry in [
                full.geometry(),
                got.geometry(),
                local.geometry(),
                flux.geometry(),
            ] {
                let [n, _, _, tensors, fans, _, _, _, _] = geometry.surface_storage();
                assert_eq!(tensors, n);
                assert_eq!(fans, full.geometry().surface_storage()[4]);
            }
            assert_eq!(flux_cost, cost);
            assert_eq!(
                flux_audit.flux_moments,
                Some([full.geometry().faces().len(), 0, 0, 0])
            );
            assert!(flux_audit.published_bytes < local_audit.published_bytes);
            assert_eq!(flux_audit.clip_review, Some([1, n, 0, 0, 0, 0]));
            assert!(local_audit.clip_review.is_none());
            assert!(audit.clip_review.is_none());
            same_cells_and_faces(full.geometry(), got.geometry());
            assert_eq!(
                format!("{:?}", full.geometry().quality()),
                format!("{:?}", got.geometry().quality())
            );
            assert_eq!(full.support_ordinals(), got.support_ordinals());
            assert!(
                full.support
                    .iter()
                    .map(|v| &v.planes)
                    .eq(got.support.iter().map(|v| &v.planes))
            );
            assert_eq!(cost, observed);
            assert_eq!(audit.owned_cells, n);
            assert_eq!(audit.local_clip_bytes, observed.bytes);
            assert_eq!(audit.published_faces, full.geometry().faces().len());
            assert_eq!((audit.imported_bytes, audit.imported_clips), (0, 0));
            assert!(audit.published_bytes > 0 && !audit.wide_retry);
        }
        Ok(())
    }

    #[test]
    fn replay_preserves_periodic_planes_and_removes_six_words_per_face() -> Wire<()> {
        let (mut domain, mut sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        domain.width = [1.25, 1.5, 1.];
        // Nonuniform velocities and multiple image crossings, then all
        // self pairs. A rounded, normalized chart displacement is not
        // necessarily the exact normal of the original bisector.
        for n in [8, 1] {
            sites.truncate(n);
            let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
            let path = GeneratorPath3::new(start.geometry());
            let v = sites
                .iter()
                .enumerate()
                .map(|(i, g)| {
                    let x = i as f64 * 0.0013;
                    (g.id, [2.73 + x, -1.915 + x * x, 0.892 - x])
                })
                .collect();
            let owners = vec![0; n];
            let flux = |g: &ValidatedGeometry3| Ok(vec![0; g.faces().len()]);
            for routed in [false, true] {
                let (reference, checked, old) = if routed {
                    HalfSpaceOracle3::build_flux_moment_drift_periodic(
                        &path, &v, 1., &owners, &layout, None, flux,
                    )?
                } else {
                    HalfSpaceOracle3::build_incident_polygon_drift_periodic(
                        &path, &v, 1., &owners, &layout, None,
                    )?
                };
                let (new, cost, report) = HalfSpaceOracle3::build_replayed_drift_periodic(
                    &path,
                    &v,
                    1.,
                    &owners,
                    &layout,
                    None,
                    if routed { Some(&flux) } else { None },
                )?;
                same_cells_and_faces(reference.geometry(), new.geometry());
                assert_eq!(reference.support_counts(), new.support_counts());
                assert_eq!(checked, cost);
                assert_eq!(report.published_faces, reference.geometry().faces().len());
                assert_eq!(report.replayed_planes, report.published_faces);
                assert_eq!(
                    old.published_bytes,
                    report.published_bytes + 48 * report.replayed_planes
                );
                assert_eq!(report.flux_moments, old.flux_moments);
                assert_eq!(report.clip_review, Some([1, n, 0, 0, 0, 0]));
                assert_eq!(report.metric_blocks, None);
                if routed {
                    let (grouped, total, block) = HalfSpaceOracle3::build_grouped_drift_periodic(
                        &path, &v, 1., &owners, &layout, None, &flux,
                    )?;
                    same_cells_and_faces(new.geometry(), grouped.geometry());
                    assert_eq!(new.support_counts(), grouped.support_counts());
                    assert_eq!(
                        format!("{:?}", new.geometry().quality()),
                        format!("{:?}", grouped.geometry().quality())
                    );
                    assert_eq!(total, cost);
                    assert_eq!(block.flux_moments, report.flux_moments);
                    assert_eq!(block.clip_review, report.clip_review);
                    let [made, got, explicit, remote] = block.metric_blocks.unwrap();
                    assert_eq!([made, got, remote], [1, 0, 0]);
                    assert_eq!(
                        block.published_bytes + 176 * n + 15 * report.published_faces,
                        report.published_bytes + 192 + 8 * explicit
                    );
                }
            }
        }
        Ok(())
    }

    #[test]
    fn publication_rejects_stale_incomplete_and_inconsistent_rows() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let owners = [0; 8];
        let cut = SupportCut {
            owners: &owners,
            rank: 0,
        };
        let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let path = GeneratorPath3::new(start.geometry());
        let v = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let motion = Drift {
            path: &path,
            velocities: &v,
            dt: 0.25,
        };
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let work = cloud.clipping(true);
        let mut pair = work
            .paired(&[41; 32], &owners, 0, &layout, None, false)?
            .unwrap();
        let local = pair.record::<VERTICES>(0)?;
        let compact = pair.record::<REPLAY>(0)?;
        assert!(
            Inventory::<REPLAY>::new(&pair, (8, false))
                .append(&local, &motion, &pair.patch, cut)
                .is_err()
        );
        assert!(
            Inventory::<REPLAY_FLUX>::new(&pair, (8, false))
                .append(&compact, &motion, &pair.patch, cut)
                .is_err()
        );
        // The payload still has a valid seal when a receiver's local
        // plane differs. Reject even a one-bit change to an omitted word.
        for normal in [true, false] {
            let f = pair.patch.faces[0].normal[0];
            let g = pair.patch.support.translations[0][0];
            if normal {
                pair.patch.faces[0].normal[0] = f64::from_bits(f.to_bits() ^ 1);
            } else {
                pair.patch.support.translations[0][0] = f64::from_bits(g.to_bits() ^ 1);
            }
            assert_eq!(pair.record::<REPLAY>(0)?, compact);
            assert!(
                Inventory::<REPLAY>::new(&pair, (8, false))
                    .append(&compact, &motion, &pair.patch, cut)
                    .is_err()
            );
            pair.patch.faces[0].normal[0] = f;
            pair.patch.support.translations[0][0] = g;
        }
        Inventory::<REPLAY>::new(&pair, (8, false)).append(&compact, &motion, &pair.patch, cut)?;
        let mut wrong_mode = Inventory::<FULL>::new(&pair, (8, false));
        assert!(
            wrong_mode
                .append(&local, &motion, &pair.patch, cut)
                .is_err()
        );
        let first = pair.record::<FULL>(0)?;
        let second = pair.record::<FULL>(1)?;
        assert!(pair.record::<FULL>(8).is_err());
        let mut missing = Inventory::<FULL>::new(&pair, (8, false));
        missing.append(&first, &motion, &pair.patch, cut)?;
        assert!(missing.append(&first, &motion, &pair.patch, cut).is_err());
        assert!(
            Inventory::<FULL>::new(&pair, (8, false))
                .append(&second, &motion, &pair.patch, cut)
                .is_err()
        );
        let mut broken = first.clone();
        broken[47] ^= 1;
        assert!(
            Inventory::<FULL>::new(&pair, (8, false))
                .append(&broken, &motion, &pair.patch, cut)
                .is_err()
        );
        pair.patch.generation[0] ^= 1;
        assert!(
            Inventory::<FULL>::new(&pair, (8, false))
                .append(&first, &motion, &pair.patch, cut)
                .is_err()
        );
        pair.patch.generation[0] ^= 1;
        let previous = pair.patch.support.translations[0][0];
        pair.patch.support.translations[0][0] += 1.;
        let altered = pair.record::<FULL>(0)?;
        pair.patch.support.translations[0][0] = previous;
        assert!(
            Inventory::<FULL>::new(&pair, (8, false))
                .append(&altered, &motion, &pair.patch, cut)
                .is_err()
        );
        assert!(missing.finish(pair, work.length).is_err());
        Ok(())
    }

    #[test]
    fn published_radius_must_match_the_complete_owner_fan() -> Wire<()> {
        let (domain, sites) = fixture();
        let layout = LocalLayout(NonZeroUsize::MIN);
        let owners = [0; 8];
        let cut = SupportCut {
            owners: &owners,
            rank: 0,
        };
        let start = mesh(HalfSpaceOracle3::build_supported_periodic(domain, &sites))?;
        let path = GeneratorPath3::new(start.geometry());
        let v = sites.iter().map(|g| (g.id, [0.; 3])).collect();
        let motion = Drift {
            path: &path,
            velocities: &v,
            dt: 0.25,
        };
        let cloud = mesh(IndexedPeriodicFaces3::new(domain, &sites))?;
        let work = cloud.clipping(true);
        let mut pair = work
            .paired(&[41; 32], &owners, 0, &layout, None, false)?
            .unwrap();
        pair.patch.cells[0].bounding_radius *= 2.;
        let mut inventory = Inventory::<VERTICES>::new(&pair, (8, false));
        for i in 0..owners.len() {
            inventory.append(&pair.record::<VERTICES>(i)?, &motion, &pair.patch, cut)?;
        }
        assert!(inventory.finish(pair, work.length).is_err());
        Ok(())
    }
}
