//! One periodic tessellation built jointly by peers with the same sites.
//!
//! Each process clips a contiguous range of cells and closes the faces whose
//! left cell is in its range. Where the right cell belongs to another process,
//! that process sends its side of the face with the exact polygon, so the
//! comparison of both sides is that of a build alone. Face keys begin with the
//! left cell, so the closed faces of all ranges follow each other in key order.
//! Every process receives them and publishes the complete geometry, equal to
//! that of a build alone.
use super::super::{assembly::ClosedFace, clip, moments::LocalFaceFan};
use super::*;
use mhd_io::{Decoder, Encoder};
use mhd_parallel::peers::{self, Peers, timed};
use std::ops::Range;

type Wire<T> = std::result::Result<T, String>;
type Parts = (Vec<CellGeometry3>, Vec<ClosedFace>, GeometryQuality3);

/// Work limits apply to runs of this many cells. Ranges keep them whole.
const TILE: usize = HalfSpaceOracle3::MAX_GENERATORS;
/// Consecutive cells encoded together.
const BLOCK: usize = 64;
/// First word of the message of a process that met an error.
const FAILED: f64 = -1.;

/// Cells of each process. The cells of a single tile are divided too, and
/// [`build`] checks their work limit at the end.
fn ranges(size: usize, count: usize) -> Vec<Range<usize>> {
    let unit = if count > TILE { TILE } else { 1 };
    let start = |r: usize| (count.div_ceil(unit) * r / size * unit).min(count);
    (0..size).map(|r| start(r)..start(r + 1)).collect()
}

fn text<T>(result: Result<T>) -> Wire<T> {
    result.map_err(|e| e.to_string())
}

fn words(bytes: &[u8]) -> impl Iterator<Item = f64> + '_ {
    bytes.chunks(8).map(|part| {
        let mut word = [0; 8];
        word[..part.len()].copy_from_slice(part);
        f64::from_bits(u64::from_le_bytes(word))
    })
}

/// The packets behind their number and byte lengths.
fn pack(packets: &[Vec<u8>]) -> Vec<f64> {
    let mut message =
        Vec::with_capacity(1 + packets.iter().map(|p| 2 + p.len() / 8).sum::<usize>());
    message.push(packets.len() as f64);
    message.extend(packets.iter().map(|p| p.len() as f64));
    message.extend(packets.iter().flat_map(|p| words(p)));
    message
}

/// Each packet of a message as words with its length in bytes.
fn unpack(message: &[f64]) -> Wire<Vec<(&[f64], usize)>> {
    let short = || "short message".to_owned();
    let count = *message.first().ok_or_else(short)? as usize;
    let lengths = message.get(1..1 + count).ok_or_else(short)?;
    let mut next = 1 + count;
    lengths
        .iter()
        .map(|&bytes| {
            let start = next;
            next += (bytes as usize).div_ceil(8);
            let packet = message.get(start..next).ok_or_else(short)?;
            Ok((packet, bytes as usize))
        })
        .collect()
}

fn bytes((words, length): (&[f64], usize)) -> Vec<u8> {
    let bytes = words.iter().flat_map(|w| w.to_bits().to_le_bytes());
    bytes.take(length).collect()
}

fn write_image(out: &mut Encoder, image: Image3) {
    let [x, y, z] = image.0.map(|v| v + 1);
    out.i32((9 * x + 3 * y + z) as i32);
}

fn read_image(input: &mut Decoder<'_>) -> Wire<Image3> {
    let code = i64::from(input.i32()?);
    Ok(Image3([code / 9 - 1, code / 3 % 3 - 1, code % 3 - 1]))
}

fn write_exact(out: &mut Encoder, value: &D) {
    let (sign, exponent, limbs) = value.components();
    out.i32(i32::from(sign));
    out.i32(exponent);
    out.usize(limbs.len());
    for &limb in limbs {
        out.i32(limb as i32);
    }
}

fn read_exact(input: &mut Decoder<'_>) -> Wire<D> {
    let sign = i8::try_from(input.i32()?).map_err(|_| "sign of an exact number")?;
    let exponent = input.i32()?;
    let count = input.count(4)?;
    let limbs = (0..count).map(|_| input.i32().map(|v| v as u32));
    text(D::from_components(
        sign,
        exponent,
        &limbs.collect::<Wire<Vec<_>>>()?,
    ))
}

fn write_tensor(out: &mut Encoder, tensor: &Tensor3) {
    for row in tensor {
        out.floats(row);
    }
}

