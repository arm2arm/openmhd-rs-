//! Evaluate both potential arrays on both meshes, keeping the cell labels fixed.
use super::{Carried, Fits, Gas, Sample, Vec3, field, rate};
use crate::{gas::ENTROPY, vector::add};
use std::f64::consts::TAU;

pub(super) struct Saved {
    old: Gas,
    field: Carried,
    dt: f64,
    initial: f64,
    source: f64,
}

impl Saved {
    /// The predictor and the face fluxes see the first half of the source.
    pub(super) fn seed(
        gas: &mut Gas,
        carried: &Carried,
        fits: &Fits,
        dt: f64,
        initial: f64,
    ) -> Self {
        // The extra passive label is read before settling heat. All traces
        // are removed before the next gas step, then checked by restart hash.
        if carried.damped {
            assert_eq!(gas.faint, 0.);
            for cell in &mut gas.cells {
                assert_eq!(cell.tracers[ENTROPY], 0.);
                cell.tracers[ENTROPY] = cell.tracers[0];
            }
        }
        let mut source = 0.;
        for i in 0..gas.len() {
            let change = 0.5 * dt * gas.cells[i].mass * rate(gas, fits, i);
            gas.cells[i].tracers[0] += change;
            assert!(gas.cells[i].tracers[0] > 0.);
            source += change;
        }
        Self {
            old: gas.clone(),
            field: carried.clone(),
            dt,
            initial,
            source,
        }
    }

    pub(super) fn read(&self, gas: &Gas, carried: &Carried, fits: &Fits, cells: &[Sample]) {
        let total = gas.total();
        let mut last = 0.;
        let mut end = 0.;
        for i in 0..gas.len() {
            let change = 0.5 * self.dt * gas.cells[i].mass * rate(gas, fits, i);
            last += change;
            end += gas.cells[i].tracers[0] + change;
        }
        let seeded = self.old.total().tracers[0];
        let mass = total.mass;
        println!(
            "SOURCE {mass:.16e} {:.16e} {:.16e} {seeded:.16e} {:.16e} {last:.16e} {end:.16e}",
            self.initial, self.source, total.tracers[0]
        );
        assert!((end - self.initial - self.source - last).abs() <= 1e-10 * mass);
        if self.field.damped {
            self.damped(gas, carried, fits, cells);
            return;
        }
        let rows = crossed(&self.old, gas, &self.field, carried, self.dt);
        for c in cells {
            rows[c.i].write(c.i);
        }
    }

    /// Hold both gas states fixed, suppressing only the explicit potential
    /// increment in a shadow copy. Neither replay supplies the next state.
    fn damped(&self, gas: &Gas, carried: &Carried, fits: &Fits, cells: &[Sample]) {
        assert!(carried.damped && carried.careful);
        let total = gas.total();
        let drift = (total.tracers[ENTROPY] - self.initial) / total.mass;
        assert!(drift.abs() <= 1e-10);
        let old = &self.old;
        let mut before = self.field.before(old).unwrap();
        let mut plain = self.field.clone();
        plain.advance(&before, gas, self.dt).unwrap();
        before.seep = self.field.pushes(old, &before.fits).seep;
        let mut check = self.field.clone();
        check.advance(&before, gas, self.dt).unwrap();
        assert_eq!(check.potential, carried.potential);
        assert_eq!(check.linear, 0);
        let star = bz(gas, &plain);
        println!("PASSIVE {drift:.16e}");
        for c in cells {
            let i = c.i;
            let [b0, b1] = [&before.fits, fits].map(|f| field(f, i)[2]);
            let (m0, m1) = (old.cells[i].mass, gas.cells[i].mass);
            let v1 = gas.mesh.shapes[i].volume;
            let label = gas.primitive(i).tracers[ENTROPY];
            let [k0, k1] = [old, gas].map(|state| entropy(state, i));
            println!(
                "PART {i} {m0:.16e} {m1:.16e} {v1:.16e} {b0:.16e} {:.16e} {b1:.16e} {label:.16e} {k0:.16e} {k1:.16e}",
                star[i]
            );
        }
    }

