//! Test-only diagnostics of gas transport through a planar collision.
use super::{Conserved, Gas, Mesh, Primitive, Row, Vec3};
use crate::voronoi::planar::{H, Sections, V};
use std::cell::RefCell;

mod budget;
mod exchange;
mod integrals;
mod probe;
use budget::{Sample, Terms, Transfer, accumulate, difference};
pub(crate) use exchange::subcell::live::{Endpoints, tracked};

#[derive(Clone, Copy)]
struct RefState {
    rho: f64,
    p: f64,
    s: f64,
    gamma: f64,
}

pub(crate) struct Stage<'a> {
    pub mesh: &'a Mesh,
    pub sites: &'a [Vec3],
    pub states: &'a [Primitive],
    pub slopes: &'a [[Vec3; super::FIELDS]],
    pub predicted: &'a [Primitive],
    pub cells: &'a [Conserved],
    pub speeds: [&'a [Vec3]; 2],
    pub fluxes: [&'a [(Row, f64)]; 2],
    pub slips: &'a [f64],
    pub dt: f64,
    pub trial: usize,
}

#[derive(Clone, Copy, Default)]
struct Record {
    now: Sample,
    terms: [Terms; 5],
    volumes: [f64; 3],
}

impl Record {
    fn show(&self, event: &str) {
        self.now.print(event);
        for (k, v) in self.terms.iter().enumerate() {
            print!("TERM {k}");
            for x in v {
                print!(" {x:.16e}");
            }
            println!();
        }
        let [a, b, c] = self.volumes;
        println!("SWEEP {a:.16e} {b:.16e} {c:.16e}");
    }
}

#[derive(Default)]
struct Track {
    name: Option<u64>,
    initial: Option<Sample>,
    last: Record,
    first: Option<Record>,
    two: Option<Record>,
    split: [Terms; 3],
    changes: [Terms; 2],
    moved: [Terms; 2],
}

struct Trial {
    reference: RefState,
    mode: String,
    time: f64,
    count: usize,
    audit: bool,
    timing: bool,
    moving: bool,
    interval: bool,
    feed: bool,
    integrals: bool,
    ids: Vec<(usize, u64)>,
    tracks: Vec<Track>,
    handoff: exchange::pressure::History,
    tracker: Option<exchange::subcell::Tracker>,
}

thread_local! {
    static ACTIVE:RefCell<Option<Trial>>=const{RefCell::new(None)};
}

pub(crate) struct Observer;

impl Observer {
    pub(crate) fn begin(mode: &str, [rho, p, s]: [f64; 3]) -> Self {
        let trial = Trial {
            mode: mode.into(),
            time: 0.,
            count: 0,
            audit: false,
            timing: false,
            moving: false,
            interval: false,
            feed: false,
            integrals: false,
            ids: Vec::new(),
            handoff: Default::default(),
            tracker: None,
            tracks: (0..512).map(|_| Track::default()).collect(),
            reference: RefState {
                rho,
                p,
                s,
                gamma: 5. / 3.,
            },
        };
        assert!(ACTIVE.replace(Some(trial)).is_none());
        Self
    }

    pub(crate) fn audit_integration(&self) {
        ACTIVE.with_borrow_mut(|slot| {
            let trial = slot.as_mut().unwrap();
            assert_eq!(trial.count, 0);
            trial.audit = true;
        });
    }

    pub(crate) fn audit_crossings(&self) {
        self.audit_integration();
        ACTIVE.with_borrow_mut(|slot| slot.as_mut().unwrap().timing = true);
    }

    pub(crate) fn audit_motion(&self) {
        self.audit_crossings();
        ACTIVE.with_borrow_mut(|slot| slot.as_mut().unwrap().moving = true);
    }

    pub(crate) fn report(&self) {
        ACTIVE.with_borrow(|slot| {
            let trial = slot.as_ref().unwrap();
            println!("HISTORY {} {}", trial.count, trial.tracks.len());
            for track in &trial.tracks {
                println!("LABEL {}", track.name.unwrap());
                track.initial.unwrap().print("ZERO");
                track.first.unwrap().show("FIRST");
                track.two.unwrap().show("TWO");
            }
        });
    }
}
impl Drop for Observer {
    fn drop(&mut self) {
        ACTIVE.take();
    }
}

pub(crate) fn arm(names: &[u64], time: f64) {
    ACTIVE.with_borrow_mut(|slot| {
        let Some(trial) = slot else { return };
        trial.time = time;
        trial.ids.clear();
        for (i, &id) in names.iter().enumerate() {
            if (44..52).contains(&column(id)) {
                trial.ids.push((i, id));
            }
        }
        assert_eq!(trial.ids.len(), 512);
    });
}

fn column(id: u64) -> usize {
    (8 * (id / 512) + id % 8) as usize
}

pub(crate) fn first(gas: &Gas, mut fluxes: Vec<(Row, f64)>) -> Vec<(Row, f64)> {
    ACTIVE.with_borrow(|slot| {
        let Some(trial) = slot else { return };
        if trial.count != 0 || !matches!(trial.mode.as_str(), "mirror" | "impulse") {
            return;
        }
        assert_eq!(trial.time, 0.);
        let (mut area, mut pressure, mut speed, mut count) = (0., 0., 0.0_f64, 0);
        for (face, (q, w)) in gas.mesh.faces.iter().zip(&mut fluxes) {
            let x = gas.sites[face.left as usize][0] + face.from_left[0] - 3.;
            if x.abs() > 1e-10 * H || face.normal[0].abs() < 1. - 1e-10 {
                continue;
            }
            area += face.area;
            pressure += q[1] * face.normal[0];
            speed = speed.max(w.abs() / face.area);
            count += 1;
            if trial.mode == "impulse" {
                assert!(q[5..].iter().all(|v| *v == 0.));
                q[..5].fill(0.);
                q[1] = trial.reference.p * face.normal[0] * face.area;
            }
        }
        println!("PLANE {count} {area:.16e} {pressure:.16e} {speed:.16e}");
        assert!((area - 0.25).abs() < 1e-10 && speed < 1e-10);
    });
    fluxes
}

pub(crate) fn record(gas: &Gas, stage: Stage<'_>) {
    ACTIVE.with_borrow_mut(|slot| {
        let Some(trial) = slot else { return };
        assert_eq!(stage.trial, 0);
        let reference = trial.reference;
        let ids = trial.ids.iter().map(|(i, _)| *i).collect::<Vec<_>>();
        let t = trial.time;
        let end = t + stage.dt;
        let sections = [
            Sections::new(&gas.mesh, &gas.sites, gas.domain, &ids, t * reference.s),
            Sections::new(stage.mesh, stage.sites, gas.domain, &ids, end * reference.s),
        ];
        if matches!(
            trial.mode.as_str(),
            "exchange" | "front" | "pressure" | "subcell"
        ) {
            exchange::evaluate(gas, &stage, &sections, trial);
        }
        if matches!(trial.mode.as_str(), "live-area" | "live-margin") {
            exchange::subcell::live::balance(gas, &stage, &sections, trial);
        }
        let mut worst = [0.0_f64; 6];
        for q in &sections {
            for (w, x) in worst.iter_mut().zip(q.worst) {
                *w = w.max(x);
            }
        }
        let mut audit = trial
            .audit
            .then(|| budget::clock::Audit::new(gas, &stage, &trial.ids, reference, t));
        let corrections = trial
            .timing
            .then(|| exchange::subcell::timing::corrections(gas, &stage, &sections, trial));
        let moving = trial
            .moving
            .then(|| exchange::subcell::motion::corrections(gas, &stage, &sections, trial));
        if trial.interval {
            probe::check(gas, &stage, &sections, trial);
        }
        if trial.integrals && t * reference.s < 2. * H {
            integrals::measure(gas, &stage, &sections, trial);
        }
        let mut summary = [[0.; 5]; 4];
        for &(i, name) in &trial.ids {
            let slot = (column(name) - 44) * 64 + (name as usize % 512) / 8;
            let track = &mut trial.tracks[slot];
            assert_eq!(*track.name.get_or_insert(name), name);
            let delta = Transfer::new(gas, &stage, &sections, reference, i, t);
            if let Some(audit) = &mut audit
                && matches!(column(name), 47 | 48)
            {
                let parts = audit.split(gas, &stage, &sections, &delta, i);
                for (sum, v) in track.split.iter_mut().zip(parts) {
                    accumulate(sum, v, 1.);
                }
                if track.two.is_none() && reference.s * end >= 2. * H {
                    print!("QUAD {name}");
                    for v in track.split.into_iter().flatten() {
                        print!(" {v:.16e}");
                    }
                    println!();
                }
            }
            if let Some(changes) = &corrections {
                for (sum, row) in track.changes.iter_mut().zip(changes[i]) {
                    accumulate(sum, delta.reference_increment(row), 1.);
                }
                if track.two.is_none() && reference.s * end >= 2. * H {
                    print!("SHIFT {name}");
                    for v in track.changes.into_iter().flatten() {
                        print!(" {v:.16e}");
                    }
                    println!();
                }
            }
            if let Some(changes) = &moving {
                for (sum, row) in track.moved.iter_mut().zip(changes[i]) {
                    accumulate(sum, delta.reference_increment(row), 1.);
                }
                if track.two.is_none() && reference.s * end >= 2. * H {
                    print!("MOVED {name}");
                    for v in track.moved.into_iter().flatten() {
                        print!(" {v:.16e}");
                    }
                    println!();
                }
            }
            let initial = *track.initial.get_or_insert(delta.start);
            let last = &mut track.last;
            if trial.count > 0 {
                assert!((last.now.time - t).abs() < 1e-12);
                accumulate(
                    &mut last.terms[4],
                    difference(delta.start.error(), last.now.error()),
                    1.,
                );
            }
            for (q, v) in last.terms.iter_mut().zip(delta.terms) {
                accumulate(q, v, 1.);
            }
            accumulate(&mut last.volumes, delta.volume, 1.);
            last.now = delta.end;
            let mut defect = difference(initial.error(), last.now.error());
            for q in last.terms {
                accumulate(&mut defect, q, 1.);
            }
            for d in defect {
                worst[4] = worst[4].max(d.abs() / V);
            }
            let volume = last.now.volume - initial.volume - last.volumes.iter().sum::<f64>();
            worst[5] = worst[5].max(volume.abs() / V);
            if trial.count == 0 {
                track.first = Some(*last);
            }
            if reference.s * end >= 2. * H {
                track.two.get_or_insert(*last);
            }
            let band = (column(name) as isize * 2 - 95).unsigned_abs() / 2;
            accumulate(&mut summary[band], last.now.observables(), 1. / 128.);
        }
        if let Some(audit) = audit {
            audit.report(trial.count);
        }
        assert!(worst[4] <= 1e-10);
        trial.count += 1;
        print!("STEP {t:.16e} {:.16e}", stage.dt);
        for x in worst.into_iter().chain(summary.into_iter().flatten()) {
            print!(" {x:.16e}");
        }
        println!();
    });
}