fn read_tensor(input: &mut Decoder<'_>) -> Wire<Tensor3> {
    Ok([input.floats()?, input.floats()?, input.floats()?])
}

/// The right side of a face for the process of its left cell. Only the terms
/// that the comparison of both sides reads are sent.
fn write_side(out: &mut Encoder, left: usize, side: &RawFace) {
    out.usize(side.owner);
    out.usize(left);
    write_image(out, side.plane.wrapped_image);
    let integral = &side.integral;
    out.float(integral.area);
    out.floats(&integral.normal);
    out.floats(&integral.centroid);
    write_tensor(out, &integral.covariance);
    out.usize(side.points.len());
    for point in &side.points {
        for value in point.numerator.iter().chain([&point.denominator]) {
            write_exact(out, value);
        }
    }
}

struct Build<'a, 'b> {
    work: &'a OwnerClipping<'b>,
    /// Cells of every process.
    ranges: Vec<Range<usize>>,
    rank: usize,
}

impl Build<'_, '_> {
    fn process(&self, cell: usize) -> usize {
        self.ranges.partition_point(|range| range.end <= cell)
    }

    fn read_side(&self, input: &mut Decoder<'_>) -> Wire<(FaceKey3, RawFace)> {
        let (owner, left) = (input.usize()?, input.usize()?);
        let image = read_image(input)?;
        let sites = self.work.generators;
        let [Some(&site), Some(&other)] = [owner, left].map(|i| sites.get(i)) else {
            return Err("cell of a shared side".into());
        };
        let plane = text(bisector(site, other, left, image, self.work.width))?;
        if plane.sign != -1 || self.process(left) != self.rank {
            return Err("shared side of another process".into());
        }
        let integral = FaceIntegral {
            plane: 0,
            polygon: Vec::new(),
            area: input.float()?,
            normal: input.floats()?,
            centroid: input.floats()?,
            covariance: read_tensor(input)?,
            local_fan: None,
            distance: 0.,
        };
        let count = input.count(16)?;
        let point = |input: &mut Decoder<'_>| -> Wire<Point> {
            let mut value = || read_exact(input);
            Ok(Point {
                numerator: [value()?, value()?, value()?],
                denominator: value()?,
            })
        };
        let side = RawFace {
            owner,
            points: (0..count).map(|_| point(input)).collect::<Wire<_>>()?,
            integral,
            support: Vec::new(),
            plane,
        };
        Ok((side.plane.key, side))
    }

    /// Clip the own cells. Return them with the sides for other processes.
    fn clip(&self) -> Result<(assembly::PeriodicAssembly, Vec<Vec<Vec<u8>>>)> {
        let own = self.ranges[self.rank].clone();
        let work = self.work;
        let mut assembly = assembly::PeriodicAssembly::default();
        let mut sides = vec![Vec::new(); self.ranges.len()];
        let batch = NonZeroUsize::new(crate::parallel::team_size().saturating_mul(64)).unwrap();
        crate::parallel::visit_ordered(
            own.len(),
            batch,
            NonZeroUsize::MIN,
            |k| {
                let mut piece = OwnerAssembly::default();
                work.append_owner(own.start + k, &mut piece)?;
                let mut foreign = Vec::new();
                piece.raw.retain(|_, rows| {
                    rows.retain(|side| {
                        let left = side.plane.neighbour.filter(|_| side.plane.sign == -1);
                        let Some(left) = left.filter(|left| !own.contains(left)) else {
                            return true;
                        };
                        let mut out = Encoder::new();
                        write_side(&mut out, left, side);
                        foreign.push((self.process(left), out.finish()));
                        false
                    });
                    !rows.is_empty()
                });
                Ok((piece, foreign))
            },
            |k, computed: Result<_>| {
                let (piece, foreign) = computed?;
                for (process, side) in foreign {
                    sides[process].push(side);
                }
                let owner = own.start + k;
                assembly.append(owner, piece, work.generators, work.width, work.length)
            },
        )?;
        Ok((assembly, sides))
    }

    /// Close the own faces with the sides from other processes.
    fn close(
        &self,
        mut assembly: assembly::PeriodicAssembly,
        messages: &[Vec<f64>],
    ) -> Wire<Parts> {
        for (r, message) in messages.iter().enumerate() {
            if r == self.rank {
                continue;
            }
            let packets = unpack(message)?;
            let read = |k: usize| -> Wire<_> {
                let packet = bytes(packets[k]);
                let mut input = Decoder::new(&packet);
                let side = self.read_side(&mut input)?;
                input.finish().map(|()| side)
            };
            let sides = crate::parallel::map_indexed(packets.len(), NonZeroUsize::MIN, read);
            text(assembly.append_sides(
                sides.into_iter().collect::<Wire<_>>()?,
                self.work.generators,
            ))?;
        }
        text(assembly.into_parts())
    }

    /// The own cells and closed faces as one message.
    fn publish(&self, (cells, closed, quality): &Parts) -> Wire<Vec<f64>> {
        let own = &self.ranges[self.rank];
        let blocks = cells.len().div_ceil(BLOCK);
        let first =
            |cell: usize| closed.partition_point(|f| (f.face.left as usize) < own.start + cell);
        let encode = |b: usize| -> Wire<Vec<u8>> {
            let (start, end) = (b * BLOCK, cells.len().min((b + 1) * BLOCK));
            let mut out = Encoder::new();
            for cell in &cells[start..end] {
                out.float(cell.volume);
                out.floats(&cell.centroid_offset);
                write_tensor(&mut out, &text(cell.central_second_moment())?);
                out.float(cell.surface_area);
                out.float(cell.bounding_radius);
                out.float(cell.minimum_generator_face_distance);
            }
            let faces = &closed[first(start)..first(end)];
            out.usize(faces.len());
            for face in faces {
                write_closed(&mut out, face)?;
            }
            Ok(out.finish())
        };
        let mut out = Encoder::new();
        for v in [
            quality.maximum_normal_closure,
            quality.maximum_affine_closure,
            quality.maximum_centroid_closure,
        ] {
            out.float(v);
        }
        for v in [
            quality.certified_contact_planes,
            quality.clipping_planes,
            quality.predicate_operations,
        ] {
            out.usize(v);
        }
        let blocks = crate::parallel::map_indexed(blocks, NonZeroUsize::MIN, encode);
        let packets: Wire<Vec<_>> = std::iter::once(Ok(out.finish())).chain(blocks).collect();
        Ok(pack(&packets?))
    }

    fn receive(&self, process: usize, message: &[f64]) -> Wire<Parts> {
        let packets = unpack(message)?;
        let (&head, blocks) = packets.split_first().ok_or("empty message")?;
        let head = bytes(head);
        let mut input = Decoder::new(&head);
        let quality = GeometryQuality3 {
            relative_volume_closure: 0.,
            maximum_normal_closure: input.float()?,
            maximum_affine_closure: input.float()?,
            maximum_centroid_closure: input.float()?,
            certified_contact_planes: input.usize()?,
            clipping_planes: input.usize()?,
            predicate_operations: input.usize()?,
        };
        input.finish()?;
        let range = self.ranges[process].clone();
        if blocks.len() != range.len().div_ceil(BLOCK) {
            return Err("number of shared blocks".into());
        }
        let decode = |b: usize| -> Wire<(Vec<_>, Vec<_>)> {
            let start = range.start + b * BLOCK;
            let cells = start..range.end.min(start + BLOCK);
            let packet = bytes(blocks[b]);
            let mut input = Decoder::new(&packet);
            let read = |i: usize| -> Wire<_> {
                Ok(CellGeometry3 {
                    generator: self.work.generators[i],
                    volume: input.float()?,
                    centroid_offset: input.floats()?,
                    central_second_moment: Some(Box::new(read_tensor(&mut input)?)),
                    surface_area: input.float()?,
                    bounding_radius: input.float()?,
                    minimum_generator_face_distance: input.float()?,
                    incidences: Vec::new(),
                })
            };
            let own = cells.clone().map(read).collect::<Wire<_>>()?;
            let count = input.count(8)?;
            let faces = (0..count).map(|_| {
                let face = self.read_closed(&mut input)?;
                if !cells.contains(&(face.face.left as usize)) {
                    return Err("left cell of a shared face".into());
                }
                Ok(face)
            });
            let faces = faces.collect::<Wire<_>>()?;
            input.finish()?;
            Ok((own, faces))
        };
        let blocks = crate::parallel::map_indexed(blocks.len(), NonZeroUsize::MIN, decode);
        let (mut cells, mut closed) = (Vec::new(), Vec::new());
        for block in blocks {
            let (own, faces) = block?;
            cells.extend(own);
            closed.extend(faces);
        }
        Ok((cells, closed, quality))
    }

    fn read_closed(&self, input: &mut Decoder<'_>) -> Wire<ClosedFace> {
        let (left, right) = (input.usize()?, input.usize()?);
        let image = read_image(input)?;
        let sites = self.work.generators;
        let [Some(&low), Some(&high)] = [left, right].map(|i| sites.get(i)) else {
            return Err("cell of a shared face".into());
        };
        let (key, sign) = text(key(low, high, image))?;
        if sign != 1 {
            return Err("reversed shared face".into());
        }
        let right_translation = input.floats()?;
        let area = input.float()?;
        let normal = input.floats()?;
        let centroid_offset = input.floats()?;
        let plane_distance = input.float()?;
        let covariance = read_tensor(input)?;
        let count = input.count(24)?;
        let vectors = |input: &mut Decoder<'_>, n: usize| -> Wire<Vec<Vec3>> {
            (0..n).map(|_| input.floats()).collect()
        };
        let polygon = vectors(input, count)?;
        let local_fan = if input.boolean()? {
            Some(LocalFaceFan {
                offsets: vectors(input, count)?.into(),
                centroid: input.floats()?,
                triangle_areas: (2..count).map(|_| input.float()).collect::<Wire<_>>()?,
            })
        } else {
            None
        };
        let corners = input.count(8)?;
        let corner = |input: &mut Decoder<'_>| -> Wire<Vec<_>> {
            let count = input.count(8)?;
            let plane = |_| -> Wire<_> {
                Ok(VertexPlane3 {
                    neighbour: input.i32()? as u32,
                    image: read_image(input)?,
                })
            };
            (0..count).map(plane).collect()
        };
        let planes = (0..corners).map(|_| corner(input)).collect::<Wire<_>>()?;
        Ok(ClosedFace {
            face: SharedFace3 {
                key,
                left: left as u32,
                right: Some(right as u32),
                right_wrapped_image: image,
                area,
                normal,
                centroid_offset,
                plane_distance,
                polygon,
                detail: Some(SharedFace3::details(covariance, local_fan)),
            },
            right_translation,
            support: FaceSupport3 { planes },
        })
    }
}

