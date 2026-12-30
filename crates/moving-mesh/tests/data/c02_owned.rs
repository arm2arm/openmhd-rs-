//! One-rank oracle file and separate distributed readers for the initial
//! #553 catalogue. No reference geometry is loaded on a distributed rank.
use mhd_io::{Encoder, digest};
use mhd_parallel::peers::{self, Peers};
use moving_mesh::three_d::*;
use std::io::{Read, Seek, SeekFrom, Write};
use std::ops::Range;
use std::sync::Arc;

pub const COUNT: usize = 16 * 16 * 16;
const BOX: Domain3 = Domain3 {
    anchor: [0.; 3],
    width: [1.; 3],
    boundary: Boundary3::Periodic,
};

/// See moving-wave-ladder::displaced for the exact scaling and sticky bit.
pub fn sites(range: Range<usize>) -> Vec<Generator3> {
    use galaxy_types::{CellId, EntityId};
    use sha2::{Digest, Sha256};
    let n = 16usize;
    range
        .map(|ordinal| {
            let index = [ordinal / n / n, ordinal / n % n, ordinal % n];
            let [i, j, k] = index;
            let position = std::array::from_fn(|axis| {
                let key = format!("openmhd-m2a-jitter-sha256-v1/20261122/{n}/{i}/{j}/{k}/{axis}");
                let digest = Sha256::digest(key.as_bytes());
                let word = u64::from_be_bytes(digest[..8].try_into().unwrap());
                let scaled = ((20 * index[axis] as u128 + 7) << 63) + 3 * u128::from(word);
                let sticky = u128::from((scaled << 48) % 5 != 0);
                (((scaled << 48) / 5) | sticky) as f64 * 2_f64.powi(-113) / n as f64
            });
            Generator3 {
                id: CellId::new(EntityId::new(73, ordinal as u64)),
                position,
                winding: Image3::ZERO,
            }
        })
        .collect()
}

fn metric(c: &CellGeometry3) -> [u8; 32] {
    let mut w = Encoder::new();
    w.u64(c.generator.id.entity().namespace());
    w.u64(c.generator.id.entity().counter());
    w.floats(&c.generator.position);
    for k in c.generator.winding.0 {
        w.u64(k as u64);
    }
    w.float(c.volume);
    w.floats(&c.centroid_offset);
    for row in c.central_second_moment().unwrap() {
        w.floats(&row);
    }
    w.float(c.surface_area);
    w.float(c.bounding_radius);
    w.float(c.minimum_generator_face_distance);
    digest(&[&w.finish()])
}

/// All incidence and vertex references are translated to permanent IDs
/// before hashing. The fixture has one namespace. Include both face images.
fn fan<'a>(
    c: &CellGeometry3,
    cells: &[CellGeometry3],
    faces: &[SharedFace3],
    support: impl Fn(usize) -> &'a [Vec<VertexPlane3>],
) -> [u8; 32] {
    let id = |i: u32| cells[i as usize].generator.id.entity().counter();
    let mut w = Encoder::new();
    w.bytes(&metric(c));
    for inc in &c.incidences {
        let j = inc.face as usize;
        let f = &faces[j];
        let FaceKey3::Interior { lo, hi, hi_image } = f.key else {
            unreachable!("periodic geometry")
        };
        w.u64(lo.entity().counter());
        w.u64(hi.entity().counter());
        for v in hi_image.0 {
            w.u64(v as u64);
        }
        let (other, image) = inc.neighbour.unwrap();
        w.u64(other.entity().counter());
        for v in image.0 {
            w.u64(v as u64)
        }
        w.i32(inc.sign.into());
        w.floats(&inc.chart_translation);
        w.u64(id(f.left));
        w.u64(id(f.right.unwrap()));
        for v in f.right_wrapped_image.0 {
            w.u64(v as u64)
        }
        w.float(f.area);
        w.floats(&f.normal);
        w.floats(&f.centroid_offset);
        w.float(f.plane_distance);
        for row in f.covariance().unwrap() {
            w.floats(&row)
        }
        w.usize(f.polygon.len());
        let planes = support(j);
        assert_eq!(planes.len(), f.polygon.len());
        for (x, ps) in f.polygon.iter().zip(planes) {
            w.floats(x);
            w.usize(ps.len());
            for p in ps {
                w.u64(id(p.neighbour));
                for k in p.image.0 {
                    w.u64(k as u64)
                }
            }
        }
    }
    digest(&[&w.finish()])
}

pub fn reference(w: &mut impl Write) -> Result<(), Box<dyn std::error::Error>> {
    let full = HalfSpaceOracle3::build_supported_indexed_periodic(BOX, &sites(0..COUNT))?;
    let g = full.geometry();
    for c in g.cells() {
        w.write_all(&metric(c))?;
        w.write_all(&fan(c, g.cells(), g.faces(), |j| {
            full.vertex_supports(g.face_ref(j).unwrap()).unwrap()
        }))?;
    }
    w.flush()?;
    println!(
        "REFERENCE owned={} produced_faces={}",
        g.cells().len(),
        g.faces().len()
    );
    Ok(())
}

pub fn verify(
    peers: Arc<dyn Peers>,
    file: &mut (impl Read + Seek),
) -> Result<OwnedGeometry3, Box<dyn std::error::Error>> {
    let (rank, size) = (peers.rank(), peers.size());
    let own = peers::range(rank, size, COUNT);
    let mesh = OwnedGeometry3::build(BOX, 1, &sites(own.clone()), peers)?;
    let stats = mesh.stats();
    if stats.peak_sites >= COUNT
        || stats.peak_measures >= COUNT
        || stats.fallbacks != 0
        || stats.owned != own.len()
        || file.seek(SeekFrom::End(0))? != COUNT as u64 * 64
    {
        return Err("wrong storage, layout or control length".into());
    }
    for (i, c) in mesh.cells().iter().enumerate() {
        let j = c.generator.id.entity().counter() as usize;
        let owner = mesh.owners()[i];
        let mut bytes = [0; 64];
        file.seek(SeekFrom::Start(j as u64 * 64))?;
        file.read_exact(&mut bytes)?;
        if !peers::range(owner, size, COUNT).contains(&j)
            || metric(c) != bytes[..32]
            || (rank == owner
                && fan(c, mesh.cells(), mesh.faces(), |k| {
                    mesh.vertex_supports(k).unwrap()
                }) != bytes[32..])
        {
            return Err(format!("C02 geometry mismatch for cell {j} on rank {rank}").into());
        }
    }
    Ok(mesh)
}
