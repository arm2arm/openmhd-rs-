//! One observed gas step in a disposable copy of a frozen state.
use super::{Carried, Conserved, Fits, Gas, OWED, RINGS, Vec3, dot, energies, spread, warm};
use crate::gas::checked_gradients;
use std::cell::Cell;

pub(crate) mod split;

#[derive(Clone, Copy)]
pub(crate) struct Probe {
    pub skip: bool,
    pub split: bool,
    pub shock: Option<[f64; 3]>,
}

thread_local! {
    static NEXT: Cell<Option<Probe>> = const { Cell::new(None) };
}

/// Only the caller of System::step consumes the request, once, outside Rayon.
pub(crate) fn replay(probe: Probe, run: impl FnOnce()) {
    struct Reset;
    impl Drop for Reset {
        fn drop(&mut self) {
            NEXT.set(None);
        }
    }
    assert!(NEXT.replace(Some(probe)).is_none());
    let _reset = Reset;
    run();
    assert!(NEXT.get().is_none());
}

struct Sample {
    i: usize,
    volume: f64,
    initial: f64,
    rate: f64,
}

pub(crate) struct Audit {
    probe: Probe,
    sample: Vec<Sample>,
    offset: f64,
    total: f64,
    dt: f64,
    saved: Option<split::Saved>,
}

fn field(fits: &Fits, i: usize) -> Vec3 {
    fits[i].as_ref().map_or([0.; 3], |f| {
        assert!(!f.linear);
        f.field([0.; 3])
    })
}

fn ratio(gas: &Gas, fits: &Fits, i: usize) -> f64 {
    let q = gas.primitive(i);
    assert!(q.density > 0. && q.pressure > 0. && gas.cells[i].mass > 0.);
    field(fits, i)[2] / (0.8 * q.density)
}

/// Unlimited velocity gradient, with a hard failure on a singular fit.
fn rate(gas: &Gas, fits: &Fits, i: usize) -> f64 {
    let grad = checked_gradients(
        &gas.mesh,
        i,
        [gas.cells[i].velocity()[2]],
        |j, _| [gas.cells[j].velocity()[2]],
        |_| panic!("only periodic fixtures"),
    )
    .unwrap();
    dot(field(fits, i), grad[0]) / (0.8 * gas.primitive(i).density)
}

impl Audit {
    pub(crate) fn begin(gas: &mut Gas, fits: &Fits, time: f64, dt: f64) -> Option<Self> {
        let probe = NEXT.take()?;
        let initial: Vec<_> = (0..gas.len()).map(|i| ratio(gas, fits, i)).collect();
        // Keep the entire tracer away from the positivity floor, even at reversals.
        let offset = 1. + 2. * initial.iter().map(|x| x.abs()).fold(0., f64::max);
        let mut sample = Vec::new();
        for (i, &f) in initial.iter().enumerate() {
            if probe.shock.is_none_or(|[_, _, speed]| {
                (gas.center(i)[0] - gas.domain.width[0] / 2.).abs() < 0.3 * speed * time
            }) {
                sample.push(Sample {
                    i,
                    volume: gas.mesh.shapes[i].volume,
                    initial: f,
                    rate: 0.,
                });
            }
            let cell = &mut gas.cells[i];
            assert_eq!(cell.tracers[0], 0.);
            cell.tracers[0] = cell.mass * (f + offset);
        }
        let total = gas.total().tracers[0];
        assert!(!sample.is_empty());
        println!("STEP {time:.16e} {dt:.16e} {} {offset:.16e}", sample.len());
        Some(Self {
            probe,
            sample,
            offset,
            total,
            dt,
            saved: None,
        })
    }

    /// The regular rollback state already holds the seeded gas and prior work.
    pub(crate) fn opened(
        &mut self,
        gas: &mut Gas,
        fits: &Fits,
        carried: &mut Carried,
        rest: &(Vec<Conserved>, f64),
        work: &mut [f64],
    ) {
        if self.probe.skip {
            gas.cells.clone_from(&rest.0);
            carried.work = rest.1;
            work.fill(0.);
        }
        let mut abs_work = 0.;
        for c in &mut self.sample {
            assert_eq!(ratio(gas, fits, c.i), c.initial);
            c.rate = rate(gas, fits, c.i);
            abs_work += work[c.i].abs();
        }
        println!("OPEN {abs_work:.16e}");
        if self.probe.split {
            self.saved = Some(split::Saved::seed(gas, carried, fits, self.dt, self.total));
            self.total = gas.total().tracers[0];
        }
    }

