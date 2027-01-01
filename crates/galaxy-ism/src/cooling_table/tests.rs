//! Manufactured interpolation and domain controls. Public artificial
//! constants and profiles here do not represent a radiation measurement.

use super::*;
use crate::{constants::CMB_TEMPERATURE, cooling::Primordial, photo::PhotoRates};

mod cold;
mod feedback;
mod zones;

const UV: [u8; 32] = [83; 32];
const NONE: [u8; 32] = [0; 32];

fn identity(table: &CoolingTable) {
    print!("TABLE ");
    for byte in table.identity() {
        print!("{byte:02x}");
    }
    println!();
}

fn metadata() -> Provenance {
    Provenance {
        model: "synthetic analytic control".into(),
        version: "v1".into(),
        usage: "MIT test only".into(),
        composition: "manufactured abundance".into(),
        uv_identity: UV,
    }
}

fn grid() -> Axes {
    Axes {
        densities: vec![1e-25, 2e-25, 4e-25],
        temperatures: vec![5000., 20000., 50000.],
        redshifts: vec![0., 2., 4.],
        metallicities: vec![0., 0.01, 0.02],
    }
}

fn manufactured() -> Vec<Sample> {
    let mut samples = Vec::new();
    for z in [0., 2., 4.] {
        for m in [0., 1., 2.] {
            for r in [1., 2., 4.] {
                for t in [0.5, 2., 5.] {
                    let unit = 1e-31 * r * (2. + z);
                    samples.push(Sample {
                        energy: 1e8 * t,
                        electrons: 0.,
                        cooling: unit * (1. + m) * t,
                        heating: unit * (2. + 0.25 * m),
                    });
                }
            }
        }
    }
    samples
}

fn table() -> CoolingTable {
    CoolingTable::new(grid(), manufactured(), metadata()).unwrap()
}

fn error(value: f64, expected: f64, limit: f64) -> f64 {
    let delta = (value / expected - 1.).abs();
    assert!(delta <= limit, "relative error {delta:e} exceeds {limit:e}");
    delta
}

#[test]
fn exact_knots() {
    fn shared<T: Send + Sync>() {}
    shared::<CoolingTable>();
    let law = table();
    identity(&law);
    let mut expected = manufactured().into_iter();
    let axes = law.axes();
    for &z in &axes.redshifts {
        for &metal in &axes.metallicities {
            let at = law.bind(UV, z, metal).unwrap();
            for &rho in &axes.densities {
                for &t in &axes.temperatures {
                    let node = expected.next().unwrap();
                    let got = at.evaluate(rho, t).unwrap().sample;
                    assert_eq!(
                        got.fields().map(f64::to_bits),
                        node.fields().map(f64::to_bits)
                    );
                    assert_eq!(
                        at.exchange(rho, node.energy).unwrap().temperature.to_bits(),
                        t.to_bits()
                    );
                }
            }
        }
    }
    assert!(expected.next().is_none());
}

#[test]
fn independent_interior_and_face_values() {
    let law = table();
    let mut worst = 0_f64;
    for (r, t, z, m) in [
        (1.17, 0.73, 1.37, 0.71),
        (3.17, 3.84, 3.29, 1.39),
        (1., 4.19, 3.92, 0.),
        (4., 1.1, 0., 2.),
        (2.71, 5., 4., 0.93),
        (1.62, 0.5, 2., 1.),
    ] {
        let rho = r * 1e-25;
        let bound = law.bind(UV, z, m * 0.01).unwrap();
        let u = bound.energy(rho, t * 1e4).unwrap();
        let rates = bound.exchange(rho, u).unwrap();
        let loss = 1e-31 * (r * t + m * r * t) * (z + 2.);
        let gain = 1e-31 * (2. * r + r * m / 4.) * (z + 2.);
        for (actual, expected) in [
            (u, t * 1e8),
            (rates.temperature, t * 1e4),
            (rates.cooling, loss),
            (rates.heating, gain),
        ] {
            worst = worst.max(error(actual, expected, 1e-12));
        }
    }
    println!("OFF_GRID {worst:e}");
}

#[test]
fn energy_varies_across_columns() {
    let axes = grid();
    let mut samples = manufactured();
    for (i, sample) in samples.iter_mut().enumerate() {
        let r = axes.densities[i / 3 % 3] * 1e25;
        let m = axes.metallicities[i / 9 % 3] * 100.;
        let z = axes.redshifts[i / 27];
        sample.energy *= (1. + r / 4.) * (1. + z / 8.) * (1. + m / 2.);
    }
    let law = CoolingTable::new(axes, samples, metadata()).unwrap();
    let at = law.bind(UV, 1.75, 0.013).unwrap();
    let u = 3.77e8 * 1.375 * 1.21875 * 1.65;
    let query = at.from_energy(1.5e-25, u).unwrap();
    error(query.temperature, 37700., 1e-12);
    error(query.sample.energy, u, 1e-12);
}

