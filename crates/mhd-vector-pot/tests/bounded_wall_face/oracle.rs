//! Literal geometry, exact contact and budget checks isolated from trial decisions.
use super::binding::{View, digest, hex};
use super::trial::{Balance, EMPTY, Entry, Pair, Proposal};
use mhd_core::{
    IdealGas, cross,
    wall::{Branch, Flux, Ledger},
};
use moving_mesh::three_d::FaceKey3;
use std::collections::BTreeSet;

const INPUT: &[u8] =
    include_bytes!("../../../../benchmarks/galaxy/bounded-mhd/wall-face/input.json");

// The only accepted input is this exact frozen byte sequence. No arbitrary JSON
// is parsed by the test. The case actions and dyadics below transcribe the packet.
pub fn pins() -> [u8; 32] {
    for (bytes, hash) in [
        (
            INPUT,
            "06af731b101c1f5f2b5ba3ff7694c49c4721e8cd992f7eb03d9e0d7865a2ad7c",
        ),
        (
            include_bytes!("../../../../benchmarks/galaxy/bounded-mhd/wall-face/cases.json"),
            "8939fb706e922b79a37d5620c3177b669cbadcc99c0991b4a2dd280b01bc9c8e",
        ),
        (
            include_bytes!("../../../../benchmarks/galaxy/bounded-mhd/wall-face/oracle.json"),
            "1f0798334101a2ae5b8cc8f96c58b8535c899c547b3e05af33945704c8e04ac9",
        ),
        (
            include_bytes!("../../../../docs/galaxy/fixtures/geometry3_analytic_v1.json"),
            "69fd92fc2009df207d076441527161825eb50ae911a2ec2a8e398d687306f288",
        ),
    ] {
        assert_eq!(hex(&digest(bytes)), hash);
    }
    digest(INPUT)
}

pub fn geometry(v: &View<'_>) {
    let c = v.geometry.cell(v.trusted.cell).unwrap();
    let close = |a: f64, b: f64, s: f64| assert!((a - b).abs() <= 1e-10 * s);
    close(c.volume, 24., 24.);
    let moments = c.central_second_moment().unwrap();
    for a in 0..3 {
        close(v.centroid[a], [0., -0.5, -1.][a], 4.);
        for (b, &moment) in moments[a].iter().enumerate() {
            close(moment, if a == b { [8., 18., 32.][a] } else { 0. }, 384.);
        }
    }
    let domain = v.geometry.domain();
    for f in v.geometry.oriented_faces(v.trusted.cell).unwrap() {
        let FaceKey3::Boundary { patch, .. } = f.shared.key else {
            panic!("interior")
        };
        let axis = usize::from(patch.0 / 2);
        let side = f64::from(patch.0 % 2);
        let area = [12., 8., 6.][axis];
        close(f.shared.area, area, area);
        for a in 0..3 {
            close(
                f.outward_normal()[a],
                if a == axis { 2. * side - 1. } else { 0. },
                1.,
            );
            let s = if a == axis { side } else { 0.5 };
            close(
                c.generator.position[a] + f.centroid_offset()[a],
                domain.anchor[a] + s * domain.width[a],
                4.,
            );
        }
    }
    let face = v.geometry.face(v.trusted.face).unwrap();
    assert_eq!(face.centroid_offset, [-1.25, 0.5, -1.]);
    assert_eq!(face.plane_distance, 1.25);
    assert_eq!(v.trusted.q.face, [-1., -0.5, -1.]);
    assert_eq!(v.trusted.q.area, 12.);
    assert_eq!(v.normal, [-1., 0., 0.]);
}

fn pair(x: f64) -> Pair {
    [x, -x].map(|u| Ledger {
        impulse: [u, 0., 0.],
        torque: [0., -u, u / 2.],
        work: 2. * u,
    })
}

pub fn opening(v: &View<'_>) -> Balance {
    let q = v.trusted.q;
    let u = IdealGas::new(q.gamma).unwrap().conservative(q.gas).unwrap();
    assert_eq!(u, [1., 2., -0.75, 1., 4.4375]);
    let volume = v.geometry.cell(v.trusted.cell).unwrap().volume;
    let cell = [24., 48., -18., 24., 106.5];
    for (density, integral) in u.into_iter().zip(cell) {
        assert!((density * volume - integral).abs() <= 1e-10 * integral.abs());
    }
    let id = (v.trusted.key, [v.geometry.epoch().value(), 7, 12], 0);
    let seed = pair(0.125);
    let mut patches = [[EMPTY; 2]; 6];
    patches[0] = seed;
    let tracers = v.trusted.fractions.map(|x| x * cell[0]);
    assert_eq!(tracers, [6., 0.375]);
    Balance {
        cell,
        tracers,
        journal: vec![Entry {
            id,
            pair: seed,
            provenance: v.input,
            receipt: vec![],
        }],
        patches,
        global: seed,
        applied: BTreeSet::from([id]),
    }
}

