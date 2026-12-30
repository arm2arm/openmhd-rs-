//! Read-only split of gas entropy changes on actual moving faces.
//! The disposable step never seeds a tracer on the physical trajectory.
use super::{ENTROPY, Gas};
use std::cell::RefCell;

const OFFSET: f64 = 2.;
pub(crate) const N: usize = 96;
const H: f64 = 6. / N as f64;

thread_local! {
    static HISTORY: RefCell<Option<History>> = const { RefCell::new(None) };
}

pub(crate) struct Recording;

impl Recording {
    pub(crate) fn begin(speed: f64, magnetic: bool) -> Self {
        let data = History {
            speed,
            magnetic,
            steps: 0,
            cells: (0..512).map(|_| Track::default()).collect(),
        };
        assert!(HISTORY.replace(Some(data)).is_none());
        Self
    }

    pub(crate) fn report(&self) {
        HISTORY.with_borrow(|slot| {
            let history = slot.as_ref().unwrap();
            println!("HISTORY {} {}", history.steps, history.cells.len());
            for track in &history.cells {
                let (name, initial) = track.first.unwrap();
                println!("LABEL {name} {:.16e} {:.16e}", initial.m, initial.log_k());
                for (event, pt) in ["PRE", "POST", "TWO"].into_iter().zip(track.events) {
                    if let Some(point) = pt {
                        point.print(event);
                    } else {
                        println!("ABSENT {event}");
                    }
                }
            }
        });
    }
}

impl Drop for Recording {
    fn drop(&mut self) {
        HISTORY.take();
    }
}

#[derive(Clone, Copy, Default)]
struct State {
    x: f64,
    m: f64,
    v: f64,
    p: f64,
}

impl State {
    fn read(gas: &Gas, i: usize) -> Self {
        let q = gas.primitive(i);
        assert!(q.density > 0. && q.pressure > 0.);
        Self {
            x: gas.center(i)[0] - 3.,
            m: gas.cells[i].mass,
            v: gas.mesh.shapes[i].volume,
            p: q.pressure,
        }
    }

    fn log_k(self) -> f64 {
        (self.p / 0.6).ln() - (5. / 3.) * (self.m / self.v).ln()
    }
}

#[derive(Clone, Copy, Default)]
struct Channel {
    advect: f64,
    residual: f64,
    carried: f64,
    produced: f64,
}

impl Channel {
    fn add(&mut self, step: &Channel) {
        self.advect += step.advect;
        self.residual += step.residual;
        self.carried += step.carried;
        self.produced += step.produced;
    }
}

#[derive(Clone, Copy, Default)]
struct Point {
    time: f64,
    state: State,
    heat: f64,
    other: f64,
    integrated_heat: f64,
    integrated_other: f64,
    transport: [Channel; 2],
}

impl Point {
    fn print(self, event: &str) {
        let State { x, m, v, p } = self.state;
        let Self {
            time,
            heat,
            other,
            integrated_heat,
            integrated_other,
            ..
        } = self;
        print!(
            "AT {event} {time:.16e} {x:.16e} {m:.16e} {v:.16e} {p:.16e} {heat:.16e} {other:.16e} {integrated_heat:.16e} {integrated_other:.16e}"
        );
        for Channel {
            advect,
            residual,
            carried,
            produced,
        } in self.transport
        {
            print!(" {advect:.16e} {residual:.16e} {carried:.16e} {produced:.16e}");
        }
        println!();
    }
}

#[derive(Default)]
struct Track {
    first: Option<(u64, State)>,
    previous: Option<Point>,
    events: [Option<Point>; 3],
}

struct Increment {
    before: State,
    transported: f64,
    transport: [Channel; 2],
    before_heat: Option<f64>,
}

impl Track {
    fn advance(&mut self, name: u64, step: &Increment, end: State, time: f64, dt: f64, speed: f64) {
        let first = step.before;
        let (id, initial) = *self.first.get_or_insert((name, first));
        assert_eq!(id, name);
        let mut p = self.previous.unwrap_or(Point {
            state: first,
            ..Point::default()
        });
        assert!((p.time - time).abs() <= 1e-12 && p.state.m == first.m);
        let between = first.log_k() - p.state.log_k();
        p.other += between;
        p.integrated_other += first.m * between;
        p.time = time;
        p.state = first;
        let before = p;
        for (total, change) in p.transport.iter_mut().zip(&step.transport) {
            total.add(change);
        }
        let heat = step.before_heat.map_or(0., |second| end.log_k() - second);
        let other = end.log_k() - step.transported - heat;
        p.heat += heat;
        p.other += other;
        p.integrated_heat += end.m * heat;
        p.integrated_other += end.m * other;
        p.time = time + dt;
        p.state = end;
        for c in p.transport {
            let diff = end.log_k() - initial.log_k() - p.heat - p.other - c.advect - c.residual;
            let total = end.m * end.log_k()
                - initial.m * initial.log_k()
                - p.integrated_heat
                - p.integrated_other
                - c.carried
                - c.produced;
            assert!(diff.abs() <= 1e-10 && total.abs() <= 1e-10 * initial.m);
        }
        if first.x.abs() > time * speed && end.x.abs() <= p.time * speed && self.events[0].is_none()
        {
            self.events[0] = Some(before);
            self.events[1] = Some(p);
        }
        if p.time * speed >= 2. * H {
            self.events[2].get_or_insert(p);
        }
        self.previous = Some(p);
    }
}