#[test]
fn sign_and_stable_root() {
    let law = table();
    for m in [0., 0.5, 1.31, 2.] {
        let at = law.bind(UV, 1., 0.01 * m).unwrap();
        let root = 1e4 * (2. + 0.25 * m) / (1. + m);
        let rates = |t| at.evaluate(1.5e-25, t).unwrap().exchange();
        let at_root = rates(root);
        let residual = at_root.net().abs() / (at_root.cooling + at_root.heating);
        assert!(residual <= 1e-12);
        let (mut low, mut high) = (5000., 50000.);
        for _ in 0..56 {
            let mid = 0.5 * (low + high);
            if rates(mid).net() > 0. {
                high = mid;
            } else {
                low = mid;
            }
        }
        let relative = error(high, root, 1e-12);
        assert!(rates(root * (1. - 1e-10)).net() < 0.);
        assert!(rates(root * (1. + 1e-10)).net() > 0.);
        println!("ROOT {m} {high:e} {relative:e} {residual:e}");
    }
}

#[test]
fn microwave_changes_sign_once() {
    let mut axes = grid();
    axes.temperatures = vec![1., 12.];
    let row = |energy| Sample {
        energy,
        electrons: 1e5,
        cooling: 0.,
        heating: 0.,
    };
    let samples = [row(1.), row(12.)].repeat(27);
    let law = CoolingTable::new(axes, samples, metadata()).unwrap();
    let z = 1.;
    let radiation = CMB_TEMPERATURE * (1. + z);
    let bound = law.bind(UV, z, 0.005).unwrap();
    for t in [radiation / 2., radiation, radiation * 2.] {
        let state = bound.evaluate(1.5e-25, t).unwrap();
        let signed = state.microwave;
        let exchange = state.exchange();
        assert_eq!(exchange.net(), signed);
        assert_eq!(exchange.cooling.min(exchange.heating), 0.);
        assert_eq!(signed.total_cmp(&0.), t.total_cmp(&radiation));
        println!("CMB {t:e} {signed:e}");
    }
}

#[test]
fn invalid_axes() {
    let mut axes = grid();
    axes.densities[1] = axes.densities[0];
    assert_eq!(axes.count(), Err(TableError::InvalidAxis("density")));
    axes = grid();
    axes.temperatures.reverse();
    assert_eq!(axes.count(), Err(TableError::InvalidAxis("temperature")));
    axes = grid();
    axes.redshifts.clear();
    assert_eq!(axes.count(), Err(TableError::InvalidAxis("redshift")));
    axes = grid();
    axes.metallicities.remove(0);
    assert_eq!(axes.count(), Err(TableError::InvalidAxis("metallicity")));
    axes = grid();
    axes.densities[0] = 0.;
    assert!(axes.count().is_err());
    axes = grid();
    axes.redshifts[1] = f64::NAN;
    assert!(axes.count().is_err());
    axes = grid();
    axes.temperatures[2] = f64::INFINITY;
    assert!(axes.count().is_err());
}

#[test]
fn invalid_samples() {
    let bad = |samples| {
        CoolingTable::new(grid(), samples, metadata())
            .err()
            .unwrap()
    };
    assert_eq!(bad(Vec::new()), TableError::WrongSize);
    for v in [f64::NAN, f64::INFINITY, -1.] {
        let mut a = manufactured();
        a[17].cooling = v;
        assert_eq!(bad(a), TableError::InvalidSample);
        let mut b = manufactured();
        b[32].heating = v;
        assert_eq!(bad(b), TableError::InvalidSample);
        let mut c = manufactured();
        c[79].electrons = v;
        assert_eq!(bad(c), TableError::InvalidSample);
    }
    for energy in [0., 1e7, 5e7] {
        let mut samples = manufactured();
        samples[1].energy = energy;
        assert_eq!(bad(samples), TableError::NonIncreasingEnergy);
    }
}

#[test]
fn no_extrapolation() {
    let law = table();
    for z in [0_f64.next_down(), 4_f64.next_up(), f64::NAN] {
        assert!(law.bind(UV, z, 0.).is_err());
    }
    for metal in [0_f64.next_down(), 0.02_f64.next_up(), f64::INFINITY] {
        assert!(law.bind(UV, 0., metal).is_err());
    }
    let bound = law.bind(UV, 0., 0.).unwrap();
    for rho in [1e-25_f64.next_down(), 4e-25_f64.next_up(), f64::NAN] {
        assert!(bound.evaluate(rho, 2e4).is_err());
    }
    for t in [5000_f64.next_down(), 50000_f64.next_up(), f64::NAN] {
        assert!(bound.energy(1e-25, t).is_err());
    }
    for u in [5e7_f64.next_down(), 5e8_f64.next_up(), f64::NAN] {
        assert!(bound.exchange(1e-25, u).is_err());
    }
}

