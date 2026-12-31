use super::*;
use crate::{
    cosmic::GAMMA,
    gas::{Motion, Primitive},
    voronoi::Domain,
};
use mhd_parallel::peers::local;

const N: usize = 2048;
pub(super) const UNITS: Units = Units {
    mass_kg: 1.0e30,
    velocity_m_s: 1.0e5,
    length_m: 1.0e18,
};

pub(super) fn mesh() -> Gas {
    let sites = (0..N)
        .map(|i| [i % 16, i / 16 % 16, i / 256].map(|x| x as f64 + 0.5))
        .collect();
    Gas::new(
        Domain::cube(16., true).with_width([16., 16., 8.]),
        GAMMA,
        Motion::Fixed,
        sites,
        |x| Primitive {
            density: 1.,
            pressure: 10.,
            velocity: [x[1] / 32., -0.5, 0.125],
            tracers: [0.01, 0.2, 0., 0.],
        },
    )
    .unwrap()
}

pub(super) fn wind(n: usize) -> State {
    State {
        model: Wind::new(0.25, 2.).unwrap(),
        credits_j: vec![0.; n],
        credited_j: 0.,
        launched: Launch::default(),
        seed: [0; 32],
        target: 1.,
    }
}

fn close(a: f64, b: f64) {
    assert!((a - b).abs() <= 1e-11 * a.abs().max(b.abs()), "{a} vs {b}");
}

fn compare(ranks: usize, active: &[(usize, f64)], inactive: Option<usize>) -> (Gas, State) {
    let mut full = mesh();
    let mut all = wind(N);
    if let Some(i) = inactive {
        all.credits_j[i] = 1.25e40;
        all.credited_j = all.credits_j[i];
    }
    let parts = local::run(ranks, |_| {
        let mut gas = full.divide().unwrap();
        let mut state = wind(gas.own().len());
        state.credits_j = gas.own().map(|i| all.credits_j[gas.name(i)]).collect();
        state.credited_j = all.credited_j;
        let local: Vec<_> = active
            .iter()
            .filter_map(|&(id, kg)| {
                let i = gas.part()?.place(id)?;
                gas.own().contains(&i).then_some((i, kg))
            })
            .collect();
        let (step, pending) = apply(&mut gas, &mut state, &local, UNITS).unwrap();
        (gas, state, step, pending)
    });
    let names: Vec<_> = (0..N as u64).collect();
    let step = all
        .apply_at(&mut full, &names, active, StellarSources::original(), UNITS)
        .unwrap();
    let mut visited = 0;
    for (gas, state, local, pending) in parts {
        assert_eq!(local.events, step.events);
        close(local.spent_j, step.spent_j);
        close(local.launched_kg, step.launched_kg);
        close(state.credited_j, all.credited_j);
        close(pending, all.budget().pending_j);
        close(pending + local.spent_j, state.credited_j);
        for i in 0..gas.len() {
            assert_eq!(gas.cells[i], full.cells[gas.name(i)]);
        }
        for (i, &credit) in gas.own().zip(&state.credits_j) {
            assert_eq!(gas.name(i), visited);
            assert_eq!(credit, all.credits_j[visited]);
            visited += 1;
        }
    }
    assert_eq!(visited, N);
    println!(
        "ranks={ranks} active={} events={} spent={} pending={}",
        active.len(),
        step.events,
        step.spent_j,
        all.budget().pending_j
    );
    (full, all)
}

#[test]
fn periodic_pair_crosses_owners_and_keeps_inactive_reserve() {
    // At z=7.5 the lowest-ID equidistant neighbour is on the other
    // side of the periodic boundary. Two ranks have no cells.
    let (gas, state) = compare(4, &[(1792, 2e30)], Some(0));
    assert_eq!(state.launched.events, 1);
    assert_eq!(state.credits_j[0], 1.25e40);
    assert!(gas.cells[0].momentum[2] > 0.125 && gas.cells[1792].momentum[2] < 0.125);
}

#[test]
fn competing_offers_reproduce_the_serial_tie_order() {
    let active: Vec<_> = (0..N)
        .filter(|i| i % 7 != 2)
        .map(|i| (i, UNITS.mass_kg * [0.13, 0.93, 0.4, 1.3, 0.58][i % 5]))
        .collect();
    let (_, state) = compare(3, &active, None);
    assert!(state.launched.events > 400);
    assert!(state.launched.events < 1024);
}

#[test]
fn unspent_credit_never_funds_an_inactive_pair() {
    let (_, state) = compare(2, &[(5, 1.0)], Some(4));
    assert_eq!(state.launched.events, 0);
}

#[test]
fn unresolved_debit_is_collective_and_retryable() {
    let full = mesh();
    let parts = local::run(3, |_| {
        let mut gas = full.divide().unwrap();
        let mut state = wind(gas.own().len());
        let local: Vec<_> = gas
            .own()
            .filter(|&i| gas.name(i) == 1024)
            .map(|i| (i, 2e30))
            .collect();
        if let Some(&(i, _)) = local.first() {
            state.credits_j[i - gas.own().start] = f64::MAX;
        }
        let before = (gas.cells.clone(), state.credits_j.clone());
        assert!(apply(&mut gas, &mut state, &local, UNITS).is_err());
        assert_eq!(gas.cells, before.0);
        assert_eq!(state.credits_j, before.1);
        assert_eq!(state.launched, Launch::default());
        state.credits_j.fill(0.);
        apply(&mut gas, &mut state, &local, UNITS).unwrap().0
    });
    assert!(parts.iter().all(|s| *s == parts[0] && s.events == 1));
}