struct History {
    speed: f64,
    magnetic: bool,
    steps: usize,
    cells: Vec<Track>,
}

pub(crate) struct Replay {
    ghost: Box<Gas>,
    increments: Vec<Increment>,
    totals: [f64; 7],
}

impl Replay {
    pub(crate) fn begin(gas: &Gas, dt: f64) -> Option<Self> {
        if HISTORY.with_borrow(Option::is_none) {
            return None;
        }
        assert!(gas.faint == 0. && gas.gamma == 5. / 3. && gas.added == 0.);
        let mut ghost = Box::new(gas.clone());
        let mut increments = Vec::with_capacity(gas.len());
        for (i, q) in ghost.cells.iter_mut().enumerate() {
            let before = State::read(gas, i);
            let value = before.log_k() + OFFSET;
            assert!(value > 0. && q.tracers[0] == 0. && q.tracers[ENTROPY] == 0.);
            q.tracers[0] = q.mass * value;
            q.tracers[ENTROPY] = q.mass * value;
            increments.push(Increment {
                before,
                transported: 0.,
                transport: Default::default(),
                before_heat: None,
            });
        }
        let mut prepared = ghost.prepare();
        for row in &mut prepared.slopes {
            row[5] = [0.; 3]; // Tracer zero takes its donor's old cell mean.
        }
        ghost.step(&prepared, dt).unwrap();
        Some(Self {
            ghost,
            increments,
            totals: [0.; 7],
        })
    }

    pub(crate) fn verify(&mut self, gas: &Gas) {
        let ghost = &mut self.ghost;
        assert!(gas.added == 0. && ghost.added == 0. && ghost.sites == gas.sites);
        assert!(ghost.mesh.shapes == gas.mesh.shapes && ghost.mesh.faces == gas.mesh.faces);
        let totals = &mut self.totals;
        for (i, (q, c)) in ghost.cells.iter_mut().zip(&mut self.increments).enumerate() {
            let old = c.before.log_k();
            let next = State::read(gas, i);
            let new = next.log_k();
            c.transported = new;
            totals[0] += next.m;
            totals[1] += c.before.m * old;
            totals[2] += next.m * new;
            for (j, slot) in [ENTROPY, 0].into_iter().enumerate() {
                let value = std::mem::take(&mut q.tracers[slot]);
                assert!(value > 0.);
                let advected = value / next.m - OFFSET;
                let increment = Channel {
                    advect: advected - old,
                    residual: new - advected,
                    carried: next.m * advected - c.before.m * old,
                    produced: next.m * (new - advected),
                };
                totals[3 + 2 * j] += increment.carried;
                totals[4 + 2 * j] += increment.produced;
                c.transport[j] = increment;
            }
            assert_eq!(q, &gas.cells[i]);
        }
        for j in [3, 5] {
            assert!(totals[j].abs() <= 1e-10 * totals[0]);
            assert!((totals[2] - totals[1] - totals[j] - totals[j + 1]).abs() <= 1e-10 * totals[0]);
        }
    }

    pub(crate) fn before_heat(&mut self, gas: &Gas) {
        for (i, c) in self.increments.iter_mut().enumerate() {
            c.before_heat = Some(State::read(gas, i).log_k());
        }
    }

    pub(crate) fn commit(self, gas: &Gas, names: &[u64], time: f64, dt: f64) {
        HISTORY.with_borrow_mut(|slot| {
            let history = slot.as_mut().unwrap();
            assert_eq!(names.len(), N * 64);
            let mut count = 0;
            for (i, &name) in names.iter().enumerate() {
                let id = name as usize;
                let col = 8 * (id / 512) + id % 8;
                if (N / 2 - 4..N / 2 + 4).contains(&col) {
                    let index = (col + 4 - N / 2) * 64 + (id % 512) / 8;
                    let current = &self.increments[i];
                    assert_eq!(history.magnetic, current.before_heat.is_some());
                    history.cells[index].advance(
                        name,
                        current,
                        State::read(gas, i),
                        time,
                        dt,
                        history.speed,
                    );
                    count += 1;
                }
            }
            assert_eq!(count, 512);
            history.steps += 1;
            print!("FLUX {time:.16e} {dt:.16e}");
            for v in self.totals {
                print!(" {v:.16e}");
            }
            println!();
        });
    }
}