pub fn exchange(p: &Proposal) {
    let x = p.exchange;
    assert_eq!(x.branch, Branch::Contact);
    assert!(x.probe.is_none());
    assert_eq!(x.traction, 37. / 32.);
    assert_eq!(x.waves, [0.; 2]);
    assert_eq!(x.root.point, 1.);
    assert_eq!(x.root.bracket, [1.; 2]);
    assert_eq!(
        (
            x.root.expansions,
            x.root.bisections,
            x.root.velocity_error_bound
        ),
        (0, 0, 0.)
    );
    let [lo, hi] = x.root.pressure;
    assert!(1. <= lo && lo <= x.traction && x.traction <= hi && hi < 2.);
    let gap = u128::from(hi.to_bits() - lo.to_bits());
    assert!(32_000_000_000_000 * gap <= 37u128 << 52);
    assert!(1. < x.cfl && x.cfl < 2.);
    let m = u128::from(x.cfl.to_bits() - 1f64.to_bits()) + (1u128 << 52);
    let target = 95u128 << 104;
    assert!(48 * (m - 1).pow(2) < target && target <= 48 * m.pow(2));
    assert_eq!([x.star.density, x.star.pressure], [1.; 2]);
    assert_eq!(x.star.velocity, [0., 0.25, 0.5]);
    assert_eq!(x.star.magnetic, [0., 0.5, 0.25]);
    let flux = Flux {
        mass: 0.,
        momentum: [-37. / 32., 0., 0.],
        energy: 0.,
        cold: 0.,
        metal: 0.,
        induction: [0.; 3],
    };
    assert_eq!(x.wall_flux, flux);
    assert_eq!(
        x.lab_flux,
        Flux {
            energy: -37. / 16.,
            ..flux
        }
    );
    assert_eq!(cross(x.star.velocity, x.star.magnetic), [-3. / 16., 0., 0.]);
    assert_eq!(x.normal_emf, 3. / 16.);
    assert_eq!(x.emf, [-11. / 16., -0.5, 1.]);
    assert_eq!(x.incident.dt_weight, 1. / 32.);
    assert_eq!(p.outward, [0., -111. / 256., 0., 0., -111. / 128.]);
    assert_eq!(p.tracer_flux, [0.; 2]);
    assert_eq!(p.entry.pair, pair(111. / 256.));
    assert!(
        p.representation
            .into_iter()
            .all(|u| u.abs() <= 1e-12 * 111. / 256.)
    );
}

pub fn balance(b: &Balance, v: &View<'_>, published: bool) {
    let first = &b.journal[0];
    assert_eq!(first.id, (v.trusted.key, [v.owner.epochs[0], 7, 12], 0));
    assert_eq!(first.pair, pair(0.125));
    assert_eq!(first.provenance, v.input);
    assert!(first.receipt.is_empty());
    assert_eq!(b.tracers, [6., 0.375]);
    let mut ids = BTreeSet::from([first.id]);
    if published {
        assert_eq!(b.cell, [24., 48.43359375, -18., 24., 107.3671875]);
        let id = (v.trusted.key, v.owner.epochs, 0);
        ids.insert(id);
        assert_eq!(b.journal[1].id, id);
        assert_eq!(b.journal[1].pair, pair(111. / 256.));
        assert_eq!(b.journal[1].provenance, v.trusted.seal);
        assert!(!b.journal[1].receipt.is_empty());
    } else {
        assert_eq!(b.cell, [24., 48., -18., 24., 106.5]);
    }
    assert_eq!(b.journal.len(), ids.len());
    assert_eq!(b.applied, ids);
    assert_eq!(b.global, pair(if published { 143. / 256. } else { 0.125 }));
    assert_eq!(b.patches[0], b.global);
    assert_eq!(b.patches[1..], [[EMPTY; 2]; 5]);
}