fn write_closed(out: &mut Encoder, closed: &ClosedFace) -> Wire<()> {
    let face = &closed.face;
    out.usize(face.left as usize);
    out.usize(face.right.ok_or("shared face without neighbour")? as usize);
    write_image(out, face.right_wrapped_image);
    out.floats(&closed.right_translation);
    out.float(face.area);
    out.floats(&face.normal);
    out.floats(&face.centroid_offset);
    out.float(face.plane_distance);
    write_tensor(out, &text(face.covariance())?);
    out.usize(face.polygon.len());
    for corner in &face.polygon {
        out.floats(corner);
    }
    out.boolean(face.local_fan().is_some());
    if let Some(fan) = face.local_fan() {
        for corner in &fan.offsets {
            out.floats(corner);
        }
        out.floats(&fan.centroid);
        for &area in &fan.triangle_areas {
            out.float(area);
        }
    }
    out.usize(closed.support.planes.len());
    for corner in &closed.support.planes {
        out.usize(corner.len());
        for plane in corner {
            out.i32(plane.neighbour as i32);
            write_image(out, plane.image);
        }
    }
    Ok(())
}

/// Clip and close all cells of `work` together. Call on the communicating
/// thread of every process with the same sites. `None` if a process met an
/// error. A build alone then reports it.
pub(super) fn build(work: &OwnerClipping<'_>, peers: &dyn Peers) -> Wire<Option<Parts>> {
    let (rank, size) = (peers.rank(), peers.size());
    let shared = Build {
        work,
        ranges: ranges(size, work.generators.len()),
        rank,
    };
    let failed = |message: &Vec<f64>| message.first() == Some(&FAILED);
    let (assembly, out) = match timed(Some(peers), "clip", || shared.clip()) {
        Ok((assembly, sides)) => {
            let message = |(r, sides): (usize, Vec<Vec<u8>>)| {
                if r == rank { Vec::new() } else { pack(&sides) }
            };
            let out = sides.into_iter().enumerate().map(message).collect();
            (Some(assembly), out)
        }
        Err(_) => {
            let message = |r| if r == rank { Vec::new() } else { vec![FAILED] };
            (None, (0..size).map(message).collect())
        }
    };
    let sides = timed(Some(peers), "cell messages", || {
        peers::exchange_sized(peers, out)
    })?;
    let Some(assembly) = assembly.filter(|_| !sides.iter().any(failed)) else {
        return Ok(None);
    };
    let own = timed(Some(peers), "cell joining", || {
        let own = shared.close(assembly, &sides)?;
        shared.publish(&own).map(|message| (own, message))
    });
    let (own, message) = match own {
        Ok((own, message)) => (Some(own), message),
        Err(_) => (None, vec![FAILED]),
    };
    let messages = timed(Some(peers), "cell messages", || {
        peers::share(peers, message)
    })?;
    let Some(own) = own.filter(|_| !messages.iter().any(failed)) else {
        return Ok(None);
    };
    timed(Some(peers), "cell joining", || {
        let mut own = Some(own);
        let mut all = Parts::default();
        for (r, message) in messages.iter().enumerate() {
            let part = if r == rank { own.take() } else { None };
            let part = part.map_or_else(|| shared.receive(r, message), Ok)?;
            all.0.extend(part.0);
            all.1.extend(part.1);
            merge(&mut all.2, &part.2);
        }
        let one_tile = work.generators.len() <= TILE;
        let within = !one_tile || all.2.predicate_operations <= clip::MAX_PREDICATES;
        Ok(within.then_some(all))
    })
}

