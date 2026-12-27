//! A bound request for one real outward incidence. No reconstructed B or ghost owner.
use mhd_core::{
    Primitive, Vec3,
    wall::{Incident, Limits, Owner, Patch},
};
use moving_mesh::three_d::{
    Boundary3, BoundaryPatch3, CellRef3, FaceKey3, FaceRef3, GeometryError3, Image3,
    ValidatedGeometry3, operator_mesh::CellId,
};
use sha2::{Digest, Sha256};

pub type Hash = [u8; 32];

pub fn hex(bytes: &[u8]) -> String {
    use std::fmt::Write;
    let mut out = String::with_capacity(2 * bytes.len());
    for x in bytes {
        write!(out, "{x:02x}").unwrap();
    }
    out
}

pub fn digest(bytes: &[u8]) -> Hash {
    Sha256::digest(bytes).into()
}

pub fn witness(label: &str, bytes: &[u8]) {
    println!("WITNESS {label} {} {}", hex(&digest(bytes)), hex(bytes));
}

pub fn floats(out: &mut Vec<u8>, values: impl IntoIterator<Item = f64>) {
    out.extend(values.into_iter().flat_map(f64::to_le_bytes));
}

pub fn packed(cell: CellId) -> u128 {
    let identity = cell.entity();
    (u128::from(identity.namespace()) << 64) | u128::from(identity.counter())
}

pub fn key_bytes(out: &mut Vec<u8>, key: FaceKey3) {
    let FaceKey3::Boundary { cell, patch } = key else {
        unreachable!("only boundary keys enter the journal")
    };
    out.extend(packed(cell).to_le_bytes());
    out.push(patch.0);
}

#[derive(Clone, Copy)]
pub struct Request {
    pub cell: CellRef3,
    pub face: FaceRef3,
    pub key: FaceKey3,
    pub q: Incident,
    pub fractions: [f64; 2],
    pub dt: f64,
    pub weight: f64,
    pub slot: u64,
    pub limits: Limits,
    pub seal: Hash,
}

pub struct View<'a> {
    pub geometry: &'a ValidatedGeometry3,
    pub owner: Owner,
    pub trusted: Request,
    pub centroid: Vec3,
    pub input: Hash,
    pub normal: Vec3,
    offset: Vec3,
}

impl<'a> View<'a> {
    pub fn bind(geometry: &'a ValidatedGeometry3, cell: CellId, input: Hash) -> Self {
        assert_eq!(geometry.domain().boundary, Boundary3::Bounded);
        assert_eq!(geometry.cells().len(), 1);
        assert_eq!(geometry.faces().len(), 6);
        let c = geometry.cell_by_id(cell).unwrap();
        let data = geometry.cell(c).unwrap();
        assert_eq!(data.generator.id, cell);
        let mut present = [false; 6];
        let mut selected = None;
        for face in geometry.oriented_faces(c).unwrap() {
            let f = geometry.face(face.handle).unwrap();
            let FaceKey3::Boundary {
                cell: actual,
                patch,
            } = f.key
            else {
                panic!("interior")
            };
            assert_eq!(actual, cell);
            assert!(std::ptr::eq(face.shared, f));
            assert_eq!(face.handle.index(), face.incidence.face);
            assert_eq!(face.incidence.sign, 1);
            assert_eq!(face.incidence.neighbour, None);
            assert_eq!(face.incidence.chart_translation, [0.; 3]);
            assert_eq!(f.left, c.index());
            assert_eq!(f.right, None);
            assert_eq!(f.right_wrapped_image, Image3::ZERO);
            let flag = &mut present[usize::from(patch.0)];
            assert!(!*flag);
            *flag = true;
            if patch == BoundaryPatch3(0) {
                selected = Some(face);
            }
        }
        assert_eq!(present, [true; 6]);
        let face = selected.unwrap();
        let owner = Owner {
            cell_id: packed(data.generator.id),
            epochs: [geometry.epoch().value(), 8, 13],
            patch: Patch::Xm,
        };
        let normal = face.outward_normal();
        assert_eq!(normal, owner.patch.outward());
        let offset = face.centroid_offset();
        let absolute = |shift: Vec3| std::array::from_fn(|i| data.generator.position[i] + shift[i]);
        let dt = 0.0625;
        let weight = 0.5;
        let q = Incident {
            owner,
            gas: Primitive {
                density: 1.,
                pressure: 1.,
                velocity: [2., -0.75, 1.],
                magnetic: [0., 0.5, 0.25],
            },
            gamma: f64::from_bits(0x3ffa_aaaa_aaaa_aaab),
            mu0: 1.,
            wall: [2., -1., 0.5],
            face: absolute(offset),
            origin: [0.; 3],
            area: face.shared.area,
            time: 0.,
            dt_weight: dt * weight,
        };
        let trusted = Request {
            cell: c,
            face: face.handle,
            key: face.shared.key,
            q,
            fractions: [0.25, 0.015625],
            dt,
            weight,
            slot: 0,
            limits: Limits {
                expansions: 128,
                bisections: 256,
            },
            seal: [0; 32],
        };
        let mut view = Self {
            geometry,
            owner,
            trusted,
            centroid: absolute(data.centroid_offset),
            input,
            normal,
            offset,
        };
        view.trusted.seal = digest(&view.preimage(trusted).unwrap());
        view
    }

    pub fn preimage(&self, req: Request) -> Result<Vec<u8>, GeometryError3> {
        let c = self.geometry.cell(req.cell)?;
        let f = self.geometry.face(req.face)?;
        let mut b = b"wall-face-v1\0".to_vec();
        b.extend(self.input);
        let domain = self.geometry.domain();
        floats(&mut b, domain.anchor);
        floats(&mut b, domain.width);
        b.extend(packed(c.generator.id).to_le_bytes());
        floats(&mut b, c.generator.position);
        b.extend(c.generator.winding.0.into_iter().flat_map(i64::to_le_bytes));
        b.extend(req.cell.epoch().value().to_le_bytes());
        b.extend(req.cell.index().to_le_bytes());
        b.extend(req.face.epoch().value().to_le_bytes());
        b.extend(req.face.index().to_le_bytes());
        floats(&mut b, [c.volume]);
        floats(&mut b, c.centroid_offset);
        key_bytes(&mut b, req.key);
        floats(&mut b, self.normal);
        floats(&mut b, self.offset);
        floats(&mut b, [f.plane_distance, f.area]);
        let q = req.q;
        b.extend(q.owner.cell_id.to_le_bytes());
        b.extend(q.owner.epochs.into_iter().flat_map(u64::to_le_bytes));
        b.push(q.owner.patch as u8);
        floats(&mut b, [q.gas.density, q.gas.pressure]);
        floats(&mut b, q.gas.velocity);
        floats(&mut b, q.gas.magnetic);
        floats(&mut b, [q.gamma, q.mu0]);
        for v in [q.wall, q.face, q.origin] {
            floats(&mut b, v);
        }
        floats(&mut b, [q.area, q.time, q.dt_weight]);
        floats(&mut b, req.fractions);
        floats(&mut b, [req.dt, req.weight]);
        b.extend(req.slot.to_le_bytes());
        b.extend(req.limits.expansions.to_le_bytes());
        b.extend(req.limits.bisections.to_le_bytes());
        assert_eq!(b.len(), 555);
        Ok(b)
    }
}
