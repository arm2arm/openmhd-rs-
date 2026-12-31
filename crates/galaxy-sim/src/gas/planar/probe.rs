//! Measurements on the first gas step and its first outer interval.
use super::{ACTIVE, Gas, Observer, Sections, Stage, Trial, exchange::subcell::motion};
use crate::vector::{norm, sub};

impl Observer {
    pub(crate) fn interval(&self, feed: bool) {
        ACTIVE.with_borrow_mut(|slot| {
            let trial = slot.as_mut().unwrap();
            assert_eq!(trial.count, 0);
            trial.interval = true;
            trial.feed = feed;
        });
    }

    pub(crate) fn report_interval(&self) {
        ACTIVE.with_borrow(|slot| {
            let trial = slot.as_ref().unwrap();
            assert!(trial.interval && trial.count >= 2);
            println!("HISTORY {} {}", trial.count, trial.tracks.len());
            for track in &trial.tracks {
                println!("LABEL {}", track.name.unwrap());
                track.initial.unwrap().print("ZERO");
                track.first.unwrap().show("FIRST");
                track.last.show("LAST");
            }
        });
    }
}

pub(super) fn check(gas: &Gas, stage: &Stage<'_>, sections: &[Sections; 2], trial: &Trial) {
    let before = gas.total();
    let mut dm = 0.;
    let mut momentum = [0.; 3];
    let mut de = 0.;
    let mut rho = f64::INFINITY;
    let mut pressure = f64::INFINITY;
    for (q, shape) in stage.cells.iter().zip(&stage.mesh.shapes) {
        let density = q.mass / shape.volume;
        let p = (gas.gamma - 1.) * q.thermal() / shape.volume;
        assert!(density.is_finite() && p.is_finite() && density > 0. && p > 0.);
        rho = rho.min(density);
        pressure = pressure.min(p);
        assert!(q.tracers.iter().all(|v| *v == 0.));
        dm += q.mass;
        for (sum, v) in momentum.iter_mut().zip(q.momentum) {
            *sum += v;
        }
        de += q.energy;
    }
    for rows in stage.fluxes {
        assert!(rows.iter().all(|row| row.0[5..].iter().all(|x| *x == 0.)));
    }
    let mass = dm / before.mass - 1.;
    let energy = de / before.energy - 1.;
    let impulse = norm(sub(momentum, before.momentum)) / before.mass;
    println!(
        "SAFE {} {rho:.16e} {pressure:.16e} {mass:.16e} {impulse:.16e} {energy:.16e}",
        trial.count
    );
    assert!(mass.abs() <= 1e-10 && impulse <= 1e-10 && energy.abs() <= 1e-10);
    if trial.count == 0 && !trial.integrals && !trial.feed && trial.tracker.is_some() {
        // Read-only prediction for comparison with the first live update.
        let delta = motion::corrections(gas, stage, sections, trial);
        for &(i, label) in &trial.ids {
            print!("ESTIMATE {label}");
            for x in delta[i][1] {
                print!(" {x:.16e}");
            }
            println!();
        }
    }
}
