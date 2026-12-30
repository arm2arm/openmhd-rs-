//! Finite-inventory controls, with a threshold at 1 kg/m³ in the mock network.
use galaxy_ism::{
    IsmError,
    closure::{
        Closure, Parameters,
        onset::{Inventory, Target, regulation_roots},
    },
    constants::density_from_hydrogen,
    cooling::{CoolingModel, Exchange, Primordial},
    photo::PhotoRates,
};

struct Toy(fn(f64) -> f64);

impl CoolingModel for Toy {
    fn exchange(&self, h: f64, _: f64) -> Result<Exchange, IsmError> {
        let p = Parameters::default();
        let gain = p.supernova_gain() / p.formation_time;
        let imbalance = (self.0)(h);
        if !imbalance.is_finite() {
            return Err(IsmError::UvOutOfRange);
        }
        Ok(Exchange {
            cooling: gain * (1.0 - h) + gain * imbalance.max(0.0),
            heating: gain * (-imbalance).max(0.0),
            temperature: 1.0e5,
        })
    }

    fn energy(&self, _: f64, _: f64) -> Result<f64, IsmError> {
        unreachable!()
    }
}

fn inventory(f: fn(f64) -> f64) -> Result<Inventory, IsmError> {
    let model = Closure::new(Parameters::default(), 1.0)?;
    regulation_roots(&model, &Toy(f), 1.0)
}

#[test]
fn exact_node_once() {
    let root = inventory(|h| h - 0.5).unwrap().single().unwrap();
    assert_eq!((root.low, root.value, root.high), (0.5, 0.5, 0.5));
    assert_eq!(root.direction, 1);
}

#[test]
fn multiple_roots_are_not_selected() {
    let found = inventory(|h| (h - 0.23) * (h - 0.68)).unwrap();
    assert!(found.single().is_none());
    assert_eq!(found.roots.len(), 2);
    for (r, value, direction) in [(&found.roots[0], 0.23, -1), (&found.roots[1], 0.68, 1)] {
        assert!(r.low < r.value && r.value < r.high);
        assert!((r.value - value).abs() < 1e-12);
        assert_eq!(r.direction, direction);
    }
}

#[test]
fn marginal_and_endpoint_roots_are_unresolved() {
    let found = inventory(|h| (h - 0.5).powi(2) * (1.0 - h)).unwrap();
    assert_eq!(found.roots.len(), 2);
    assert!(found.roots.iter().all(|r| r.direction == 0));
    assert!(found.single().is_none());
}

#[test]
fn failed_rate_propagates() {
    let result = inventory(|h| if h == 0.5 { f64::NAN } else { h - 0.49 });
    assert!(matches!(result, Err(IsmError::UvOutOfRange)));
}

#[test]
fn no_root_no_fallback() {
    let found = inventory(|_| 1.0).unwrap();
    assert!(found.roots.is_empty());
    assert!(found.single().is_none());
    let dark = Primordial::new(PhotoRates::ZERO, 0.0).unwrap();
    let rho = density_from_hydrogen(0.1);
    assert_eq!(Target::Thermal.temperature(&dark, rho).unwrap(), None);
    assert_eq!(Target::Atomic.temperature(&dark, rho).unwrap(), Some(1.0e4));
}

#[test]
fn density_outside_eos_refused() {
    let model = Closure::new(Parameters::default(), 1.0).unwrap();
    for density in [0.99, f64::NAN, f64::INFINITY] {
        assert!(matches!(
            regulation_roots(&model, &Toy(|h| h - 0.5), density),
            Err(IsmError::InvalidInput(_))
        ));
    }
}