    pub(super) fn clear(&self, gas: &mut Gas, cells: &[Sample]) {
        if self.field.damped {
            for c in cells {
                println!("PAID {} {:.16e}", c.i, entropy(gas, c.i));
            }
            for cell in &mut gas.cells {
                cell.tracers[ENTROPY] = 0.;
            }
        }
    }
}

fn entropy(gas: &Gas, i: usize) -> f64 {
    let q = gas.primitive(i);
    q.pressure / q.density.powf(gas.gamma)
}

fn bz(gas: &Gas, a: &Carried) -> Vec<f64> {
    let fits = a.fits(gas).unwrap();
    (0..gas.len())
        .map(|i| {
            assert!(fits[i].is_some());
            let b = field(&fits, i)[2];
            assert!(b.is_finite());
            b
        })
        .collect()
}

fn corners(old: &Gas, new: &Gas, a0: &Carried, a1: &Carried) -> Vec<[f64; 4]> {
    let all = [bz(old, a0), bz(old, a1), bz(new, a0), bz(new, a1)];
    (0..old.len())
        .map(|i| std::array::from_fn(|k| all[k][i]))
        .collect()
}

fn shifted(gas: &Gas, a: &Carried, shift: impl Fn(Vec3) -> Vec3) -> Carried {
    let mut copy = a.clone();
    for (i, value) in copy.potential.iter_mut().enumerate() {
        *value = add(*value, shift(gas.center(i)));
    }
    copy
}

pub(crate) struct Row {
    rho: [f64; 2],
    pub b: [f64; 4],
    gauge: [f64; 4],
    dynamic: f64,
}

impl Row {
    pub(crate) fn write(&self, i: usize) {
        let [r0, r1] = self.rho;
        let [b00, b01, b10, b11] = self.b;
        let [g00, g01, g10, g11] = self.gauge;
        println!(
            "CROSS {i} {r0:.16e} {r1:.16e} {b00:.16e} {b01:.16e} {b10:.16e} {b11:.16e} {g00:.16e} {g01:.16e} {g10:.16e} {g11:.16e} {:.16e}",
            self.dynamic
        );
    }
}

/// Crossed arrays are read only. The gauge trials never modify the gas states.
pub(crate) fn crossed(old: &Gas, new: &Gas, a0: &Carried, a1: &Carried, dt: f64) -> Vec<Row> {
    assert_eq!(old.len(), new.len());
    let base = corners(old, new, a0, a1);
    let offset = |_| [0.375, -0.125, 0.25];
    let constant = corners(
        old,
        new,
        &shifted(old, a0, offset),
        &shifted(new, a1, offset),
    );
    let g = |x: Vec3| [0., 0.125 * (TAU * x[1] / old.domain.width[1]).cos(), 0.];
    let mut g0 = shifted(old, a0, g);
    let g1 = shifted(new, a1, g);
    let gauge = corners(old, new, &g0, &g1);
    let before = g0.before(old).unwrap();
    g0.advance(&before, new, dt).unwrap();
    assert_eq!(g0.linear, 0);
    let dynamic = bz(new, &g0);
    let mut worst = 0_f64;
    let mut records = Vec::with_capacity(old.len());
    for i in 0..old.len() {
        let rho = [old.primitive(i).density, new.primitive(i).density];
        let [u0, u1] = rho.map(|rho| {
            assert!(rho > 0.);
            1. / (0.8 * rho)
        });
        let (b, c) = (base[i], constant[i]);
        let [e00, e01, e10, e11] = std::array::from_fn(|k| c[k] - b[k]);
        let a = 0.5 * (u0 + u1);
        for e in [
            u0 * e00,
            u1 * e11,
            a * (e01 - e00),
            a * (e11 - e10),
            a * (e10 - e00),
            a * (e11 - e01),
        ] {
            assert!(e.is_finite());
            worst = worst.max(e.abs());
        }
        records.push(Row {
            rho,
            b,
            gauge: gauge[i],
            dynamic: dynamic[i],
        });
    }
    println!("CONSTANT {worst:.16e}");
    assert!(worst <= 1e-9);
    records
}
