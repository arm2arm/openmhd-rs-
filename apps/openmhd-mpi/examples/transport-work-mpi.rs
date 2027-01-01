//! Replay the z = 1.5 nonradiative gas work comparison with real MPI owners.
//! Arguments are the grid side and a read-only cosmic-box checkpoint.
//! Each rank creates one ordered binary file in a fresh working directory.
#[path = "../../../crates/galaxy-sim/examples/cosmic-box.rs"]
#[allow(dead_code)]
mod cosmic_box;

use cosmology::FlatLambdaCdm;
use galaxy_sim::{
    cosmic::{Accuracy, Universe},
    gas::{Motion, OWED},
    vector::{dot, scale},
};
use mpi::{Threading, traits::*};
use std::{
    fs::File,
    io::{BufWriter, Write},
    path::Path,
};

fn replay(rank: i32, size: i32) {
    let args: Vec<_> = std::env::args().skip(1).collect();
    let [side, file] = &args[..] else {
        panic!("expected SIDE CHECKPOINT");
    };
    let side: usize = side.parse().unwrap();
    assert!(matches!(side, 32 | 64));
    let count = side.pow(3);
    let (head, gas, dark) = cosmic_box::load(Path::new(file), Motion::Collapsing).unwrap();
    assert_eq!(head[0], 0.4);
    assert_eq!(head[2], 0.0);
    assert_eq!(head[4..], [count as f64; 2]);
    assert_eq!(gas.part().is_some(), size > 1);

    // Frozen gas-collapsing settings of the matched cosmic-box runs.
    let model = FlatLambdaCdm::new(100.0, 0.308, 43.018_708_368_144_7).unwrap();
    let settings = Accuracy {
        mesh: 2 * side,
        softening: 0.04 * 50.0 / side as f64,
        opening: 0.3,
        longest: 0.02,
        fall: 0.01,
        courant: 0.3,
        gas_steps: 4,
        cool: 1.5 * 8.254_4e-3 * 1e4 / 1.22,
    };
    let a = head[0];
    let mut run = if size == 1 {
        Universe::new(model, settings, a, gas, dark)
    } else {
        Universe::divided(model, settings, a, gas, dark, count)
    }
    .unwrap();
    run.steps = head[1] as u64;
    run.released = head[3];
    let mut original = run.gas.clone();
    let pull = run.pull()[..original.own().len()].to_vec();
    run.step(0.5).unwrap();
    assert_eq!(run.steps, head[1] as u64 + 1);
    assert_eq!(run.repeated, 0);
    assert_eq!(run.gas.count(), count);

    // Reconstruct the step from the two pulls, independently of Universe::flow.
    let (first, ds, last) = model.step_factors(a, run.a).unwrap();
    let strength = (first + last) / ds;
    original.cool = run.accuracy.cool * a * a;
    for (i, &g) in original.own().zip(&pull) {
        original.cells[i].kick(scale(first, g));
    }
    original.refresh();
    let ready = original.prepare();
    assert!(ds <= 1.1 * (run.accuracy.courant * ready.courant));
    let mut candidate = original.clone();
    let old = original.step(&ready, ds).unwrap().lags;
    let new = candidate.step_with_transport_work(&ready, ds).unwrap().lags;
    assert_eq!(original.own(), run.gas.own());
    assert_eq!(original.own(), candidate.own());

    let file = File::create_new(format!("work-{rank}.bin")).unwrap();
    let mut out = BufWriter::new(file);
    for value in [run.a, ds, strength] {
        out.write_all(&value.to_le_bytes()).unwrap();
    }
    for (j, i) in original.own().enumerate() {
        let id = original.name(i);
        assert_eq!(id, run.gas.name(i));
        assert_eq!(id, candidate.name(i));
        assert_eq!(original.sites[i], candidate.sites[i]);
        assert_eq!(original.sites[i], run.gas.sites[i]);
        assert_eq!(original.cells[i], candidate.cells[i]);
        let before = strength * dot(old[i], pull[j]);
        let after = strength * dot(new[i], pull[j]);
        let mut cell = original.cells[i];
        cell.tracers[OWED] += before;
        cell.kick(scale(last, run.pull()[j]));
        assert_eq!(cell, run.gas.cells[i]);
        assert!(cell.mass > 0.0 && cell.thermal() > 0.0);
        out.write_all(&(id as u64).to_le_bytes()).unwrap();
        let row = pull[j]
            .into_iter()
            .chain(old[i])
            .chain(new[i])
            .chain(original.sites[i])
            .chain([cell.mass])
            .chain(cell.momentum)
            .chain([cell.energy])
            .chain(cell.tracers)
            .chain([before, after]);
        for value in row {
            assert!(value.is_finite());
            out.write_all(&value.to_le_bytes()).unwrap();
        }
    }
    out.flush().unwrap();
    println!("WORK {rank} {size} {}", original.own().len());
}

fn main() {
    let (universe, support) = mpi::initialize_with_threading(Threading::Funneled).expect("MPI");
    let world = universe.world();
    if support < Threading::Funneled {
        world.abort(2);
    }
    let (rank, size) = (world.rank(), world.size());
    let result = openmhd_mpi::peers::run_here(&world, || {
        std::panic::catch_unwind(|| replay(rank, size))
    });
    if result.is_err() {
        world.abort(1);
    }
}
