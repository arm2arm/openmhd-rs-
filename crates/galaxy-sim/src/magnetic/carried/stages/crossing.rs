//! Test-only labelled histories. Failed steps cannot commit a partial sample.
use super::{Carried, Fits, Gas, Stage, Step};
use std::cell::{Cell, RefCell};

thread_local! {
    static HISTORY: RefCell<Option<History>> = const { RefCell::new(None) };
    static DIRECT: Cell<bool> = const { Cell::new(false) };
    static LOCAL_CALLS: Cell<usize> = const { Cell::new(0) };
}

/// Only the calling test thread can suppress redistribution. Payment, floors,
/// the stability watch and subsequent ordinary formation of the field remain.
pub(crate) fn keep_local() -> bool {
    if DIRECT.get() {
        LOCAL_CALLS.set(LOCAL_CALLS.get() + 1);
        true
    } else {
        false
    }
}

pub(crate) struct Tracking;

impl Tracking {
    pub(crate) fn open(n: usize, speed: f64, direct: bool) -> Self {
        let history = History {
            n,
            speed,
            samples: 0,
            cells: (0..256).map(|_| Track::default()).collect(),
        };
        assert!(HISTORY.replace(Some(history)).is_none());
        assert!(!DIRECT.replace(direct));
        LOCAL_CALLS.set(0);
        Self
    }

    pub(crate) fn restore_spreading(&self) -> usize {
        DIRECT.set(false);
        LOCAL_CALLS.get()
    }

    pub(crate) fn report(&self) {
        HISTORY.with_borrow(|slot| {
            let history = slot.as_ref().unwrap();
            println!("HISTORY {} {}", history.samples, LOCAL_CALLS.get());
            for cell in &history.cells {
                let name = cell.name.unwrap();
                println!("LABEL {name} {}", cell.exits);
                for (event, pt) in ["START", "PRE", "POST", "TWO", "FOUR", "END"]
                    .into_iter()
                    .zip(cell.events)
                {
                    if let Some(pt) = pt {
                        pt.print(event);
                    } else {
                        println!("MISSING {event}");
                    }
                }
            }
        });
    }
}

impl Drop for Tracking {
    fn drop(&mut self) {
        DIRECT.set(false);
        LOCAL_CALLS.set(0);
        HISTORY.take();
    }
}

#[derive(Clone, Copy, Default)]
struct State {
    time: f64,
    x: f64,
    mass: f64,
    volume: f64,
    p: f64,
    bz: f64,
    vx: f64,
}

impl State {
    fn read(time: f64, gas: &Gas, fits: &Fits, i: usize) -> Self {
        let q = gas.primitive(i);
        let fit = fits[i].as_ref().unwrap();
        let bz = fit.field([0.; 3])[2];
        assert!(!fit.linear && q.density > 0. && q.pressure > 0. && bz > 0.);
        Self {
            time,
            x: gas.center(i)[0] - 3.,
            mass: gas.cells[i].mass,
            volume: gas.mesh.shapes[i].volume,
            p: q.pressure,
            bz,
            vx: q.velocity[0],
        }
    }

    fn log_k(self) -> f64 {
        self.p.ln() - (5. / 3.) * (self.mass / self.volume).ln()
    }
}

#[derive(Clone, Copy, Default)]
struct Point {
    state: State,
    transport: f64,
    heat: f64,
    other: f64,
}

impl Point {
    fn print(self, event: &str) {
        let State {
            time,
            x,
            mass,
            volume,
            p,
            bz,
            vx,
        } = self.state;
        println!(
            "AT {event} {time:.16e} {x:.16e} {mass:.16e} {volume:.16e} {p:.16e} {bz:.16e} {vx:.16e} {:.16e} {:.16e} {:.16e}",
            self.transport, self.heat, self.other
        );
    }
}

#[derive(Default)]
struct Track {
    name: Option<u64>,
    exits: usize,
    events: [Option<Point>; 6],
}

