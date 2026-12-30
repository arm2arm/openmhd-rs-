//! Record the actual packets on each side before any per-cell summation.
use super::{Gas, faces};
use crate::{
    gas::{Motion, Primitive, TRACERS},
    magnetic::carried::Carried,
    voronoi::Domain,
};
use mhd_parallel::peers::local;
use std::{
    cell::RefCell,
    collections::BTreeMap,
    f64::consts::TAU,
    sync::atomic::{AtomicUsize, Ordering},
};

type Key = (usize, usize, [u64; 3], usize);
type Legs = BTreeMap<(Key, bool), Vec<u64>>;

thread_local! {
    static AUDIT: RefCell<Option<Legs>> = const { RefCell::new(None) };
}

pub(super) fn record<const N: usize>(gas: &Gas, packets: &[[f64; N]]) {
    AUDIT.with_borrow_mut(|slot| {
        let Some(legs) = slot else { return };
        assert_eq!(packets.len(), gas.mesh.faces.len());
        for (face, row) in gas.mesh.faces.iter().zip(packets) {
            let (left, right) = (face.left as usize, face.right as usize);
            let key = (
                gas.name(left),
                gas.name(right),
                face.offset.map(f64::to_bits),
                N,
            );
            // The first three entries of a stress packet are B, not fluxes.
            // Stress is per area. Seepage and energy include area already.
            let flux: Vec<_> = match N {
                9 => row[3..6]
                    .iter()
                    .map(|x| x * face.area)
                    .chain(row[6..].iter().copied())
                    .collect(),
                1 => row.to_vec(),
                _ => panic!("unrecognised face packet"),
            };
            for (cell, minus) in [(left, true), (right, false)] {
                if gas.own().contains(&cell) {
                    let signed = flux
                        .iter()
                        .map(|&x| if minus { -x } else { x }.to_bits())
                        .collect();
                    assert!(legs.insert((key, minus), signed).is_none());
                }
            }
        }
    });
}

fn capture(mut gas: Gas) -> Legs {
    // Exercise the dispatcher independently of the face physics. A call
    // on a non-owner, a repeated call or a missing call must be visible.
    let calls: Vec<_> = gas.mesh.faces.iter().map(|_| AtomicUsize::new(0)).collect();
    let returned = faces(&gas, |k| {
        calls[k].fetch_add(1, Ordering::Relaxed);
        [gas.name(gas.mesh.faces[k].left as usize) as f64]
    });
    for ((face, count), out) in gas.mesh.faces.iter().zip(calls).zip(returned) {
        let left = face.left as usize;
        assert_eq!(count.into_inner(), usize::from(gas.own().contains(&left)));
        assert_eq!(out, [gas.name(left) as f64]);
    }
    let mut field = Carried::new(&gas, |[x, y, z]| {
        [
            0.001 * (TAU * z).cos(),
            0.002 * (TAU * x).sin(),
            0.003 * (TAU * y).cos(),
        ]
    })
    .with_mean(&gas, [0., 0., 0.001])
    .unwrap()
    .damped(&gas)
    .unwrap();
    let fits = field.fits(&gas).unwrap();
    AUDIT.set(Some(BTreeMap::new()));
    let pushes = field.pushes(&gas, &fits);
    let time = 0.0001;
    let work = field.push(&mut gas, &pushes.forces, time);
    let sites: Vec<_> = gas.cells.iter().map(|q| q.velocity()).collect();
    let change = field.exchange(&gas, (&fits, &pushes), None, (&sites, &[]), &work, time);
    assert!(change.iter().any(|&v| v != 0.));
    AUDIT.take().unwrap()
}

#[test]
fn shared_stress_seepage_and_energy_are_one_pair_per_face() {
    let sites = (0..4096)
        .map(|i| [i % 16, i / 16 % 16, i / 256].map(|j| (j as f64 + 0.25) / 16.))
        .collect();
    let gas = Gas::new(
        Domain::cube(1., true),
        5. / 3.,
        Motion::Angled,
        sites,
        |[x, y, z]| Primitive {
            density: 0.16,
            pressure: 0.02,
            velocity: [
                0.02 * (TAU * y).sin(),
                0.012 * (TAU * z).cos(),
                0.01 * (TAU * x).sin(),
            ],
            tracers: [0.; TRACERS],
        },
    )
    .unwrap();
    let expected = capture(gas.clone());
    assert_eq!(expected.len(), 4 * gas.mesh.faces.len());
    for ranks in 1..=3 {
        let samples = local::run(ranks, |_| capture(gas.divide().unwrap()));
        let mut owners = BTreeMap::new();
        for (r, legs) in samples.iter().enumerate() {
            for (key, values) in legs {
                assert!(owners.insert(*key, r).is_none());
                assert_eq!(*values, expected[key]);
            }
        }
        assert_eq!(owners.len(), expected.len());
        let mut shared = [0; 2];
        let mut active = [0; 3];
        for (&(key, minus), row) in &expected {
            if !minus {
                continue;
            }
            let other = &expected[&(key, false)];
            for (&left, &right) in row.iter().zip(other) {
                let x = f64::from_bits(left);
                assert!(x.is_finite());
                assert_eq!((-x).to_bits(), right);
            }
            if owners[&(key, true)] == owners[&(key, false)] {
                continue;
            }
            shared[usize::from(key.3 == 1)] += 1;
            for (index, group) in row.chunks(3).enumerate() {
                if group.iter().any(|&x| f64::from_bits(x) != 0.) {
                    active[if key.3 == 1 { 2 } else { index }] += 1;
                }
            }
        }
        assert_eq!(shared[0], shared[1]);
        assert_eq!(shared[0] == 0, ranks == 1);
        if ranks > 1 {
            assert!(active.iter().all(|&count| count > 0));
        }
        println!(
            "FACES ranks={ranks} total={} shared={} active={active:?}",
            gas.mesh.faces.len(),
            shared[0]
        );
    }
}