fn merge(all: &mut GeometryQuality3, part: &GeometryQuality3) {
    for (a, b) in [
        (&mut all.maximum_normal_closure, part.maximum_normal_closure),
        (&mut all.maximum_affine_closure, part.maximum_affine_closure),
        (
            &mut all.maximum_centroid_closure,
            part.maximum_centroid_closure,
        ),
    ] {
        *a = a.max(b);
    }
    all.certified_contact_planes += part.certified_contact_planes;
    all.clipping_planes += part.clipping_planes;
    all.predicate_operations += part.predicate_operations;
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn ranges_cover_all_cells_in_whole_tiles() {
        for (size, count) in [(1, 100), (3, 100), (3, 5000), (8, 4096), (5, 262_144)] {
            let ranges = ranges(size, count);
            assert_eq!(ranges.len(), size);
            assert!(ranges[0].start == 0 && ranges[size - 1].end == count);
            assert!(ranges.windows(2).all(|r| r[0].end == r[1].start));
            assert!(
                ranges
                    .iter()
                    .all(|r| count <= TILE || r.start % TILE == 0 || r.start == count)
            );
        }
    }

    #[test]
    fn exact_numbers_survive_a_message() {
        let third = D::from_f64(1. / 3.);
        let mut value = D::from_f64(-1e-300);
        for _ in 0..6 {
            value = value.mul(&third).unwrap().add(&third).unwrap();
        }
        for value in [D::zero(), D::one(), third, value.neg(), value] {
            let mut out = Encoder::new();
            write_exact(&mut out, &value);
            let bytes = out.finish();
            let found = read_exact(&mut Decoder::new(&bytes)).unwrap();
            assert_eq!(found.components(), value.components());
        }
    }

    fn contents(s: &SupportedGeometry3) -> (String, String) {
        let g = s.geometry();
        let faces = format!("{:?} {:?} {:?}", g.cells(), g.faces(), g.quality());
        (faces, format!("{:?}", s.support))
    }

    #[test]
    fn peers_build_the_geometry_of_one_process() {
        let (domain, sites) = super::super::tests::displaced(8);
        let alone = HalfSpaceOracle3::build_supported_indexed_periodic(domain, &sites).unwrap();
        for size in [2, 3] {
            for found in mhd_parallel::peers::local::run(size, |rank| {
                crate::parallel::with_threads(1 + rank % 2, || {
                    let peers = peers::current().unwrap();
                    HalfSpaceOracle3::build_supported_indexed_periodic_with(
                        domain,
                        &sites,
                        Some(&*peers),
                    )
                })
                .unwrap()
                .unwrap()
            }) {
                assert!(contents(&found) == contents(&alone));
            }
        }
    }

    #[test]
    fn all_peers_report_the_error_of_a_build_alone() {
        let (domain, mut sites) = super::super::tests::displaced(8);
        sites[300].position = sites[301].position;
        let build = |peers: Option<&dyn Peers>| {
            HalfSpaceOracle3::build_supported_indexed_periodic_with(domain, &sites, peers)
                .map(|_| ())
                .unwrap_err()
        };
        let alone = build(None);
        for found in mhd_parallel::peers::local::run(3, |_| build(peers::current().as_deref())) {
            assert_eq!(found, alone);
        }
    }
}