impl Track {
    fn accepted(&mut self, name: u64, states: [State; 5], speed: f64, h: f64) {
        assert_eq!(*self.name.get_or_insert(name), name);
        let [start, first, transport, second, paid] = states;
        let mut point = *self.events[0].get_or_insert(Point {
            state: start,
            ..Point::default()
        });
        if let Some(previous) = self.events[5] {
            assert!((previous.state.time - start.time).abs() <= 1e-12);
            point = previous;
        }
        // Keep changes between substeps, including any geometry rebuild.
        point.other += start.log_k() - point.state.log_k();
        point.state = start;
        let before = point;
        point.transport += transport.log_k() - first.log_k();
        point.heat += paid.log_k() - second.log_k();
        point.other += (first.log_k() - start.log_k()) + (second.log_k() - transport.log_k());
        point.state = paid;
        let inside = |s: State| s.x.abs() <= speed * s.time;
        if !inside(start) && inside(paid) && self.events[2].is_none() {
            self.events[1] = Some(before);
            self.events[2] = Some(point);
        }
        self.exits += usize::from(inside(start) && !inside(paid));
        for (index, distance) in [(3, 2.), (4, 4.)] {
            if paid.time * speed >= distance * h {
                self.events[index].get_or_insert(point);
            }
        }
        self.events[5] = Some(point);
    }
}

struct History {
    n: usize,
    speed: f64,
    samples: usize,
    cells: Vec<Track>,
}

struct Label {
    name: u64,
    slot: usize,
    cell: usize,
    states: [State; 5],
}

pub(crate) struct Attempt {
    labels: Vec<Label>,
    time: f64,
    end: f64,
    stage: usize,
}

pub(crate) enum Observer {
    Original(Box<Step>),
    Crossing(Attempt),
}

impl Observer {
    pub(crate) fn begin(
        gas: &Gas,
        names: &[u64],
        fits: &Fits,
        field: &Carried,
        time: f64,
        dt: f64,
    ) -> Option<Self> {
        let n = HISTORY.with_borrow(|h| h.as_ref().map(|b| b.n));
        let Some(n) = n else {
            return Step::begin(gas, fits, field, time, dt).map(|s| Self::Original(Box::new(s)));
        };
        assert!(field.careful && field.damped && field.force && field.heat.is_some());
        assert_eq!(names.len(), n * 64);
        let mut labels = Vec::with_capacity(256);
        for (cell, &name) in names.iter().enumerate() {
            let id = name as usize;
            let col = (id / 512) * 8 + id % 8;
            if (n / 2 - 2..n / 2 + 2).contains(&col) {
                let slot = (col + 2 - n / 2) * 64 + (id % 512) / 8;
                labels.push(Label {
                    name,
                    slot,
                    cell,
                    states: [State::default(); 5],
                });
            }
        }
        assert_eq!(labels.len(), 256);
        let mut attempt = Self::Crossing(Attempt {
            labels,
            time,
            end: time + dt,
            stage: 0,
        });
        attempt.read(Stage::Input, gas, fits, field, &[]);
        Some(attempt)
    }

    pub(crate) fn read(
        &mut self,
        stage: Stage,
        gas: &Gas,
        fits: &Fits,
        field: &Carried,
        work: &[f64],
    ) {
        match self {
            Self::Original(step) => step.read(stage, gas, fits, field, work),
            Self::Crossing(step) => {
                assert_eq!(stage as usize, step.stage);
                let t = if step.stage < 2 { step.time } else { step.end };
                for label in &mut step.labels {
                    label.states[step.stage] = State::read(t, gas, fits, label.cell);
                }
                step.stage += 1;
            }
        }
    }

    pub(crate) fn finish(self) {
        match self {
            Self::Original(step) => step.finish(),
            Self::Crossing(step) => HISTORY.with_borrow_mut(|slot| {
                assert_eq!(step.stage, 5);
                let data = slot.as_mut().unwrap();
                data.samples += 1;
                for label in step.labels {
                    data.cells[label.slot].accepted(
                        label.name,
                        label.states,
                        data.speed,
                        6. / data.n as f64,
                    );
                }
            }),
        }
    }
}