    pub(crate) fn transported(&self, gas: &Gas, fits: &Fits, carried: &Carried) {
        let total = gas.total();
        let drift = (total.tracers[0] - self.total) / total.mass;
        println!("DRIFT {drift:.16e}");
        assert!(drift.abs() <= 1e-10);
        for c in &self.sample {
            let i = c.i;
            let f = ratio(gas, fits, i);
            let tracer = gas.primitive(i).tracers[0] - self.offset;
            let after = rate(gas, fits, i);
            println!(
                "CELL {i} {:.16e} {:.16e} {f:.16e} {tracer:.16e} {:.16e} {after:.16e}",
                c.volume, c.initial, c.rate
            );
        }
        if let Some(saved) = &self.saved {
            saved.read(gas, carried, fits, &self.sample);
        }
    }

    pub(crate) fn before(&self, gas: &Gas, fits: &Fits, carried: &Carried) -> Option<Payment> {
        let heat = carried.heat.as_ref()?;
        if self.probe.skip || self.probe.split {
            return None;
        }
        let raw: Vec<_> = heat
            .energy
            .iter()
            .zip(energies(gas, fits))
            .map(|(a, b)| a - b)
            .collect();
        let mut shared = raw.clone();
        for _ in 0..RINGS {
            shared = spread(gas, &shared);
        }
        Some(Payment {
            initial: gas.cells.clone(),
            raw,
            shared,
        })
    }

    pub(crate) fn finish(self, gas: &mut Gas, fits: &Fits, payment: Option<Payment>) {
        if let Some(p) = payment {
            p.check(gas);
            for c in &self.sample {
                p.cell(gas, fits, c.i);
            }
        }
        if let Some(saved) = &self.saved {
            saved.clear(gas, &self.sample);
        }
        // No inactive gas step or restart can retain the experimental tracer.
        for cell in &mut gas.cells {
            cell.tracers[0] = 0.;
        }
    }
}

pub(crate) struct Payment {
    initial: Vec<Conserved>,
    raw: Vec<f64>,
    shared: Vec<f64>,
}

impl Payment {
    fn check(&self, gas: &Gas) {
        let drift =
            (self.shared.iter().sum::<f64>() - self.raw.iter().sum::<f64>()) / gas.total().mass;
        let mut worst = 0_f64;
        for (i, q) in gas.cells.iter().enumerate() {
            let old = &self.initial[i];
            let paid = q.energy - old.energy;
            let deferred = q.tracers[OWED] - old.tracers[OWED];
            worst = worst.max((paid + deferred - self.shared[i]).abs() / q.mass);
        }
        println!("BUDGET {drift:.16e} {worst:.16e}");
        assert!(drift.abs() <= 1e-10 && worst <= 1e-10);
    }

    fn cell(&self, gas: &Gas, fits: &Fits, i: usize) {
        let old = self.initial[i];
        let now = gas.cells[i];
        let mut local = old;
        warm(&mut local, self.raw[i], gas.floor);
        let pressure = |cell: Conserved| {
            let p = (gas.gamma - 1.) * cell.thermal() / gas.mesh.shapes[i].volume;
            assert!(p > 0.);
            p
        };
        let b = field(fits, i);
        let m = old.mass;
        let paid = (now.energy - old.energy) / m;
        let deferred = (now.tracers[OWED] - old.tracers[OWED]) / m;
        println!(
            "HEAT {i} {m:.16e} {:.16e} {:.16e} {:.16e} {:.16e} {paid:.16e} {deferred:.16e} {:.16e} {:.16e} {:.16e} {:.16e} {:.16e}",
            self.raw[i] / m,
            (local.energy - old.energy) / m,
            (local.tracers[OWED] - old.tracers[OWED]) / m,
            self.shared[i] / m,
            gas.primitive(i).density,
            0.5 * dot(b, b),
            pressure(old),
            pressure(local),
            pressure(now)
        );
    }
}