#[test]
fn provenance_and_uv_are_bound() {
    let law = table();
    let key = law.identity();
    table().verify(key).unwrap();
    assert!(law.bind(NONE, 1., 0.).is_err());
    let mut changed = manufactured();
    changed[23].heating = changed[23].heating.next_up();
    let mut axes = grid();
    axes.redshifts[1] = 1.99;
    for other in [
        CoolingTable::new(grid(), changed, metadata()),
        CoolingTable::new(axes, manufactured(), metadata()),
        CoolingTable::new(
            grid(),
            manufactured(),
            Provenance {
                version: "v2".into(),
                ..metadata()
            },
        ),
        CoolingTable::new(
            grid(),
            manufactured(),
            Provenance {
                uv_identity: [82; 32],
                ..metadata()
            },
        ),
    ] {
        assert_eq!(other.unwrap().verify(key), Err(TableError::WrongTable));
    }
    let mut p = metadata();
    p.usage.clear();
    assert!(CoolingTable::new(grid(), manufactured(), p).is_err());
    let mut p = metadata();
    p.uv_identity = NONE;
    assert!(CoolingTable::new(grid(), manufactured(), p).is_err());
}

fn synthetic_uv(z: f64) -> PhotoRates {
    PhotoRates {
        ionization: [1e-13, 6e-14, 2e-15].map(|r| r * (1. + z)),
        heating: [4e-25, 5e-25, 4e-26].map(|r| r * (1. + z)),
    }
}

#[test]
fn direct_primordial_with_synthetic_uv() {
    let axes = Axes {
        densities: vec![2.45e-25 * 0.99, 2.45e-25 * 1.01],
        temperatures: vec![45000. * 0.99, 45000. * 1.01],
        redshifts: vec![1.23, 1.27],
        metallicities: vec![0.],
    };
    let uv: [u8; 32] = Sha256::digest(b"synthetic-scale-1+z-20261230-v1").into();
    let law = CoolingTable::primordial(axes.clone(), uv, |z| Ok(synthetic_uv(z))).unwrap();
    identity(&law);
    assert!(CoolingTable::primordial(axes.clone(), NONE, |z| Ok(synthetic_uv(z))).is_err());
    assert!(CoolingTable::primordial(axes.clone(), uv, |_| Err(IsmError::UvOutOfRange)).is_err());
    assert!(law.bind(uv, 1.25, 1e-12).is_err());
    let direct = |rho, t, z| {
        Primordial::new(synthetic_uv(z), z)
            .unwrap()
            .evaluate(rho, t)
            .unwrap()
    };
    for &z in &axes.redshifts {
        for &rho in &axes.densities {
            for &t in &axes.temperatures {
                let state = law.bind(uv, z, 0.).unwrap().evaluate(rho, t).unwrap();
                let reference = direct(rho, t, z);
                assert_eq!(state.exchange(), reference.exchange());
                assert_eq!(state.sample.energy, reference.energy);
                assert_eq!(state.sample.electrons, reference.species.electrons * 1e6);
            }
        }
    }
    let (rho, t, z) = (2.45e-25, 45000., 1.25);
    let sampled = law.bind(uv, z, 0.).unwrap().evaluate(rho, t).unwrap();
    let reference = direct(rho, t, z);
    for (field, actual, expected) in [
        (
            "cooling",
            sampled.exchange().cooling,
            reference.exchange().cooling,
        ),
        (
            "heating",
            sampled.exchange().heating,
            reference.exchange().heating,
        ),
        ("energy", sampled.sample.energy, reference.energy),
        (
            "electrons",
            sampled.sample.electrons,
            reference.species.electrons * 1e6,
        ),
    ] {
        let relative = error(actual, expected, 0.01);
        println!("SYNTHETIC_UV {field} {relative:e}");
    }
}

#[test]
fn ambiguous_interpolated_energy() {
    // At fixed redshift and abundance each density column is strictly
    // increasing. The first interval collapses in binary64 at its midpoint.
    let mut axes = grid();
    axes.densities = vec![1., 3., 5.];
    let mut nodes = manufactured();
    for (i, sample) in nodes.iter_mut().enumerate() {
        let offset = 1 + (i / 3 % 3) + i % 3;
        sample.energy = f64::from_bits(1_f64.to_bits() + offset as u64);
    }
    let law = CoolingTable::new(axes, nodes, metadata()).unwrap();
    let at = law.bind(UV, 0., 0.).unwrap();
    let u = at.energy(2., 5000.).unwrap();
    assert_eq!(u, at.energy(2., 20000.).unwrap());
    assert_eq!(
        at.from_energy(2., u).err(),
        Some(TableError::UnresolvedEnergy)
    );
}
