//! Test-only substep observer for the carried-field collision and smooth sheet.
//! An attempted step owns the sample, so an unsuccessful gas move drops it.
use super::{Carried, Fits};
use crate::{
    gas::{Gas, OWED},
    vector::dot,
};
use std::cell::Cell;

#[derive(Clone, Copy)]
pub(crate) struct Probe {
    pub end: f64,
    pub shock: Option<[f64; 3]>, // r, pressure, speed
}

thread_local! {
    static PROBE: Cell<Option<Probe>> = const { Cell::new(None) };
}

/// Only the thread calling System::step samples, after each Rayon join.
pub(crate) fn observing(probe: Probe, run: impl FnOnce()) {
    struct Reset;
    impl Drop for Reset {
        fn drop(&mut self) {
            PROBE.set(None);
        }
    }
    assert!(PROBE.replace(Some(probe)).is_none());
    let _reset = Reset;
    run();
}

#[derive(Clone, Copy)]
pub(crate) enum Stage {
    Input,
    First,
    Transport,
    Second,
    Heat,
}

#[derive(Default)]
struct Sample {
    // Each observable has a signed mean, mean absolute value, second moment
    // and mean absolute change since the preceding stage.
    quantities: [[f64; 4]; 5],
    global_work: f64,
    kick_sum: f64,
    specific: [[f64; 2]; 3], // kick work, booked heat, deferred heat
}

struct Selected {
    index: usize,
    volume: f64,
    previous: [f64; 5],
    energy: f64,
    owed: f64,
}

pub(crate) struct Step {
    probe: Probe,
    time: f64,
    dt: f64,
    volume: f64,
    cells: Vec<Selected>,
    stages: [Sample; 5],
    minimum: [f64; 2],
}

impl Probe {
    fn quantities(&self, gas: &Gas, fits: &Fits, i: usize, minimum: &mut [f64; 2]) -> [f64; 5] {
        let q = gas.primitive(i);
        assert!(q.density > 0. && q.pressure > 0. && gas.cells[i].mass > 0.);
        minimum[0] = minimum[0].min(q.density);
        minimum[1] = minimum[1].min(q.pressure);
        let b = fits[i].as_ref().map_or([0.; 3], |f| {
            assert!(!f.linear);
            f.field([0.; 3])
        });
        let total = q.pressure + 0.5 * dot(b, b);
        let k = q.pressure / q.density.powf(gas.gamma);
        let (r, p, pt, offset) = self
            .shock
            .map_or((1., 1., 1.16, 0.), |[r, p, _]| (r, p, p + 0.32 * r * r, 1.));
        let values = [
            b[2] / (0.8 * q.density) - offset,
            total / pt - 1.,
            k / (p / r.powf(gas.gamma)) - 1.,
            q.pressure / p - 1.,
            b[2] / (0.8 * r) - offset,
        ];
        assert!(values.iter().all(|x| x.is_finite()));
        values
    }
}

impl Step {
    pub(crate) fn begin(
        gas: &Gas,
        fits: &Fits,
        field: &Carried,
        time: f64,
        dt: f64,
    ) -> Option<Self> {
        let probe = PROBE.get()?;
        if time < probe.end / 4. {
            return None;
        }
        let selected = |&i: &usize| {
            probe.shock.is_none_or(|[_, _, speed]| {
                (gas.center(i)[0] - gas.domain.width[0] / 2.).abs() < 0.3 * speed * time
            })
        };
        let cells: Vec<_> = (0..gas.len())
            .filter(selected)
            .map(|index| Selected {
                index,
                volume: gas.mesh.shapes[index].volume,
                previous: [0.; 5],
                energy: 0.,
                owed: 0.,
            })
            .collect();
        let volume: f64 = cells.iter().map(|c| c.volume).sum();
        assert!(volume > 0.);
        let mut step = Self {
            probe,
            time,
            dt,
            cells,
            volume,
            stages: std::array::from_fn(|_| Sample::default()),
            minimum: [f64::INFINITY; 2],
        };
        step.read(Stage::Input, gas, fits, field, &[]);
        Some(step)
    }

    pub(crate) fn read(
        &mut self,
        stage: Stage,
        gas: &Gas,
        fits: &Fits,
        field: &Carried,
        work: &[f64],
    ) {
        let j = stage as usize;
        let global_work = field.work;
        let kick_sum: f64 = work.iter().sum();
        if j != 0 {
            assert!((global_work - self.stages[j - 1].global_work - kick_sum).abs() <= 1e-10);
        }
        let sample = &mut self.stages[j];
        sample.global_work = global_work;
        sample.kick_sum = kick_sum;
        for c in &mut self.cells {
            let i = c.index;
            let w = c.volume / self.volume;
            let values = self.probe.quantities(gas, fits, i, &mut self.minimum);
            let q = &gas.cells[i];
            let de = q.energy - c.energy;
            let owed = q.tracers[OWED] - c.owed;
            let mut specific = [0.; 3];
            match stage {
                Stage::First | Stage::Second => {
                    assert!((de - work[i]).abs() <= 1e-10);
                    specific[0] = work[i] / q.mass;
                }
                Stage::Heat => {
                    assert_eq!(values[0], c.previous[0]);
                    if field.heat.is_none() {
                        assert!(de == 0. && owed == 0. && values == c.previous);
                    }
                    specific[1] = (de + owed) / q.mass;
                    specific[2] = owed / q.mass;
                }
                Stage::Input | Stage::Transport => {}
            }
            for (moments, v) in sample.specific.iter_mut().zip(specific) {
                moments[0] += w * v;
                moments[1] += w * v.abs();
            }
            for ((moments, x), old) in sample.quantities.iter_mut().zip(values).zip(c.previous) {
                moments[0] += w * x;
                moments[1] += w * x.abs();
                moments[2] += w * x * x;
                if j != 0 {
                    moments[3] += w * (x - old).abs();
                }
            }
            c.previous = values;
            c.energy = q.energy;
            c.owed = q.tracers[OWED];
        }
    }

    pub(crate) fn finish(self) {
        println!(
            "STEP {:.16e} {:.16e} {} {:.16e} {:.16e} {:.16e}",
            self.time,
            self.dt,
            self.cells.len(),
            self.volume,
            self.minimum[0],
            self.minimum[1]
        );
        for (stage, sample) in ["INPUT", "FIRST", "TRANSPORT", "SECOND", "HEAT"]
            .into_iter()
            .zip(self.stages)
        {
            print!(
                "{stage} {:.16e} {:.16e}",
                sample.global_work, sample.kick_sum
            );
            for [v, a] in sample.specific {
                print!(" {v:.16e} {a:.16e}");
            }
            for [v, a, q, d] in sample.quantities {
                print!(" {v:.16e} {a:.16e} {:.16e} {d:.16e}", q.sqrt());
            }
            println!();
        }
    }
}

pub(crate) mod crossing;
