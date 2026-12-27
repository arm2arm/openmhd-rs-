//! Frozen one-face B-WALL trial. This neither advances a cell nor installs a wall field.
mod binding;
mod oracle;
mod trial;

use binding::{Request, View, hex, witness};
use mhd_core::wall::{Error, Patch};
use moving_mesh::three_d::{
    Boundary3, BoundaryPatch3, Domain3, FaceKey3, Generator3, GeometryError3, HalfSpaceOracle3,
    Image3, ValidatedGeometry3, operator_mesh::CellId,
};
use trial::{
    Counts,
    Failure::{self, Geometry, Trial, Wall},
    Scratch,
};

fn cell() -> CellId {
    CellId::new("00000000000000060000000000000001".parse().unwrap())
}

fn geometry() -> ValidatedGeometry3 {
    let domain = Domain3 {
        anchor: [-1., -2., -3.],
        width: [2., 3., 4.],
        boundary: Boundary3::Bounded,
    };
    let generator = Generator3 {
        id: cell(),
        position: [0.25, -1., 0.],
        winding: Image3::ZERO,
    };
    HalfSpaceOracle3::build(domain, &[generator]).unwrap()
}

#[derive(Clone, Copy)]
enum Action {
    Stage,
    Publish,
    Begin,
    FlipWork,
}
use Action::*;

fn exercise(
    edit: impl FnOnce(&mut Request, &View<'_>),
    actions: &[Action],
    expected: Result<(), Failure>,
    counts: [usize; 3],
) {
    let input = oracle::pins();
    let (old, current) = (geometry(), geometry());
    let previous = View::bind(&old, cell(), input);
    let view = View::bind(&current, cell(), input);
    assert_ne!(old.epoch(), current.epoch());
    oracle::geometry(&previous);
    oracle::geometry(&view);
    let mut committed = oracle::opening(&view);
    oracle::balance(&committed, &view, false);
    let mut saved = committed.bytes(&view);
    witness("opening", &saved);
    witness("trusted", &view.preimage(view.trusted).unwrap());
    let mut req = view.trusted;
    edit(&mut req, &previous);
    println!("CARRIED {}", hex(&req.seal));
    // Save even the stale handle, which the current geometry must refuse to resolve.
    println!(
        "HANDLES {} {} {} {}",
        req.cell.epoch().value(),
        req.cell.index(),
        req.face.epoch().value(),
        req.face.index()
    );
    if let Ok(bytes) = view.preimage(req) {
        witness("offered", &bytes);
    }
    let mut observed = Counts::default();
    let mut scratch = Some(Scratch::begin(&committed));
    let mut outcome = Ok(());
    for action in actions {
        let before = committed.bytes(&view);
        assert_eq!(before, saved);
        witness("before", &before);
        outcome = match action {
            Stage => {
                let s = scratch.as_mut().unwrap();
                let result = s.stage(&view, req, &mut observed);
                if result.is_ok() {
                    oracle::exchange(s.proposed.as_ref().unwrap());
                    oracle::balance(&s.balance, &view, true);
                }
                result
            }
            Publish => {
                let result = scratch
                    .take()
                    .unwrap()
                    .publish(&view, &mut committed, &mut observed);
                if result.is_ok() {
                    saved = committed.bytes(&view);
                    assert_ne!(saved, before);
                }
                result
            }
            Begin => {
                assert!(scratch.is_none());
                scratch = Some(Scratch::begin(&committed));
                Ok(())
            }
            FlipWork => {
                let s = scratch.as_mut().unwrap();
                let last = s.balance.journal.last_mut().unwrap();
                assert_eq!(last.pair[1].work, -0.8671875);
                last.pair[1].work = 0.8671875;
                witness("altered", &s.balance.bytes(&view));
                Ok(())
            }
        };
        let after = committed.bytes(&view);
        witness("after", &after);
        assert_eq!(after, saved);
        if outcome.is_err() {
            break;
        }
    }
    let actual = [observed.solves, observed.stages, observed.publishes];
    println!("OUTCOME {outcome:?} COUNTS {actual:?}");
    assert_eq!(outcome, expected);
    assert_eq!(actual, counts);
    oracle::balance(&committed, &view, counts[2] == 1);
    witness("final", &committed.bytes(&view));
}

#[test]
fn contact_xm() {
    exercise(|_, _| {}, &[Stage, Publish], Ok(()), [1, 1, 1]);
}

macro_rules! refuse {
    ($name:ident,$edit:expr,$error:expr,$solves:literal) => {
        #[test]
        fn $name() {
            exercise($edit, &[Stage], Err($error), [$solves, 0, 0]);
        }
    };
}

refuse!(
    old_handle,
    |r, v| r.face = v.trusted.face,
    Geometry(GeometryError3::EpochMismatch),
    0
);
refuse!(
    key_cell,
    |r, _| r.key = FaceKey3::Boundary {
        cell: CellId::new("00000000000000070000000000000001".parse().unwrap()),
        patch: BoundaryPatch3(0)
    },
    Trial("key"),
    0
);
refuse!(
    key_patch,
    |r, _| r.key = FaceKey3::Boundary {
        cell: cell(),
        patch: BoundaryPatch3(1)
    },
    Trial("key"),
    0
);
refuse!(
    owner_cell,
    |r, _| r.q.owner.cell_id = (7u128 << 64) | 1,
    Wall(Error::CellMismatch),
    1
);
refuse!(
    owner_patch,
    |r, _| r.q.owner.patch = Patch::Xp,
    Wall(Error::PatchMismatch),
    1
);
refuse!(
    old_geometry,
    |r, v| r.q.owner.epochs[0] = v.geometry.epoch().value(),
    Wall(Error::GeometryEpochMismatch),
    1
);
refuse!(
    old_state,
    |r, _| r.q.owner.epochs[1] = 7,
    Wall(Error::StateEpochMismatch),
    1
);
refuse!(
    old_time,
    |r, _| r.q.owner.epochs[2] = 12,
    Wall(Error::TimeEpochMismatch),
    1
);
refuse!(
    offset_as_point,
    |r, _| r.q.face = [-1.25, 0.5, -1.],
    Trial("geometry"),
    0
);
refuse!(
    stale_field,
    |r, _| r.q.gas.magnetic[1] = -0.5,
    Trial("incident"),
    0
);
refuse!(
    stale_tracer,
    |r, _| r.fractions[1] = 0.03125,
    Trial("incident"),
    0
);
refuse!(
    same_product,
    |r, _| {
        r.dt = 0.03125;
        r.weight = 1.;
    },
    Trial("quadrature"),
    0
);
refuse!(bad_digest, |r, _| r.seal[0] ^= 1, Trial("digest"), 0);

#[test]
fn duplicate_staged() {
    exercise(
        |_, _| {},
        &[Stage, Stage],
        Err(Trial("duplicate")),
        [1, 1, 0],
    );
}

#[test]
fn duplicate_published() {
    exercise(
        |_, _| {},
        &[Stage, Publish, Begin, Stage],
        Err(Trial("duplicate")),
        [1, 1, 1],
    );
}

#[test]
fn late_work() {
    exercise(
        |_, _| {},
        &[Stage, FlipWork, Publish],
        Err(Trial("support_work")),
        [1, 1, 0],
    );
}
